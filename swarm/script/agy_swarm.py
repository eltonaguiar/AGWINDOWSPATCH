#!/usr/bin/env python3
"""agy_swarm - launch, monitor, and terminate headless `agy` native swarms.

Each swarm is one detached `agy.exe --print ...` process writing to its own log.
State lives in %USERPROFILE%\\.agy_swarm\\<id>.json  (pid, model, log, prompt).
The gateway env (FreeLLMAPI router) is injected into the child; the API key is
read from freellm.key and never printed.

Usage:
  agy_swarm.py launch "<task>" [--model auto:free] [--name smoke]
  agy_swarm.py status [<id>]        # all swarms, or one with its log tail
  agy_swarm.py board <id>          # just the swarm's board/worker posts from its log
  agy_swarm.py kill <id|all>
  agy_swarm.py list
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import uuid

HOME = os.path.expanduser("~")
AGY = os.path.join(HOME, "AppData", "Local", "agy", "bin", "agy.exe")
KEY_FILE = os.path.join(HOME, "diag", "keys", "freellm.key")
STATE_DIR = os.path.join(HOME, ".agy_swarm")
# FreeLLMAPI runs on gx10 (192.168.2.52:31415). agy rejects plain-http non-loopback
# gateway URLs, so Windows clients use the local loopback SSH tunnel kept alive by
# ~/.config/freellmapi-gx10-tunnel/tunnel.ps1 (autostart VBS in the Startup folder).
GATEWAY_URL = "http://127.0.0.1:31415/v1"


def gateway_env() -> dict:
    env = dict(os.environ)
    env["AGY_LLM_GATEWAY_URL"] = GATEWAY_URL
    env["AGY_LLM_GATEWAY_WIRE_PROTOCOL"] = "openai"
    try:
        with open(KEY_FILE, encoding="utf-8") as fh:
            env["AGY_LLM_GATEWAY_API_KEY"] = fh.read().strip()
    except OSError:
        pass  # agy still starts; requests will 401 until a key exists
    env.setdefault("AGY_LLM_DEFAULT_MODEL", "auto:free")
    return env


def state_path(sid: str) -> str:
    return os.path.join(STATE_DIR, sid + ".json")


def load(sid: str) -> dict:
    with open(state_path(sid), encoding="utf-8") as fh:
        return json.load(fh)


def save(st: dict) -> None:
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(state_path(st["id"]), "w", encoding="utf-8") as fh:
        json.dump(st, fh, indent=1)


def all_states() -> list[dict]:
    if not os.path.isdir(STATE_DIR):
        return []
    out = []
    for name in os.listdir(STATE_DIR):
        if name.endswith(".json"):
            try:
                out.append(load(name[:-5]))
            except (OSError, ValueError):
                continue
    return sorted(out, key=lambda s: s.get("started_at", 0))


def pid_alive(pid: int) -> bool:
    if os.name == "nt":
        r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                           capture_output=True, text=True)
        return str(pid) in (r.stdout or "")
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


# ---- per-swarm process attribution ----
# Windows keeps a process's parent PID even after the parent dies, and swarm
# workers are reparented-but-unchanged (`agy.exe -c` with PPID = dead
# coordinator). So a swarm's processes are exactly the agy.exe descendants of
# its coordinator PID: terminating swarm A never touches swarm B. (Job objects
# would be cleaner but this session's parent job forbids breakaway.)


def agy_processes() -> dict[int, tuple[int, str]]:
    """pid -> (parent pid, command line) for every running agy.exe."""
    if os.name != "nt":
        return {}
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='agy.exe'\" | "
          "ForEach-Object { \"$($_.ProcessId)`t$($_.ParentProcessId)`t$($_.CommandLine)\" }")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
    out = {}
    for ln in (r.stdout or "").splitlines():
        parts = ln.split("\t", 2)
        if len(parts) >= 2 and parts[0].strip().isdigit() and parts[1].strip().isdigit():
            out[int(parts[0])] = (int(parts[1]), parts[2] if len(parts) > 2 else "")
    return out


def swarm_pids(root: int) -> list[int]:
    """Every live agy.exe process whose parent chain leads to `root` (excludes root)."""
    procs = agy_processes()
    members, frontier = set(), {root}
    while frontier:
        nxt = {pid for pid, (ppid, _) in procs.items() if ppid in frontier and pid not in members}
        members |= nxt
        frontier = nxt
    return sorted(members)


COORD_PROMPT = """You are the coordinator of a native swarm doing this task:
{task}

Act without asking the user anything. Follow the native_swarm skill:
1. Title the swarm: swarm action="title" with a short title.
2. Split the task into independent slices that do not collide (one file/one question per worker).
3. For each slice call swarm action="add" with name=<job> and brief=<self-contained brief:
   what you own, what not to touch, what done looks like>. Keep the swarm lean.
