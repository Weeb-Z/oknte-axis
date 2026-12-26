# 数据分离规范 (`data/schema.md`)

本仓库采用 **双层数据分离架构**，确保上游数据源（`ntetools.com/dps/`）随游戏版本更新时，可以一键覆盖刷新而不破坏用户自己的角色箱子、实机测得的帧数/后摇数据和已调好的队伍轴。

```
data/
├── upstream/                    ← 上游只读同步层 (由 scripts/sync_ntetools.py 全量覆盖)
│   ├── ntetools_dps.html        ← 战力云完整引擎镜像 (供 team_optimizer.js 离线执行)
│   ├── ntetools_characters.json ← 全角色基础表 (id/name/star/element/arcType/role)
│   ├── ntetools_profiles.json   ← 36+ 套主C/副C/辅助技能倍率、倾陷、环合与 Buff 模板
│   ├── ntetools_arcs.json       ← 全弧盘数据表
│   ├── ntetools_rotations.json  ← 战力云内置的标准手法速查表
│   └── ntetools_meta.json       ← 上次同步时间、SHA256 与记录数
│
└── custom/                      ← 用户持久化层 (sync_ntetools.py 绝不触碰!)
    ├── user_roster.json         ← 你的角色箱子与觉醒等级 ({"角色名": 觉醒数})
    ├── frame_timings.json       ← ok-script.log / 录屏实测的真实动画冻结、后摇与 CD 周期
    └── custom_overrides.json    ← 手工补充的新角色备注或修正规则
```

## 更新流程

游戏出新角色或 `ntetools.com/dps/` 更新数值后，只需执行一条命令：

```bash
python scripts/sync_ntetools.py
```

- `data/upstream/*` 会自动更新为最新版；
- `data/custom/*` 与 `teams/*` **100% 保持原样不被覆盖**；
- `scripts/nte_db.py` 与 `scripts/team_optimizer.js` 在运行时自动合并两层数据（实测 `frame_timings.json` 优先覆盖理论估算值）。
