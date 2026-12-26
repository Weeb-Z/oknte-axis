# 判据、计时与保底设计规范（ok-nte 版）

融合 `okww-axis` 实机经验与 `ok-nte v1.6.5` 实测数据整理。

## 1. 每一格动作先分三类：判据 / 锚点+计时 / 纯计时
- **有可靠视觉状态翻转 → 优先用判据**（如 `skill_available()`、`ultimate_available()`、`find_zankou_skill()`、`find_ult_purple()`、`has_cd("skill")`）。
- **视觉信号易抖或晚 0.3~1s → 用“锚点 + 非冻结计时”**（如在 `click_skill()` 前捕获 `cast_start`，用 `time_elapsed_accounting_for_freeze(cast_start)` 对齐 16s E CD / 26s 早雾 Q 周期）。
- **无 UI 图标的固定动作（如达芙 Q 后 2 次特殊平 A、平 A 3 次）→ 固定时长 + 最低驻场保护**。

## 2. 四大实机高频去抖与防错规则
1. **单步最短驻场 ≥ 1.15s (`_ensure_min_dwell`)**：
   - `ok-nte` 实机测得全局换人冷却约 `1.0~1.1s`；若某步在 `0.25~0.70s` 就切下一人，日志会出现 `conf 0.202 active_marker / detected by char index fallback / end 0.016s`，实际停留在原角色导致下一人技能全丢。
   - 写法：步骤开头记 `step_start = self.clock.now()`，结束前 `while self.time_elapsed_accounting_for_freeze(step_start) < 1.15: self.normal_attack(); self.sleep(0.12)`。
2. **真大招耗时过滤 (`REAL_Q_MIN_DURATION = 1.0s`)**：
   - 切人瞬间 UI 闪烁会让 `click_ultimate()` 走无动画分支在 `0.08~0.41s` 返回 `True`。
   - 凡依赖“是否放出 Q”来决定后续分支（如达芙 Q 后切回特殊平 A、早雾 Q 计时），必须以 `self.clock.now() - t0 >= 1.0` 确认是真大招。
3. **环合满 2 帧去抖**：
   - 单帧 `is_cycle_full()` 会被特效光效骗过；连续两帧相隔 `0.04~0.06s` 均为 `True` 才交接。
4. **后台状态直接读取**：
   - `BaseChar.ultimate_available()` 在非当前角色时会自动调用 `self.task.ultimate_available(self.index)` 检测右侧头像大招满亮；`skill_available()` 会检测 `not self.task.has_cd("skill", self.index)`。可直接用于充能段与爆发段的动态冷却同步。

## 3. 保底的分界线（源自 `okww-axis` 原则 7）
- **默认开启的保底（只花时间、不乱改状态）**：等技能 CD 窗口内持续平 A、切人驻场补足到 1.15s、`try/finally` 松开重击按键、超时上限兜底防止卡死。
- **谨慎开启的保底（会改变游戏状态）**：不要在不确定技能是否放出时无脑补打额外大招或强行重跑整套连招；少打一下轻伤，打错一下毁整轮冷却对齐。
