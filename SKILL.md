---
name: oknte-axis
description: ok-nte（异环自动战斗框架 v1.6.5+）自定义队伍配队、排轴与调试手册，融合 ntetools.com/dps 战力云同源数据引擎与 wk321425/okww-axis 做轴工程方法论。凡是在 ok-nte 里做新队伍轴、改启动轴/循环轴、基于角色箱子算 DPS 推荐配队、查角色技能倍率/倾陷/环合/Buff、读 ok-script.log 复盘排查、从录屏或攻略视频抽帧测后摇、校验或归档 external_chars 队伍代码，都按本手册执行。
---

# ok-nte 战斗轴制作与配队手册 (`oknte-axis`)

本手册可在任意 AI 对话中直接从 GitHub 仓库（`https://github.com/Weeb-Z/oknte-axis`）按需加载使用，无需安装全局 Skill。

**回复一律使用中文**。

---

## 0. 环境与目录速查

| 项目 | 路径 |
|---|---|
| `ok-nte` 工作目录 | `F:\Software\ok-nte\data\apps\ok-nte\working`（或环境变量 `OKNTE_WORKING`） |
| 自带 Python 3.12（含 `cv2`/`numpy`/`onnxocr`） | `F:\Software\ok-nte\data\apps\ok-nte\python\python.exe` |
| Node.js（用于运行战力云同源配队引擎） | `node`（v20+） |
| 外部自定义队伍脚本 | `<working>\user_data\custom_chars\external_chars\<队名>\*.py` |
| 预设与角色头像绑定库 | `<working>\user_data\custom_chars\db.json` |
| 实时战斗日志（每日轮转） | `<working>\logs\ok-script.log` |
| 官方内置角色实现（只读，**绝不修改 `src/`**） | `<working>\src\char\*.py` |

### 数据库分离约定（重要）
- **`data/upstream/`**：由 `scripts/sync_ntetools.py` 自动从 `https://www.ntetools.com/dps/` 刷新，**只读勿手改**；
- **`data/custom/`**：保存用户个人角色箱子（`user_roster.json`）、实机测得的动画冻结/后摇表（`frame_timings.json`）与手工备注（`custom_overrides.json`），**上游同步永不覆盖**；
- **`teams/`**：归档已验证的 `external_chars` 队伍轴代码。

### 配套 CLI 工具（位于仓库 `scripts/` 下）
- `python scripts/sync_ntetools.py`：一键拉取最新 `ntetools.com/dps/` 数据并只更新 `data/upstream/`。
- `python scripts/nte_db.py list | char <名> | team <名1> ... | arcs [关键词]`：合并读取 `data/upstream` + `data/custom` 实机后摇。
- `node scripts/team_optimizer.js [--roster data/custom/user_roster.json] [--lock 角色1,角色2,...] [--no-tilt]`：运行战力云同源引擎计算严格单主C规则下的 1/2/3 队最优解（直接输出与网页端一致的队伍 DPS）。
- `python scripts/run_report.py [--last 4] [--session -1 --full]`：一键解析 `ok-script.log` 复盘每场切人、环合、假切人（`fallback`）、拦截假 Q、警告与声音闪避。
- `python scripts/check_team.py <队名>`：语法 + `CharRegistry` + v1.6.5 Hook 静态检查。
- `python scripts/video_probe.py info|frame|sheet <video.mp4>`：OpenCV 视频抽帧测真实后摇与冷却。

---

## 1. 做一条 `ok-nte` 轴的 7 个标准阶段

### A. 立项与配队
1. 若上游版本已更新，先运行 `python scripts/sync_ntetools.py` 刷新 `data/upstream/`（不影响 `data/custom/`）；
2. 用 `node scripts/team_optimizer.js` 计算目标阵容 DPS（**严格遵守单队仅 1 个 `主力输出` 模板规则**，切勿把只有主C模板的薄荷/白藏/海月硬塞进副C位）；
3. 用 `nte_db.py team ...` 核对 4 名角色是否在 `ok-nte` 的 `src/char/` 中有官方内置父类；
4. 修改任何已有线上可用轴前，先完整备份原 `.py` 文件；绝不修改 `src/` 官方代码。

