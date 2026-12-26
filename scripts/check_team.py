"""oknte-axis: 外部队伍脚本静态检查 + Hook 规范 + CharRegistry 注册校验器.

用法:
  python check_team.py 残虹倾陷_早雾12324轴
"""

import argparse
import inspect
import os
import py_compile
import sys
from pathlib import Path

WORKING = Path(r"F:\Software\ok-nte\data\apps\ok-nte\working")
EXT_ROOT = WORKING / "user_data" / "custom_chars" / "external_chars"


def main():
    ap = argparse.ArgumentParser(description="ok-nte v1.6.5 外部队伍脚本静态与 Hook 检查")
    ap.add_argument("folder", help="external_chars 下的队伍文件夹名")
    args = ap.parse_args()

    team_dir = EXT_ROOT / args.folder
    if not team_dir.is_dir():
        print(f"ERROR: 文件夹不存在: {team_dir}")
        sys.exit(1)

    py_files = sorted(team_dir.glob("*.py"))
    if not py_files:
        print(f"ERROR: 文件夹内无 .py 文件: {team_dir}")
        sys.exit(1)

    errors = []
    warnings = []

    # 1. Syntax compile + static hygiene
    for f in py_files:
        try:
            py_compile.compile(str(f), doraise=True)
        except py_compile.PyCompileError as e:
            errors.append(f"{f.name}: 语法错误: {e}")
            continue
        src = f.read_text(encoding="utf-8")
        if "self.planner_handles_arc = True" not in src:
            warnings.append(f"{f.name}: 未设置 self.planner_handles_arc = True")
        if "has_active_request()" not in src:
            warnings.append(f"{f.name}: 未发现 has_active_request() 保护")
        if "combat_start_priority" not in src:
            warnings.append(f"{f.name}: 未显式配置 combat_start_priority")
        if "time.sleep(" in src:
            errors.append(f"{f.name}: 禁止使用 time.sleep()，请用 self.sleep()")
        if "def wait_intro" not in src:
            warnings.append(f"{f.name}: 未覆写 wait_intro() (默认可能硬等 1.5s)")

    # 2. Load via ok-nte CharRegistry & inspect hook signatures
    os.chdir(WORKING)
    sys.path.insert(0, str(WORKING))
    from src.char.core.CharRegistry import char_registry

    char_registry.rescan_external()
    reg_errs = char_registry.get_external_errors()
    for e in reg_errs:
        if args.folder in e:
            errors.append(f"CharRegistry 加载错误: {e}")

    found_classes = []
    for f in py_files:
        iid = f"external:{args.folder}/{f.stem.lower()}"
        rec = char_registry.get(iid)
        if rec is None:
            errors.append(f"{f.name}: 未能在 CharRegistry 注册 ({iid})")
            continue
        cls = rec.char_cls
        found_classes.append((iid, cls))
        for hook in ("describe_role", "combat_plan"):
            fn = getattr(cls, hook, None)
            if fn is not None:
                params = [
                    p for p in inspect.signature(fn).parameters.values()
                    if p.default is inspect.Parameter.empty
                ]
                if len(params) != 1:
                    errors.append(f"{cls.__name__}.{hook} 必须为无参方法(仅 self)，当前必填参数={len(params)}")

    if len(found_classes) != len(py_files):
        warnings.append(f"注册类数量({len(found_classes)}) != .py 文件数({len(py_files)})")

    print(f"=== check_team: {args.folder} ===")
    print(f"已注册类 ({len(found_classes)}):")
    for iid, cls in found_classes:
        print(f"  - {iid} -> {cls.__name__}")
    if warnings:
        print(f"WARNINGS ({len(warnings)}):")
        for w in warnings:
            print("  WARN:", w)
    if errors:
        print(f"ERRORS ({len(errors)}):")
        for e in errors:
            print("  ERROR:", e)
        sys.exit(1)
    print("OK: 0 Error, 所有语法、注册与 v1.6.5 Hook 规范检查通过！")


if __name__ == "__main__":
    main()
