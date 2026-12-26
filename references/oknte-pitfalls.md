# ok-nte v1.6.5 框架深坑速查 (`oknte-pitfalls.md`)

## 1. `time_elapsed_accounting_for_freeze(start)` 严格大于 `>` 陷阱
- 源码判定：`if fstart > start:`（严格不等号）。
- 如果你在 `click_skill()` **之后**才记 `self._last_e_cast = self.clock.now()`，而紧接着立刻放了 Q（`fstart == start`），这次 Q 的 3.6~5.8s 冻结时间**不会被扣除**，导致 CD 算早 4~6 秒。
- **正确写法**：永远在调用 `click_skill()` **之前**捕获 `cast_start = self.clock.now()`，确认成功后再 `self._last_e_cast = cast_start`。

## 2. `CombatPlanner` 严格路由与 `plan.entry` 冲突
- 当总控通过 `request_route([...])` 锁定严格路线时，框架也会为非当前步骤保留常规 `entry`。
- 所有非总控角色的 `plan.entry` 第一行**必须**写：
  ```python
  if self.combat_context.has_active_request():
      return
  ```
- 并且 4 人统一设置 `self.planner_handles_arc = True` 和 `max_field_time = 0`，避免 planner 抢切或超时强切。

## 3. `BaseChar.perform()` 会先调 `wait_intro()`
- 每次切入角色触发 `has_intro=True` 时，框架会先走 `wait_intro()`（默认 1.5s 硬等）。
- 必须覆写 `wait_intro` 缩短上限（如 `0.65~0.70s`）并在技能/大招亮起时立即早退，否则整轮循环白亏 4~6 秒。

## 4. `db.json` 固定方案 vs 头像自动识别
- 勾选「固定」(`is_fixed: true`) 时，框架直接按槽位 0..3 加载预设的 `impl_id`，**完全忽略当前队伍是谁**（切换游戏队伍不改固定方案会直接张冠李戴跑错轴）。
- 取消所有 `is_fixed` 并在界面录入角色头像特征（`db["characters"]` + `features/`）后，框架会通过 `get_char_by_pos()` 自动认人加载各自绑定的 `impl_id`；多队不重人时天然全自动切轴，多队重人时可在统一角色类里按 `self.task.chars` 动态分流。

## 5. 声音闪避 (`SoundCombatContext`) 机制
- `SoundListener` 后台 25ms 轮询音频；但 `AutoCombatTask` 仅在 `sleep_check()` 中消费闪避指令，且默认 `sleep_check_interval = 0.1s`（100ms），闪避指令 250ms 未消费会被丢弃（`Sound action discarded after timeout: dodge`）。
- `BaseChar._finish_skill_action` 期间设 `skip.all = True` 会屏蔽闪避。编写站场攻击循环时保持单次 `sleep` 短小（`0.05~0.14s`）、不要用长 `down_time` 堵死主线程，即可显著减少丢闪。

## 6. 官方角色内置动作隐藏耗时
- `Zankou.click_zankou_skill()`：黄E 后硬绑 `continues_normal_attack(1)`（1s），紫E 后硬绑 `continues_normal_attack(2)`（2s）且期间 `skip.sound_combat_context = True`；实测一组 `ee`（黄E+紫E）耗时 8~12s。
- `Daffodill.Q` 动画冻结实测 `5.7~5.9s`；`Sakiri.Q` `3.6s`；`Adler.Q` `3.1s`；`Zankou.Q1+Q2` `~9.8s`；`Hotori.Q` 时停 `~13.8s`。