### B. 学机制
- 结合 `nte_db.py char <角色名>`（上游倍率/倾陷/环合/Buff + `data/custom/frame_timings.json` 实机耗时），确认每个角色的伤害占比、核心联动与 CD 周期。

### C. 扒轴 / 设计时间轴
- 如有录屏或攻略视频，先用 `video_probe.py` 抽帧量真实切人点、大招冻结和技能后摇；
- 输出「启动流程 + 循环阶段」文字与可视化流程图与用户对齐。

### D. 写代码（`ok-nte v1.6.5` `CombatPlanner` 架构）
- 使用 `CombatPlanner` + `request_route([...]).on_fulfilled(...)` 分段严格编排，不照搬 `ok-ww` 的硬宏引擎；
- 总控角色设 `combat_start_priority=100`，其余设 `0`；4 人全设 `self.planner_handles_arc = True` 与 `max_field_time = 0`；
- `describe_role(self)`、`combat_plan(self)` 无额外必填参数；副角色 `plan.entry` 首行必须写 `if self.combat_context.has_active_request(): return`。

### E. 离线干跑 + 静态检查
- 写校准仿真脚本模拟至少 2~3 轮大循环（覆盖真实大招冻结时长、16s E CD、切人 CD 及动态分支），确保 0 漏招、单步驻场 ≥ 1.15s；
- 运行 `python scripts/check_team.py <目录名>` 确认 0 Error。

### F. 实机迭代
- 第一步先运行 `python scripts/run_report.py` 读日志，找出真实根因（假切人 `fallback` / 假 Q / 超时截断 / 闪避丢弃），不要盲改常数；
- 把实测出的新角色冻结时长与 CD 周期回写到 `data/custom/frame_timings.json` 沉淀复用。

### G. 定稿与归档
- 将验证通过的脚本同步归档到本仓库 `teams/<队名>/`；
- 若用户希望免手动点「固定」方案：在 `ok-nte` 扫描角色头像特征并关闭所有 `is_fixed`，多队不重人天然全自动识别，重人角色可在统一入口类里按队友构成动态分流。

---

## 2. `ok-nte` 核心 12 条铁律

1. **单步最短非冻结驻场 ≥ 1.15s**：规避 1.0~1.1s 全局换人冷却导致的 `conf 0.202 / detected by char index fallback` 假切人。
2. **真 Q 动画耗时校验（≥ 1.0s）**：过滤刚切人 UI 闪烁导致的 `0.08~0.41s` 假 Q 误判。
3. **`time_elapsed_accounting_for_freeze(start)` 严格 `>` 陷阱**：在 `click_skill()` **之前**记录 `cast_start = self.clock.now()`。
4. **能 A 就别干等**：等 CD 或充能时持续平 A。
5. **环合满 2 帧去抖**：连读 2 帧间隔 `0.05s` 防单帧特效误判。
6. **覆写 `wait_intro` 早退**：上限 `0.65~0.70s`，技能/大招亮起立刻早退。
7. **绝不修改 `src/` 官方代码**。
8. **实机耗时优先于面板估算**（如官方 `click_zankou_skill` 含 1~2s 硬绑普攻）。
9. **长按重击必须包在 `try/finally: mouse_up()` 中**。
10. **攻击循环 `sleep` 保持短小（`0.05~0.14s`）**，防止声音闪避超 250ms 被丢弃。
11. **路由步骤交棒不在大招演出中**。
12. **改前必备份，只改用户点名的轴**。

---

## 3. 参考文档
- `references/judgment-and-fallback.md`
- `references/oknte-pitfalls.md`
- `references/video-extraction.md`
- `data/schema.md`