4. Call swarm action="status" and report the board state and every worker post you see.
Do not stop at the first question: finish the spawn and the status report in this turn."""


def cmd_launch(args) -> int:
    sid = f"{time.strftime('%Y%m%d-%H%M%S')}-{args.name or uuid.uuid4().hex[:6]}"
    os.makedirs(STATE_DIR, exist_ok=True)
    log = os.path.join(STATE_DIR, sid + ".log")
    prompt = COORD_PROMPT.format(task=args.task)
    cmd = [AGY, "--dangerously-skip-permissions", "--model", args.model,
           "--output-format", "stream-json", "--print", prompt]
    with open(log, "wb") as fh:
        proc = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, env=gateway_env(),
                                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
                                start_new_session=os.name != "nt")
    st = {"id": sid, "pid": proc.pid, "model": args.model, "task": args.task,
          "log": log, "started_at": time.time(), "killed": False}
    save(st)
    print(f"launched {sid} pid={proc.pid} model={args.model}")
    print(f"log: {log}")
    return 0


def _short(text, n: int = 160) -> str:
    text = " ".join(str(text).split())
    return text[:n] + ("…" if len(text) > n else "")


def summarize(line: str) -> str | None:
    """One readable line per stream-json event; plain text passes through."""
    line = line.strip()
    if not line:
        return None
    if not line.startswith("{"):
        return _short(line, 200)
    try:
        ev = json.loads(line)
    except ValueError:
        return _short(line, 200)
    kind = ev.get("event")
    if kind == "init":
        init = ev.get("init") or {}
        return f"[init] model={init.get('model')} cwd={init.get('cwd')}"
    if kind == "result":
        r = ev.get("result") or {}
        return f"[result] {r.get('status')} turns={r.get('num_turns')} {r.get('duration_seconds', 0):.0f}s: {_short(r.get('response', ''))}"
    su = ev.get("step_update") or {}
    if su.get("text_delta"):
        return None  # streamed fragments are merged by tail()
    bits = [f"[{su.get('state', '?')}] {su.get('step_type', '?')}"]
    if su.get("tool_name"):
        bits.append(f"tool={su['tool_name']}")
    if su.get("tool_info"):
        bits.append(f"args={_short(json.dumps(su['tool_info'].get('parameters', su['tool_info'])), 400)}")
    if su.get("output"):
        bits.append(f"out={_short(su['output'], 1500)}")
    if su.get("error"):
        bits.append(f"error={_short(su['error'], 400)}")
    return " ".join(bits)


def tail(path: str, n: int) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return "(no log yet)"
    out, buf = [], ""
    for ln in lines:
        try:
            su = (json.loads(ln).get("step_update") or {}) if ln.lstrip().startswith("{") else {}
        except ValueError:
            su = {}
        if su.get("text_delta"):
            buf += su["text_delta"]
            continue
        if buf.strip():
            out.append("[stream] " + _short(buf, 600))
            buf = ""
        s = summarize(ln)
        if s:
            out.append(s)
    if buf.strip():
        out.append("[stream] " + _short(buf, 600))
    return "\n".join(out[-n:])


def cmd_status(args) -> int:
    states = [load(args.id)] if args.id else all_states()
    if not states:
        print("no swarms")
        return 0
    for st in states:
        alive = pid_alive(st["pid"]) and not st.get("killed")
        elapsed = int(time.time() - st["started_at"])
        members = swarm_pids(st["pid"])
        extra = f"  members={len(members)}" if members else ""
        print(f"== {st['id']}  pid={st['pid']}  {'RUNNING' if alive else 'stopped'}  {elapsed}s  model={st['model']}{extra}")
        print(f"   task: {st['task'][:100]}")
        if args.id:
            print("   --- log tail ---")
            print(tail(st["log"], args.lines))
    return 0


BOARD_RE = re.compile(r"\[done\]|@\w+|board|worker|member|post", re.I)


def cmd_board(args) -> int:
    st = load(args.id)
    lines = tail(st["log"], 400).splitlines()
    hits = [ln for ln in lines if BOARD_RE.search(ln)]
    print("\n".join(hits[-args.lines:]) if hits else "(nothing board-like in log yet)")
    return 0


def kill_pid(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.killpg(pid, 15)
        except OSError:
            pass


def cmd_kill(args) -> int:
    targets = all_states() if args.id == "all" else [load(args.id)]
    for st in targets:
        if st.get("killed"):
            print(f"{st['id']}: already killed")
            continue
        root = st["pid"]
        members = swarm_pids(root)
        for pid in members:
            kill_pid(pid)
        if pid_alive(root):
            kill_pid(root)
        st["killed"] = True
        save(st)
        print(f"killed {st['id']}: coordinator {root} + {len(members)} swarm process(es) {members}")
        leftovers = [p for p in [root, *members] if pid_alive(p)]
        if leftovers:
            print(f"{st['id']}: WARNING still alive: {leftovers}")
        else:
            print(f"{st['id']}: nothing left running")
    return 0


def cmd_list(args) -> int:
    for st in all_states():
        alive = pid_alive(st["pid"]) and not st.get("killed")
        print(f"{st['id']}  {'RUNNING' if alive else 'stopped'}  {st['model']}  {st['task'][:60]}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("launch")
    p.add_argument("task")
    p.add_argument("--model", default="auto:free")
    p.add_argument("--name")
    p.set_defaults(fn=cmd_launch)
    p = sub.add_parser("status")
    p.add_argument("id", nargs="?")
    p.add_argument("--lines", type=int, default=30)
    p.set_defaults(fn=cmd_status)
    p = sub.add_parser("board")
    p.add_argument("id")
    p.add_argument("--lines", type=int, default=40)
    p.set_defaults(fn=cmd_board)
    p = sub.add_parser("kill")
    p.add_argument("id")
    p.set_defaults(fn=cmd_kill)
    p = sub.add_parser("list")
    p.set_defaults(fn=cmd_list)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
