"""浔+娜娜莉图解循环轴 - 2号位 娜娜莉 (NanallyDiagram).

按图解轴执行两段娜娜莉站场:
- 步骤 [5] 记录3: E -> Q -> R -> 一直A (至连续2帧满环合 且 零 1E CD 接近转好) -> 环合切零
- 步骤 [10] 副段: E -> (Q)(R) -> 一直A (至连续2帧满环合 且 2E 已走过 >=12s 确保下轮记录3不撞CD) -> 环合切零
"""

from src.char.BaseChar import BaseChar
from src.char.Nanally import Nanally
from src.combat.planner import Planner, RoleProfile


class NanallyDiagram(Nanally):
    en_name = "NanallyDiagram"
    cn_name = "娜娜莉"
    element = BaseChar.ElementType.GREEN
    _diagram_role = "nanally"

    # ---- 可微调参数区 ----
    E_WAIT_TIMEOUT = 2.8             # 等待 E 图标就绪上限
    SKILL_TIMEOUT = 3.0              # E 释放超时
    Q_WAIT_TIMEOUT = 4.5             # 边打边等 Q 就绪上限 (防声音闪避/索敌吞掉窗口)
    ARC_POST_DELAY = 0.12            # 放完 R 武器技后的短停顿
    ATTACK_TAP_INTERVAL = 0.14       # 一直A普攻点击间隔 (高频连点保持自动追击不打空)
    POST_Q_CHASE_W_DOWN = 0.16       # Q 过场后轻按 W 贴近目标时长 (设0关闭)
    CHASE_EVERY_TAPS = 6             # 每隔多少下普攻微步贴近一次
    CYCLE_CHASE_W_DOWN = 0.10        # 周期微步贴近 W 按下时长 (设0关闭)
    CYCLE_CONFIRM_DELAY = 0.06       # 环合满连续 2 帧防抖确认间隔
    ZERO_E_SYNC_ELAPSED = 12.8       # 步骤 [5] 切零前, 零 E 至少已走过冷却秒数 (切人+入场+Zero 4.5s容错精准衔接16s CD, 提速约1s/轮)
    STEP10_USE_QR = False            # 步骤 [10] 结尾是否交 (QR): False=保下轮步骤[5]记录3吃满全队Buff必开Q+R; 高充能可改True
    STEP10_MIN_E_ELAPSED = 9.8       # 步骤 [10] 离开前, 娜娜莉 E 至少走过非冻结秒数 (后续[11]->[1]->[2]->[3]->[4]实耗~7.0s, 9.8+7.0>=16s零撞CD且省~2.7s/轮)
    STEP5_A_CAP = 15.5               # 步骤 [5] 一直A 安全上限
    STEP10_A_CAP = 15.0              # 步骤 [10] 一直A 安全上限
    MIN_SWITCH_DWELL = 1.15          # 单步最短非冻结驻场时间 (防换人CD假切人)
    FAST_SOUND_CHECK_INTERVAL = 0.025  # 一直A期 25ms 轮询声音闪避标志 (不改阈值, 缩短约75ms反应延迟, 提升无奶队生存)
    INTRO_POLL_INTERVAL = 0.05       # 入场早退轮询间隔
    LOOP_TICK = 0.04                 # 通用轮询间隔

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.planner_handles_arc = True
        self._session_start = self.clock.UNSET
        self._last_e_cast = self.clock.UNSET
        self._last_q_cast = self.clock.UNSET

    def describe_role(self):
        return RoleProfile(
            role=Planner.Role.MAIN_DPS,
            max_field_time=0 if self._is_diagram_team_active() else 1.5,
            combat_start_priority=0,
        )

    def _find_zero(self):
        for char in self.task.chars:
            if char is not None and not char.is_dead and getattr(char, "_diagram_role", None) == "zero":
                return char
        return None

    def _is_diagram_team_active(self) -> bool:
        roles = {
            getattr(c, "_diagram_role", None)
            for c in self.task.chars
            if c is not None and not c.is_dead
        }
        return {"zero", "nanally", "jiuyuan", "hotori"}.issubset(roles)

    def _sync_combat_session(self):
        session = getattr(self.task, "_combat_session", None)
        combat_start = session.combat_start if session is not None else self.clock.UNSET
        if combat_start != self._session_start:
            self._session_start = combat_start
            self._last_e_cast = self.clock.UNSET
            self._last_q_cast = self.clock.UNSET

    def combat_plan(self):
        if not self._is_diagram_team_active():
            return super().combat_plan()
        plan = self.plan()
        self.register_skill(plan)
        self.register_ultimate(plan)
        plan.entry = self.perform_diagram_entry
        return plan

    def perform_diagram_entry(self):
        self._sync_combat_session()
        if self.combat_context.has_active_request():
            return
        self.step_loop_eqr_a()

    def wait_intro(self, time_out=-1, click=True):
        if not self.has_intro:
            return
        if not self._is_diagram_team_active():
            super().wait_intro(time_out=time_out, click=click)
            return
        duration = self.INTRO_MOTION_FREEZE_DURATION if time_out < 0 else time_out
        timer = self.clock.timer(timeout=duration)
        while not timer.expired():
            if self.skill_available() or self.ultimate_available():
                break
            if click:
                self.click()
            self.sleep(self.INTRO_POLL_INTERVAL)

    def _e_elapsed(self) -> float:
        if not self._last_e_cast:
            return 999.0
        return self.time_elapsed_accounting_for_freeze(self._last_e_cast)

    def _zero_e_ready_soon(self) -> bool:
        zero = self._find_zero()
        if zero is None or not zero.last_skill_time:
            return True
        return self.time_elapsed_accounting_for_freeze(zero.last_skill_time) >= self.ZERO_E_SYNC_ELAPSED

    def _nudge_toward_target(self, duration: float):
        if duration <= 0:
            return
        self.send_key("w", down_time=duration)

    def _is_cycle_full_stable(self) -> bool:
        if not self.is_cycle_full():
            return False
        self.sleep(self.CYCLE_CONFIRM_DELAY)
        return bool(self.is_cycle_full())

    def _try_cast_e(self, label: str) -> bool:
        timer = self.clock.timer(timeout=self.E_WAIT_TIMEOUT)
        while not timer.expired():
            self.check_combat()
            if self.skill_available():
                cast_start = self.clock.now()
                if self.click_skill(post_sleep=0, send_click=False, time_out=self.SKILL_TIMEOUT):
                    self._last_e_cast = cast_start
                    self.logger.info(f"NanallyDiagram: {label} E cast confirmed in {timer.elapsed():.2f}s")
                    return True
            self.normal_attack()
            self.sleep(self.LOOP_TICK)
        self.logger.warning(f"NanallyDiagram: {label} E unavailable within {self.E_WAIT_TIMEOUT:.1f}s")
        return False

    def _try_cast_q_and_r(self, label: str) -> bool:
        q_ok = False
        if self.task.combat_session.use_ultimate:
            q_timer = self.clock.timer(timeout=self.Q_WAIT_TIMEOUT)
            while not q_timer.expired():
                self.check_combat()
                if self.ultimate_available():
                    if self.click_ultimate():
                        self._last_q_cast = self.clock.now()
                        q_ok = True
                        self.logger.info(f"NanallyDiagram: {label} Q cast after {q_timer.elapsed():.2f}s")
                        self._nudge_toward_target(self.POST_Q_CHASE_W_DOWN)
                        break
                self.normal_attack()
                self.sleep(self.ATTACK_TAP_INTERVAL)
            if not q_ok:
                self.logger.info(f"NanallyDiagram: {label} Q skipped (not ready within {self.Q_WAIT_TIMEOUT:.1f}s)")

        # R: 武器/弧盘技能 (非阻塞按键, 未装备或冷却中也不卡轴)
        self.click_arc()
        if self.ARC_POST_DELAY > 0:
            self.sleep(self.ARC_POST_DELAY)
        return q_ok

    def _ensure_min_dwell(self, step_start: float):
        while self.time_elapsed_accounting_for_freeze(step_start) < self.MIN_SWITCH_DWELL:
            self.check_combat()
            self.normal_attack()
            self.sleep(self.ATTACK_TAP_INTERVAL)

    def _attack_until_ready(self, cap: float, ready_fn, label: str, step_start: float):
        """持续高频一直A, 周期微步贴近防打空, 25ms响应声音闪避, 满足连续2帧满环合 + 同步条件后立刻交接."""
        timer = self.clock.timer(timeout=cap)
        taps = 0
        prev_interval = getattr(self.task, "sleep_check_interval", 0.1)
        self.task.sleep_check_interval = min(prev_interval, self.FAST_SOUND_CHECK_INTERVAL)
        try:
            while not timer.expired():
                self.check_combat()
                if ready_fn() and self._is_cycle_full_stable():
                    break
                if self.CHASE_EVERY_TAPS > 0 and taps > 0 and (taps % self.CHASE_EVERY_TAPS == 0):
                    self._nudge_toward_target(self.CYCLE_CHASE_W_DOWN)
                self.normal_attack()
                taps += 1
                self.sleep(self.ATTACK_TAP_INTERVAL)
            self._ensure_min_dwell(step_start)
        finally:
            self.task.sleep_check_interval = prev_interval

        self.logger.info(
            f"NanallyDiagram: {label} handoff after {timer.elapsed():.2f}s "
            f"(e_elapsed={self._e_elapsed():.1f}s, cycle_full={bool(self.is_cycle_full())})"
        )

    def step_record3_eqr_a(self) -> bool:
        """步骤 [5] 记录3: EQR+一直A -> 满环合且零 1E 接近就绪时交接切零."""
        self._sync_combat_session()
        step_start = self.clock.now()
        self.logger.info("NanallyDiagram: step_record3_eqr_a [5] (记录3 EQR+一直A)")
        self._try_cast_e(label="step5")
        self._try_cast_q_and_r(label="step5")
        self._attack_until_ready(
            cap=self.STEP5_A_CAP,
            ready_fn=lambda: self.is_cycle_full() and self._zero_e_ready_soon(),
            label="step5",
            step_start=step_start,
        )
        return True

    def step_loop_eqr_a(self) -> bool:
        """步骤 [10]: E(QR)+一直A -> 默认留 Q+R 给下轮步骤 [5] 记录3 满Buff爆发, 满环合且 2E>=9.8s 后切零."""
        self._sync_combat_session()
        step_start = self.clock.now()
        self.logger.info(
            f"NanallyDiagram: step_loop_eqr_a [10] (E{'+QR' if self.STEP10_USE_QR else ''}+一直A)"
        )
        self._try_cast_e(label="step10")
        if self.STEP10_USE_QR:
            self._try_cast_q_and_r(label="step10")
        self._attack_until_ready(
            cap=self.STEP10_A_CAP,
            ready_fn=lambda: self.is_cycle_full() and self._e_elapsed() >= self.STEP10_MIN_E_ELAPSED,
            label="step10",
            step_start=step_start,
        )
        return True

    def reset_state(self):
        super().reset_state()
        self._session_start = self.clock.UNSET
        self._last_e_cast = self.clock.UNSET
        self._last_q_cast = self.clock.UNSET

    def on_combat_end(self, chars):
        super().on_combat_end(chars)
        self._session_start = self.clock.UNSET
        self._last_e_cast = self.clock.UNSET
        self._last_q_cast = self.clock.UNSET
