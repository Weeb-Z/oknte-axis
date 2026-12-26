"""sync_ntetools.py — 一键从 ntetools.com/dps/ 同步上游数据到 data/upstream/.

设计原则 (严格数据库分离):
- 本脚本只写入 data/upstream/ 目录下的文件，绝不读取、修改或覆盖 data/custom/ 与 teams/！
- 下游工具 (nte_db.py / team_optimizer.js) 运行时动态合并 data/upstream/ + data/custom/。

用法:
  python scripts/sync_ntetools.py                  # 在线从 https://www.ntetools.com/dps/ 拉取并更新
  python scripts/sync_ntetools.py --from-html <p>  # 从本地已下载的 ntetools_dps.html 解析更新
"""

import argparse
import hashlib
import json
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
UPSTREAM_DIR = REPO_ROOT / "data" / "upstream"
SOURCE_URL = "https://www.ntetools.com/dps/"


def fetch_html(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (oknte-axis sync)"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def extract_scripts(html: str) -> dict[str, str]:
    out = {}
    for m in re.finditer(r'<script[^>]*id=["\']([^"\']+)["\'][^>]*>(.*?)</script>', html, re.S):
        out[m.group(1)] = m.group(2)
    return out


def extract_rotations(core_js: str) -> dict:
    """从 core316 提取角色标准手法字典 (rules / lead / sub)."""
    rot = {"rules": {}, "lead": {}, "sub": {}}
    idx = core_js.find("const lead={")
    if idx == -1:
        return rot
    block = core_js[max(0, idx - 800):min(len(core_js), idx + 1200)]
    for key, pat in [
        ("rules", r"const\s+rules\s*=\s*\{([^}]*)\}"),
        ("lead", r"const\s+lead\s*=\s*\{([^}]*)\}"),
        ("sub", r"const\s+sub\s*=\s*\{([^}]*)\}"),
    ]:
        m = re.search(pat, block, re.S)
        if not m:
            continue
        for km in re.finditer(r"['\"]([^'\"]+)['\"]\s*:\s*['\"]([^'\"]+)['\"]", m.group(1)):
            rot[key][km.group(1)] = km.group(2)
    return rot


def sync(html: str, source_label: str):
    UPSTREAM_DIR.mkdir(parents=True, exist_ok=True)
    scripts = extract_scripts(html)
    required = ("base316", "arc316", "default-profiles", "core316")
    missing = [k for k in required if k not in scripts]
    if missing:
        raise RuntimeError(f"上游 HTML 结构变化，缺少 script id: {missing}")

    # 1. 保存完整上游单页镜像 (供 team_optimizer.js 原生运行)
    (UPSTREAM_DIR / "ntetools_dps.html").write_text(html, encoding="utf-8")

    # 2. 提取 default-profiles (36+ 角色技能/倍率/倾陷/Buff 模板)
    profiles = json.loads(scripts["default-profiles"])
    (UPSTREAM_DIR / "ntetools_profiles.json").write_text(
        json.dumps(profiles, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 3. 提取 ARC_DATA (全弧盘数据)
    m_arc = re.search(r"const\s+ARC_DATA\s*=\s*(\[.*\]);", scripts["arc316"], re.S)
    arcs = json.loads(m_arc.group(1)) if m_arc else []
    (UPSTREAM_DIR / "ntetools_arcs.json").write_text(
        json.dumps(arcs, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 4. 提取 CHARACTERS (合并 base316 + default-profiles 中的新增角色如妮夏)
    m_chars = re.search(r"const\s+CHARACTERS\s*=\s*(\[.*?\]);", scripts["base316"], re.S)
    chars = json.loads(m_chars.group(1)) if m_chars else []
    seen = {c["id"] for c in chars}
    for p in profiles:
        b = p.get("state", {}).get("base", {})
        cid = b.get("charId")
        if cid and cid not in seen:
            chars.append({
                "id": cid,
                "name": p["name"].split("-")[0],
                "star": "S",
                "element": b.get("attribute", ""),
                "arcType": b.get("arcType", ""),
                "role": b.get("role", ""),
            })
            seen.add(cid)
    (UPSTREAM_DIR / "ntetools_characters.json").write_text(
        json.dumps(chars, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 5. 提取标准手法简写表
    rotations = extract_rotations(scripts["core316"])
    (UPSTREAM_DIR / "ntetools_rotations.json").write_text(
        json.dumps(rotations, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 6. 写入上游同步元信息
    meta = {
        "source": source_label,
        "synced_at_utc": datetime.now(timezone.utc).isoformat(),
        "html_sha256": hashlib.sha256(html.encode("utf-8")).hexdigest(),
        "html_bytes": len(html.encode("utf-8")),
        "counts": {
            "characters": len(chars),
            "profiles": len(profiles),
            "arcs": len(arcs),
        },
        "note": "仅覆盖 data/upstream/，绝不修改 data/custom/ 与 teams/。",
    }
    (UPSTREAM_DIR / "ntetools_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("同步完成 (仅更新 data/upstream/，data/custom/ 保持原样):")
    print(json.dumps(meta, ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser(description="从 ntetools.com/dps/ 同步上游角色/技能/弧盘数据")
    ap.add_argument("--from-html", type=Path, default=None, help="从本地 HTML 文件解析而非联网拉取")
    args = ap.parse_args()
    if args.from_html:
        html = args.from_html.read_text(encoding="utf-8")
        sync(html, f"local:{args.from_html.name}")
    else:
        print(f"正在拉取 {SOURCE_URL} ...")
        html = fetch_html(SOURCE_URL)
        sync(html, SOURCE_URL)


if __name__ == "__main__":
    main()
