"""妮夏魂核爆发轴 - 3号位 白藏 (BaicangSoul, 速切咒系副C).

[3] 白藏(0觉 · 咒): 速切 Q -> E 挂咒并触发魂+咒异能反应, 不抢占主 C 妮夏的站场窗口.
"""

from src.char.Baicang import Baicang
from src.combat.planner import Planner, RoleProfile


class BaicangSoul(Baicang):
    en_name = "BaicangSoul"
    cn_name = "白藏"
    _nsoul_role = "baicang"

    Q_WAIT_TIMEOUT = 2.0
    E_WAIT_TIMEOUT = 6.5
    SKILL_TIMEOUT = 3.0
    MIN_SWITCH_DWELL = 1.18
    REAL_Q_MIN_DURATION = 1.0
    ATTACK_INTERVAL = 0.14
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
        self.step_qe()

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

    def _ensure_min_dwell(self, step_start: float):
        while self.time_elapsed_accounting_for_freeze(step_start) < self.MIN_SWITCH_DWELL:
            self.check_combat()
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)

    def step_qe(self) -> bool:
        """[3] 白藏速切 Q -> E."""
        step_start = self.clock.now()
        self.logger.info(f"BaicangSoul: step_qe [3] (has_intro={self.has_intro})")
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
                            self.logger.info(f"BaicangSoul: real Q cast ({dur:.2f}s)")
                        else:
                            self.logger.warning(f"BaicangSoul: Q animation too short ({dur:.2f}s)")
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
                    self.logger.info(f"BaicangSoul: E cast confirmed in {et.elapsed():.2f}s")
                    break
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)
        if not e_ok:
            self.logger.warning(f"BaicangSoul: E unavailable within {self.E_WAIT_TIMEOUT:.1f}s")

        self._ensure_min_dwell(step_start)
        self.logger.info(f"BaicangSoul: step_qe end (q_ok={q_ok}, e_ok={e_ok})")
        return True

    def reset_state(self):
        super().reset_state()
        self._last_q_cast = None
        self._last_e_cast = None

    def on_combat_end(self, chars):
        super().on_combat_end(chars)
        self._last_q_cast = None
        self._last_e_cast = None
