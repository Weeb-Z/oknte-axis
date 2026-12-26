"""oknte-axis: 角色/技能/弧盘/实机耗时合并查询工具.

自动合并读取:
  - data/upstream/ (由 sync_ntetools.py 同步的 ntetools.com/dps/ 上游数据)
  - data/custom/   (用户实机帧数/后摇 frame_timings.json 与手工备注 custom_overrides.json)

用法:
  python scripts/nte_db.py list
  python scripts/nte_db.py char 残虹
  python scripts/nte_db.py team 妮夏 法帝娅 哈尼娅 翳
  python scripts/nte_db.py arcs 气态
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
UPSTREAM_DIR = REPO_ROOT / "data" / "upstream"
CUSTOM_DIR = REPO_ROOT / "data" / "custom"
OKNTE_WORKING = Path(os.environ.get("OKNTE_WORKING", r"F:\Software\ok-nte\data\apps\ok-nte\working"))
OKNTE_CHAR_DIR = OKNTE_WORKING / "src" / "char"


def load_json(path: Path, default=None):
    if not path.exists():
        return {} if default is None else default
    return json.loads(path.read_text(encoding="utf-8"))


def load_rotations() -> dict[str, str]:
    raw = load_json(UPSTREAM_DIR / "ntetools_rotations.json", {})
    merged = {}
    for bucket in ("rules", "sub", "lead"):
        merged.update(raw.get(bucket, {}))
    return merged


def scan_oknte_builtins() -> dict[str, str]:
    mapping = {}
    if not OKNTE_CHAR_DIR.exists():
        return mapping
    for p in OKNTE_CHAR_DIR.glob("*.py"):
        txt = p.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'cn_name\s*=\s*["\']([^"\']+)["\']', txt)
        if m:
            cn = m.group(1)
            mapping[cn] = p.stem
            if cn == "哈妮娅":
                mapping["哈尼娅"] = p.stem
    return mapping


def cmd_list(_args):
    chars = load_json(UPSTREAM_DIR / "ntetools_characters.json", [])
    profiles = load_json(UPSTREAM_DIR / "ntetools_profiles.json", [])
    rots = load_rotations()
    builtins = scan_oknte_builtins()
    roles_by_id = {}
    for p in profiles:
        cid = p.get("state", {}).get("base", {}).get("charId")
        role = p.get("state", {}).get("base", {}).get("role", "")
        if cid:
            roles_by_id.setdefault(cid, []).append(role)

    print(f"共 {len(chars)} 位角色 (ok-nte 内置 {len(set(builtins.values()))} 位):")
    print(f"{'角色':<8} {'星':<2} {'属性':<3} {'可用模板定位':<16} {'ok-nte类':<12} 标准手法")
    print("-" * 96)
    for c in chars:
        nm = c["name"]
        cls = builtins.get(nm, "BaseChar")
        t_roles = "/".join(dict.fromkeys(roles_by_id.get(c["id"], [c.get("role", "")])))
        print(f"{nm:<8} {c.get('star',''):<2} {c.get('element',''):<3} {t_roles:<16} {cls:<12} {rots.get(nm, '-')}")


def cmd_char(args):
    query = args.name
    profiles = load_json(UPSTREAM_DIR / "ntetools_profiles.json", [])
    timings = load_json(CUSTOM_DIR / "frame_timings.json", {}).get("characters", {})
    overrides = load_json(CUSTOM_DIR / "custom_overrides.json", {}).get("notes", {})
    rots = load_rotations()
    builtins = scan_oknte_builtins()

    matches = [p for p in profiles if query in p["name"] or query == p.get("state", {}).get("base", {}).get("charId")]
    if not matches:
        print(f"未找到角色模板: {query}")
        sys.exit(1)

    for p in matches:
        st = p["state"]
        b = st["base"]
        cname = p["name"].split("-")[0]
        print(f"\n=== {p['name']} ===")
        print(
            f"  charId={b.get('charId')} | 属性={b.get('attribute')} | 定位={b.get('role')} | "
            f"弧盘={b.get('arcType')} | 环合值={b.get('ringValue')} | ok-nte类={builtins.get(cname, 'BaseChar')}"
        )
        print(f"  上游标准手法: {rots.get(cname, '-')}")
        if cname in timings:
            print(f"  [实机实测耗时 custom/frame_timings.json]: {timings[cname]}")
        if cname in overrides:
            print(f"  [手工修正备注 custom/custom_overrides.json]: {overrides[cname]}")
        print("  技能明细:")
        for sk in st.get("skills", []):
            if not sk.get("enabled", True):
                continue
            print(
                f"    - {sk.get('name'):<12} [{sk.get('cat','-')}/{sk.get('tag') or '直伤'}] "
                f"倍率={sk.get('multiplier')}% × {sk.get('count')} | 持续={sk.get('duration')}s | 倾陷={sk.get('tilt')}"
            )


def cmd_team(args):
    chars = load_json(UPSTREAM_DIR / "ntetools_characters.json", [])
    profiles = load_json(UPSTREAM_DIR / "ntetools_profiles.json", [])
    timings = load_json(CUSTOM_DIR / "frame_timings.json", {}).get("characters", {})
    rots = load_rotations()
    builtins = scan_oknte_builtins()
    by_name = {c["name"]: c for c in chars}
    roles_by_id = {}
    for p in profiles:
        cid = p.get("state", {}).get("base", {}).get("charId")
        if cid:
            roles_by_id.setdefault(cid, []).append(p["state"]["base"].get("role", ""))

    print("=== 队伍快速体检 ===")
    attrs = []
    for idx, nm in enumerate(args.names, 1):
        c = by_name.get(nm)
        if not c:
            print(f"  [{idx}] {nm}: 未找到")
            continue
        attrs.append(c["element"])
        t_roles = "/".join(dict.fromkeys(roles_by_id.get(c["id"], [])))
        t_info = f" | 实测={timings[nm]}" if nm in timings else ""
        print(
            f"  [{idx}] {nm:<6} | 属性={c['element']} | 模板={t_roles:<14} | "
            f"ok-nte={builtins.get(nm, 'BaseChar'):<10} | 手法: {rots.get(nm, '-')}{t_info}"
        )
    print(f"属性构成: {' / '.join(attrs)} (去重: {sorted(set(attrs))})")


def cmd_arcs(args):
    arcs = load_json(UPSTREAM_DIR / "ntetools_arcs.json", [])
    q = args.query or ""
    for a in arcs:
        if not q or q in a.get("name", "") or q in a.get("type", "") or q in str(a.get("skill", "")):
            sub = a.get("sub", {})
            print(f"  [{a.get('star')}] {a.get('name'):<14} | {a.get('type'):<4} | ATK={a.get('atk')} | 副词条={sub.get('name')}:{sub.get('v')}")


def main():
    ap = argparse.ArgumentParser(description="oknte-axis 合并查询工具 (upstream + custom)")
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("list").set_defaults(func=cmd_list)
    p_c = sp.add_parser("char")
    p_c.add_argument("name")
    p_c.set_defaults(func=cmd_char)
    p_t = sp.add_parser("team")
    p_t.add_argument("names", nargs="+")
    p_t.set_defaults(func=cmd_team)
    p_a = sp.add_parser("arcs")
    p_a.add_argument("query", nargs="?", default="")
    p_a.set_defaults(func=cmd_arcs)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
