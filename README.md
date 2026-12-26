# oknte-axis

**ok-nte（《异环》自动战斗框架 v1.6.5+）全自动配队计算、排轴制作与实机复盘工程套件。**

融合了：
- **[异环 · 战力云 (`ntetools.com/dps/`)](https://www.ntetools.com/dps/)** 同源全角色数值、技能倍率、倾陷/环合公式与 DPS 配队引擎；
- **[`wk321425/okww-axis`](https://github.com/wk321425/okww-axis)** 的 7 阶段实机做轴工程方法论（判据去抖、保底分界、视频抽帧测后摇、干跑仿真、一键日志复盘）；
- **`ok-nte v1.6.5`** `CombatPlanner` / `request_route` / `SoundCombatContext` 实战验证沉淀。

---

## 如何在任意 AI 对话中按需激活（无需安装全局 Skill）

以后开启新对话要做新队排轴或排查日志时，直接把本仓库链接发给 AI 并说：

> 请阅读 `https://github.com/Weeb-Z/oknte-axis` 中的 `SKILL.md` 与 `references/`，按本仓库的 `oknte-axis` 规范为本次对话生成做轴工作流。如需更新最新角色数值，先运行 `python scripts/sync_ntetools.py`。

AI 拉取或读取仓库中的 `SKILL.md`、`references/`、`data/` 与 `scripts/` 后，即可在当前对话中拥有完整的配队、排轴、仿真与复盘能力。

---

## 双层数据分离架构（更新上游不覆盖个人数据）

详见 [data/schema.md](data/schema.md)：

- **`data/upstream/`（上游只读同步层）**：由 `python scripts/sync_ntetools.py` 一键从 `https://www.ntetools.com/dps/` 抓取刷新，保存最新角色、技能模板、弧盘与战力云引擎镜像；
- **`data/custom/`（用户独立持久化层）**：保存你的角色箱子与觉醒（`user_roster.json`）、实机日志测得的真实大招冻结/后摇/冷却表（`frame_timings.json`）、以及手工修正备注（`custom_overrides.json`）。**执行 `sync_ntetools.py` 时绝不会触碰 `data/custom/` 与 `teams/`。**

---

## 常用命令速查

```bash
# 1. 一键同步 ntetools.com/dps/ 最新上游数据（不碰 data/custom/）
python scripts/sync_ntetools.py

# 2. 查询角色技能倍率、倾陷值、实机实测后摇与 ok-nte 内置类
python scripts/nte_db.py list
python scripts/nte_db.py char 残虹
python scripts/nte_db.py team 妮夏 法帝娅 哈尼娅 翳

# 3. 基于战力云同源引擎计算 1/2/3 队最优配队（严格单主C规则，与网页端一致）
node scripts/team_optimizer.js
node scripts/team_optimizer.js --lock 娜娜莉,零,九原,浔,残虹,达芙蒂尔,早雾,阿德勒

# 4. 一键解析 ok-nte 实机日志 (ok-script.log)
python scripts/run_report.py --last 4

# 5. 交付实机前的静态检查 + ok-nte v1.6.5 Hook 校验
python scripts/check_team.py 残虹倾陷_早雾12324轴

# 6. 从攻略视频/实机录屏抽帧测后摇与冷却
python scripts/video_probe.py sheet demo.mp4 --start 10 --end 25 --step 0.5 --out sheet.jpg
```

---

## 目录结构

```
oknte-axis/
├── README.md
├── SKILL.md                      # 供 AI 阅读的完整做轴技能手册
├── references/                   # 判据去抖、ok-nte 深坑、视频扒轴指南
├── data/
│   ├── schema.md                 # 数据分离规范
│   ├── upstream/                 # 上游 ntetools 同步层 (可随时一键覆盖刷新)
│   └── custom/                   # 用户角色箱子、实机后摇表、手工备注 (永久保留)
├── scripts/                      # 同步、查库、配队优化、日志复盘、静态检查、抽帧工具
└── teams/                        # 已验证的 ok-nte external_chars 队伍轴归档
    ├── 残虹倾陷_早雾12324轴/     # 残虹+达芙蒂尔+早雾+阿德勒 (v3 压缩充能期 + 25ms声音闪避 + 达芙Q防空等)
    ├── 浔娜图解循环轴/           # 零+娜娜莉+九原+浔 (v2 全节点防假切人 + 提速3.7s/轮 + 25ms声音闪避)
    ├── 妮夏暗咒核爆轴/           # 妮夏+哈尼娅/早雾+达芙蒂尔+残虹 (吃满双黯星+常驻浊燃+三色失谐)
    ├── 妮夏法帝娅带奶轴/         # 实战均衡1队: 妮夏+法帝娅+达芙蒂尔+哈尼娅 (102.6k 带奶 + 双黯星)
    ├── 薄荷残虹带盾轴/           # 实战均衡3队: 薄荷+残虹+早雾+阿德勒 (68.8k 带盾 + 覆纹 + 闪避接E×5)
    └── 妮夏魂核爆发轴/           # 早期无达芙原型 (锁死残虹队时的妥协版)
```
