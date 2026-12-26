"""oknte-axis: ok-script.log 一键跑轴复盘诊断工具 (借鉴 okww-axis/scripts/run_report.py).

用法:
  python run_report.py                      # 汇总最新日志里最近 6 场战斗
  python run_report.py --last 4             # 只看最近 4 场
  python run_report.py --session -1 --full  # 打印最后 1 场的完整关键事件时间线
  python run_report.py --log <path>         # 指定历史日志文件
"""

import argparse
import re
from datetime import datetime
from pathlib import Path

DEFAULT_LOG = Path(r"F:\Software\ok-nte\data\apps\ok-nte\working\logs\ok-script.log")
TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3})\s+(INFO|WARNING|ERROR)\s+\S+\s+(.*)$")


def parse_sessions(log_path: Path):
    lines = log_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    sessions = []
    cur = None
    for idx, line in enumerate(lines, 1):
        if "load_chars count" in line:
            if cur is not None:
                cur["end_line"] = idx - 1
                sessions.append(cur)
            cur = {"start_line": idx, "end_line": idx, "lines": [line], "impls": []}
        elif cur is not None:
            cur["lines"].append(line)
            if "Using fixed implementation" in line:
                cur["impls"].append(line.split("Using fixed implementation", 1)[1].strip())
            if "Out of combat" in line:
                cur["end_line"] = idx
                sessions.append(cur)
                cur = None
    if cur is not None:
        cur["end_line"] = len(lines)
        sessions.append(cur)
    return sessions


def analyze_session(sess: dict, full: bool = False):
    t0 = None
    duration = 0.0
    switches = intros = fallbacks = false_q = 0
    dodges_trig = dodges_exec = dodges_disc = 0
    warns = []
    events = []
    for line in sess["lines"]:
        m = TS_RE.match(line)
        if not m:
            continue
        ts = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S,%f")
        if t0 is None:
            t0 = ts
        dt = (ts - t0).total_seconds()
        duration = dt
        lvl, body = m.group(2), m.group(3)
        if "Dodge TRIGGERED" in body:
            dodges_trig += 1
        elif "Dodge executed successfully" in body:
            dodges_exec += 1
        elif "Sound action discarded" in body:
            dodges_disc += 1
        if "detected by char index fallback" in body:
            fallbacks += 1
            events.append(f"{dt:6.2f}s [FALLBACK] {body}")
        if "animation too short" in body:
            false_q += 1
        if lvl == "WARNING" and "not in combat" not in body and "in_team" not in body:
            warns.append(f"{dt:6.2f}s {body}")
        if "planner switch_next_char" in body and "has_intro" in body:
            switches += 1
            if "has_intro True" in body:
                intros += 1
        if any(k in body for k in (
            "step_", "cast confirmed", "shield cast", "real Q cast", "Q#1 cast", "Q#2 cast",
            "pre-qq E#", "post-qq E#", "charge gold E", "step5 Q", "step10", "unavailable within",
            "not ready within", "Out of combat", "animation too short",
        )):
            if "normal attack" not in body.lower():
                events.append(f"{dt:6.2f}s | {body}")

    team_tag = "auto-recognized"
    if sess["impls"]:
        first = sess["impls"][0]
        team_tag = first.split("external:")[-1].split("/")[0] if "external:" in first else first
    start_ts = sess["lines"][0][:19]
    print(f"\n[{start_ts}] 队伍={team_tag} | 时长={duration:.1f}s | 行={sess['start_line']}-{sess['end_line']}")
    print(
        f"  切人={switches} | 环合={intros} | 假切人(fallback)={fallbacks} | 拦截假Q={false_q} | "
        f"闪避(触发={dodges_trig}, 执行={dodges_exec}, 丢弃={dodges_disc})"
    )
    if warns:
        print(f"  警告 ({len(warns)}):")
        for w in warns[:12]:
            print("    WARN:", w)
    if full:
        print(f"  关键时间线 ({len(events)} 条):")
        for ev in events:
            print("   ", ev)


def main():
    ap = argparse.ArgumentParser(description="ok-nte ok-script.log 跑轴复盘诊断工具")
    ap.add_argument("--log", type=Path, default=DEFAULT_LOG)
    ap.add_argument("--last", type=int, default=6)
    ap.add_argument("--session", type=int, default=None, help="查看指定序号场次 (支持负数索引如 -1)")
    ap.add_argument("--full", action="store_true", help="输出完整关键事件时间线")
    args = ap.parse_args()

    sessions = parse_sessions(args.log)
    print(f"日志: {args.log} | 共检测到 {len(sessions)} 场战斗")
    if not sessions:
        return
    if args.session is not None:
        analyze_session(sessions[args.session], full=True)
    else:
        for s in sessions[-args.last:]:
            analyze_session(s, full=args.full)


if __name__ == "__main__":
    main()
