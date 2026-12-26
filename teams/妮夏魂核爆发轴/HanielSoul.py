"""妮夏魂核爆发轴 - 2号位可替换极限增伤位 哈尼娅 (HanielSoul, 6觉).

当不需要生存位、追求极限 DPS (4605 DPS) 时，在预设里把 2号位从 FadiaSoul 换为 HanielSoul 即可无缝兼容:
[2] 哈尼娅 Q(增强领域) -> E(协同增益) -> [3] 白藏 Q->E -> [4] 薄荷 Q->E -> [1] 妮夏爆发.
"""

from src.char.Haniel import Haniel
from src.combat.planner import FieldClaim, Planner, RoleProfile


class HanielSoul(Haniel):
    en_name = "HanielSoul"
    cn_name = "哈妮娅"
    _nsoul_role = "support_blue"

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
            role=Planner.Role.SUPPORT,
            field_preference=Planner.FieldPreference.SETUP_ONLY,
            max_field_time=0,
            combat_start_priority=100 if self._is_nsoul_team_active() else 0,
        )

    def _find_nsoul_team(self):
        roles = {}
        for char in self.task.chars:
            if char is None or char.is_dead:
                continue
            r = getattr(char, "_nsoul_role", None)
            if r:
                roles[r] = char
        if all(k in roles for k in ("nitsa", "support_blue", "baicang", "mint")):
            return roles["nitsa"], roles["baicang"], roles["mint"]
        return None

    def _is_nsoul_team_active(self) -> bool:
        return not self.is_dead and self._find_nsoul_team() is not None

    def combat_plan(self):
        if not self._is_nsoul_team_active():
            return super().combat_plan()
        plan = self.plan()
        self.register_ultimate(plan, add_tags=Planner.ActionTag.TEAM_BUFF)
        self.register_skill(plan, add_tags=Planner.ActionTag.TEAM_BUFF)
        if not self.combat_context.has_strict_route() and not self.combat_context.has_active_request():
            plan.add(FieldClaim.strict(reason="start nitsa haniel burst rotation"))
        plan.entry = self.perform_nsoul_entry
        return plan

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

    def perform_nsoul_entry(self):
        if self.combat_context.has_active_request():
            return
        if self._find_nsoul_team() is None:
            super().perform_entry()
            return
        self.step_qe()
        self._schedule_tail()

    def _schedule_tail(self):
        team = self._find_nsoul_team()
        if team is None:
            return
        nitsa, baicang, mint = team
        handle = self.combat_context.request_route(
            [baicang.step_qe, mint.step_qe_cycle, nitsa.step_burst],
            reason="nitsa haniel rotation tail",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_full_loop)

    def _schedule_full_loop(self):
        team = self._find_nsoul_team()
        if team is None:
            return
        nitsa, baicang, mint = team
        handle = self.combat_context.request_route(
            [self.step_qe, baicang.step_qe, mint.step_qe_cycle, nitsa.step_burst],
            reason="nitsa haniel rotation loop",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_full_loop)

    def _ensure_min_dwell(self, step_start: float):
        while self.time_elapsed_accounting_for_freeze(step_start) < self.MIN_SWITCH_DWELL:
            self.check_combat()
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)

    def step_qe(self) -> bool:
        step_start = self.clock.now()
        self.logger.info(f"HanielSoul: step_qe [2] (has_intro={self.has_intro})")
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
                    break
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)
        self._ensure_min_dwell(step_start)
        self.logger.info(f"HanielSoul: step_qe end (q_ok={q_ok}, e_ok={e_ok})")
        return True

    def reset_state(self):
        super().reset_state()
        self._last_q_cast = None
        self._last_e_cast = None

    def on_combat_end(self, chars):
        super().on_combat_end(chars)
        self._last_q_cast = None
        self._last_e_cast = None
