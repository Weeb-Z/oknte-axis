"""浔+娜娜莉图解循环轴 - 1号位 主角(零) (ZeroDiagram).

按图解轴执行 4 个节点:
- 步骤 [3] 记录1: Q+E (瞬满环合 -> 环合切九原)
- 步骤 [6]: E (瞬满环合 -> 环合切九原)
- 步骤 [9]: A (普攻补满环合 -> 环合切娜娜莉)
- 步骤 [11]: 吃环合入场触发创生, 不放 E/Q (保留给步骤 [3]) -> 切回浔 E
"""

from src.char.BaseChar import BaseChar
from src.char.Zero import Zero
from src.combat.planner import Planner, RoleProfile


class ZeroDiagram(Zero):
    en_name = "ZeroDiagram"
    cn_name = "零"
    element = BaseChar.ElementType.WHITE
    _diagram_role = "zero"

    # ---- 可微调参数区 ----
    SKILL_TIMEOUT = 3.0        # E 释放超时
    E_WAIT_TIMEOUT = 4.5       # 等待 16s E CD 转好上限
    Q_WAIT_TIMEOUT = 1.5       # 等待 Q 图标亮起上限
    A_CYCLE_TIMEOUT = 6.0      # 步骤 [9] 纯普攻打满环合上限
    CYCLE_FILL_TIMEOUT = 2.0   # 1E 后补满环合上限
    INTRO_HANDOFF_SETTLE = 1.15  # 步骤 [11] 环合入场稳定耗时 (确保创生结算且 >=1.15s 规避 1.0s 切人 CD 卡死)
    MIN_SWITCH_DWELL = 1.15    # 全节点最短非冻结驻场秒数 (防 0.25s 极速满环合触发假切人)
    FAST_SOUND_CHECK_INTERVAL = 0.025  # 普攻攒环合期 25ms 响应声音闪避 (不改阈值)
    CYCLE_CONFIRM_DELAY = 0.06 # 连续 2 帧环合满防抖间隔
    ATTACK_INTERVAL = 0.13     # 普攻间隔
    INTRO_POLL_INTERVAL = 0.08 # 入场早退轮询间隔

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.planner_handles_arc = True

    def describe_role(self):
        return RoleProfile(
            role=Planner.Role.SUB_DPS,
            field_preference=Planner.FieldPreference.SETUP_ONLY,
            max_field_time=0,
            combat_start_priority=0,
        )

    def _is_diagram_team_active(self) -> bool:
        roles = {
            getattr(c, "_diagram_role", None)
            for c in self.task.chars
            if c is not None and not c.is_dead
        }
        return {"zero", "nanally", "jiuyuan", "hotori"}.issubset(roles)

    def combat_plan(self):
        if not self._is_diagram_team_active():
            return super().combat_plan()
        plan = self.plan()
        self.register_ultimate(plan)
        self.register_skill(plan)
        plan.entry = self.perform_diagram_entry
        return plan

    def perform_diagram_entry(self):
        if self.combat_context.has_active_request():
            return
        self.step_e_cycle()

    def _wait_ultimate_unfreeze(self, start, click=True):
        return super()._wait_ultimate_unfreeze(start, click=False)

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

    def _is_cycle_full_stable(self) -> bool:
        if not self.is_cycle_full():
            return False
        self.sleep(self.CYCLE_CONFIRM_DELAY)
        return bool(self.is_cycle_full())

    def _try_cast_q(self) -> bool:
        if not self.task.combat_session.use_ultimate:
            return False
        timer = self.clock.timer(timeout=self.Q_WAIT_TIMEOUT)
        while not timer.expired():
            self.check_combat()
            if self.ultimate_available():
                return bool(self.click_ultimate(send_click=False))
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)
        return False

    def _try_cast_e(self, wait_timeout: float | None = None) -> bool:
        timeout = self.E_WAIT_TIMEOUT if wait_timeout is None else wait_timeout
        timer = self.clock.timer(timeout=timeout)
        while not timer.expired():
            self.check_combat()
            if self.skill_available():
                if self.click_skill(send_click=False, time_out=self.SKILL_TIMEOUT):
                    self.logger.info(f"ZeroDiagram: E cast confirmed in {timer.elapsed():.2f}s")
                    return True
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)
        self.logger.warning(f"ZeroDiagram: E unavailable after waiting {timeout:.1f}s")
        return False

    def _ensure_cycle_full(self, timeout: float):
        if self.is_cycle_full():
            return
        timer = self.clock.timer(timeout=timeout)
        while not timer.expired():
            self.check_combat()
            if self._is_cycle_full_stable():
                return
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)

    def _ensure_min_dwell(self, step_start: float):
        while self.time_elapsed_accounting_for_freeze(step_start) < self.MIN_SWITCH_DWELL:
            self.check_combat()
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)

    def step_qe_cycle(self) -> bool:
        """步骤 [3] 记录1: 1Q+1E (瞬满环合 -> 环合切九原)."""
        step_start = self.clock.now()
        self.logger.info("ZeroDiagram: step_qe_cycle [3] (记录1 1Q+E)")
        self._try_cast_q()
        self._try_cast_e(wait_timeout=2.5)
        self._ensure_cycle_full(self.CYCLE_FILL_TIMEOUT)
        self._ensure_min_dwell(step_start)
        self.logger.info(f"ZeroDiagram: step_qe_cycle end, cycle_full={bool(self.is_cycle_full())}")
        return True

    def step_e_cycle(self) -> bool:
        """步骤 [6]: 1E (瞬满环合 -> 环合切九原)."""
        step_start = self.clock.now()
        self.logger.info("ZeroDiagram: step_e_cycle [6] (1E)")
        self._try_cast_e(wait_timeout=self.E_WAIT_TIMEOUT)
        self._ensure_cycle_full(self.CYCLE_FILL_TIMEOUT)
        self._ensure_min_dwell(step_start)
        self.logger.info(f"ZeroDiagram: step_e_cycle end, cycle_full={bool(self.is_cycle_full())}")
        return True

    def step_a_cycle(self) -> bool:
        """步骤 [9]: 1A (浔大招后纯普攻打满环合 -> 环合切娜娜莉)."""
        step_start = self.clock.now()
        self.logger.info("ZeroDiagram: step_a_cycle [9] (1A打满环合)")
        timer = self.clock.timer(timeout=self.A_CYCLE_TIMEOUT)
        prev_interval = getattr(self.task, "sleep_check_interval", 0.1)
        self.task.sleep_check_interval = min(prev_interval, self.FAST_SOUND_CHECK_INTERVAL)
        try:
            # 至少打 1 下 A 确认衔接, 再连续 2 帧确认环合满
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)
            while not timer.expired():
                self.check_combat()
                if self._is_cycle_full_stable():
                    break
                self.normal_attack()
                self.sleep(self.ATTACK_INTERVAL)
            self._ensure_min_dwell(step_start)
        finally:
            self.task.sleep_check_interval = prev_interval
        self.logger.info(
            f"ZeroDiagram: step_a_cycle end in {timer.elapsed():.2f}s, "
            f"cycle_full={bool(self.is_cycle_full())}"
        )
        return True

    def step_intro_handoff(self) -> bool:
        """步骤 [11]: 吃娜娜莉满环合入场触发创生, 不消耗 E/Q -> 切回浔 E."""
        self.logger.info(f"ZeroDiagram: step_intro_handoff [11] (环合入场, has_intro={self.has_intro})")
        timer = self.clock.timer(timeout=self.INTRO_HANDOFF_SETTLE)
        while not timer.expired():
            self.check_combat()
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)
        return True
