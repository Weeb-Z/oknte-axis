"""妮夏魂核爆发轴 - 4号位 薄荷 (MintSoul, 6觉灵系高频副C & 环合交接位).

[4] 薄荷(6觉 · 灵): Q -> E + 短普攻补满环合 (最多补 2.2s, 满环合立刻交接给 [1] 妮夏吃环合入场爆发).
"""

from src.char.Mint import Mint
from src.combat.planner import Planner, RoleProfile


class MintSoul(Mint):
    en_name = "MintSoul"
    cn_name = "薄荷"
    _nsoul_role = "mint"

    Q_WAIT_TIMEOUT = 2.0
    E_WAIT_TIMEOUT = 6.5
    SKILL_TIMEOUT = 3.0
    POST_E_CYCLE_FILL_MAX = 2.2   # E 后最多短打普攻补环合秒数 (满环合立刻切妮夏)
    MIN_SWITCH_DWELL = 1.18
    REAL_Q_MIN_DURATION = 1.0
    ATTACK_INTERVAL = 0.12
    INTRO_POLL_INTERVAL = 0.06

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.planner_handles_arc = True
        self._last_q_cast = None
        self._last_e_cast = None

    def describe_role(self):
        return RoleProfile(
            role=Planner.Role.SUB_DPS,
            field_preference=Planner.FieldPreference.SETUP_ONLY,
            max_field_time=0,
            combat_start_priority=0,
        )

    def _is_nsoul_team_active(self) -> bool:
        roles = {
            getattr(c, "_nsoul_role", None)
            for c in self.task.chars
            if c is not None and not c.is_dead
        }
        return {"nitsa", "support_blue", "baicang", "mint"}.issubset(roles)

    def combat_plan(self):
        if not self._is_nsoul_team_active():
            return super().combat_plan()
        plan = self.plan()
        self.register_ultimate(plan)
        self.register_skill(plan)
        plan.entry = self.perform_nsoul_entry
        return plan

    def perform_nsoul_entry(self):
        if self.combat_context.has_active_request():
            return
        self.step_qe_cycle()

    def wait_intro(self, time_out=-1, click=True):
        if not self.has_intro:
            return
        if not self._is_nsoul_team_active():
            super().wait_intro(time_out=time_out, click=click)
            return
        duration = min(
            self.INTRO_MOTION_FREEZE_DURATION if time_out < 0 else time_out,
            0.65,
        )
        timer = self.clock.timer(timeout=duration)
        while not timer.expired():
            if self.ultimate_available() or self.skill_available():
                break
            if click:
                self.click()
            self.sleep(self.INTRO_POLL_INTERVAL)

    def _is_cycle_full_stable(self) -> bool:
        if not self.is_cycle_full():
            return False
        self.sleep(0.05)
        return bool(self.is_cycle_full())

    def _ensure_min_dwell(self, step_start: float):
        while self.time_elapsed_accounting_for_freeze(step_start) < self.MIN_SWITCH_DWELL:
            self.check_combat()
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)

    def step_qe_cycle(self) -> bool:
        """[4] 薄荷 Q -> E + 短普攻补环合交接给 [1] 妮夏."""
        step_start = self.clock.now()
        self.logger.info(f"MintSoul: step_qe_cycle [4] (has_intro={self.has_intro})")
        q_ok = False
        if self.task.combat_session.use_ultimate:
            qt = self.clock.timer(timeout=self.Q_WAIT_TIMEOUT)
            while not qt.expired():
                self.check_combat()
                if self.ultimate_available():
                    t0 = self.clock.now()
                    if self.click_ultimate():
                        dur = self.clock.now() - t0
                        if dur >= self.REAL_Q_MIN_DURATION:
                            self._last_q_cast = t0
                            q_ok = True
                            self.logger.info(f"MintSoul: real Q cast ({dur:.2f}s)")
                        else:
                            self.logger.warning(f"MintSoul: Q animation too short ({dur:.2f}s)")
                        break
                self.normal_attack()
                self.sleep(self.ATTACK_INTERVAL)

        e_ok = False
        et = self.clock.timer(timeout=self.E_WAIT_TIMEOUT)
        while not et.expired():
            self.check_combat()
            if self.skill_available():
                cast_start = self.clock.now()
                if self.click_skill(time_out=self.SKILL_TIMEOUT):
                    self._last_e_cast = cast_start
                    e_ok = True
                    self.logger.info(f"MintSoul: E cast confirmed in {et.elapsed():.2f}s")
                    break
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)
        if not e_ok:
            self.logger.warning(f"MintSoul: E unavailable within {self.E_WAIT_TIMEOUT:.1f}s")

        # 短补普攻尝试拉满环合, 让 [1] 妮夏吃环合切入爆发
        fill_timer = self.clock.timer(timeout=self.POST_E_CYCLE_FILL_MAX)
        while not fill_timer.expired():
            self.check_combat()
            if self._is_cycle_full_stable():
                break
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)

        self._ensure_min_dwell(step_start)
        self.logger.info(
            f"MintSoul: step_qe_cycle end (q_ok={q_ok}, e_ok={e_ok}, cycle_full={bool(self.is_cycle_full())})"
        )
        return True

    def reset_state(self):
        super().reset_state()
        self._last_q_cast = None
        self._last_e_cast = None

    def on_combat_end(self, chars):
        super().on_combat_end(chars)
        self._last_q_cast = None
        self._last_e_cast = None
