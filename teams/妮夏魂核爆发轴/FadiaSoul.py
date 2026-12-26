"""妮夏魂核爆发轴 - 2号位 法帝娅 (FadiaSoul, 实战带生存总控).

[2] 法帝娅(1觉 · 魂 · 生存): 抢占开场先手 (combat_start_priority=100), 放 Q -> E 铺生存与魂系铺垫,
随后通过 CombatPlanner 严格编排: [3]白藏 Q->E -> [4]薄荷 Q->E+补环合 -> [1]妮夏站场爆发 -> 回到 [2].
"""

from src.char.Fadia import Fadia
from src.combat.planner import FieldClaim, Planner, RoleProfile


class FadiaSoul(Fadia):
    en_name = "FadiaSoul"
    cn_name = "法帝娅"
    _nsoul_role = "support_blue"

    # ---- 可微调参数区 ----
    Q_WAIT_TIMEOUT = 2.0          # 等待 Q 亮起上限
    E_WAIT_TIMEOUT = 6.5          # 等待 E 亮起上限 (边平A边等, 100% 兼容 16s E CD)
    SKILL_TIMEOUT = 3.0           # E 释放超时
    MIN_SWITCH_DWELL = 1.18       # 单步最短非冻结驻场时间 (防 1.0s 切人 CD 卡死)
    REAL_Q_MIN_DURATION = 1.0     # 真大招耗时门槛
    ATTACK_INTERVAL = 0.14        # 普攻间隔
    INTRO_POLL_INTERVAL = 0.06    # 入场早退轮询间隔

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
        self.register_ultimate(plan)
        self.register_skill(plan)
        if not self.combat_context.has_strict_route() and not self.combat_context.has_active_request():
            plan.add(FieldClaim.strict(reason="start nitsa soul burst rotation"))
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
        team = self._find_nsoul_team()
        if team is None:
            super().perform_entry()
            return
        self.step_qe()
        self._schedule_tail()

    def _schedule_tail(self):
        team = self._find_nsoul_team()
        if team is None:
            return
        nitsa, baicang, mint = team
        self.logger.info("FadiaSoul: scheduling tail ([3]白藏QE -> [4]薄荷QE -> [1]妮夏爆发)")
        handle = self.combat_context.request_route(
            [baicang.step_qe, mint.step_qe_cycle, nitsa.step_burst],
            reason="nitsa soul rotation tail",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_full_loop)

    def _schedule_full_loop(self):
        team = self._find_nsoul_team()
        if team is None:
            return
        nitsa, baicang, mint = team
        self.logger.info("FadiaSoul: scheduling full LOOP ([2]法帝娅QE -> [3]白藏QE -> [4]薄荷QE -> [1]妮夏爆发)")
        handle = self.combat_context.request_route(
            [self.step_qe, baicang.step_qe, mint.step_qe_cycle, nitsa.step_burst],
            reason="nitsa soul rotation loop",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_full_loop)

    def _ensure_min_dwell(self, step_start: float):
        while self.time_elapsed_accounting_for_freeze(step_start) < self.MIN_SWITCH_DWELL:
            self.check_combat()
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)

    def _try_real_q(self) -> bool:
        if not self.task.combat_session.use_ultimate:
            return False
        timer = self.clock.timer(timeout=self.Q_WAIT_TIMEOUT)
        while not timer.expired():
            self.check_combat()
            if self.ultimate_available():
                t0 = self.clock.now()
                if self.click_ultimate():
                    dur = self.clock.now() - t0
                    if dur >= self.REAL_Q_MIN_DURATION:
                        self._last_q_cast = t0
                        self.logger.info(f"FadiaSoul: real Q cast ({dur:.2f}s)")
                        return True
                    self.logger.warning(f"FadiaSoul: Q animation too short ({dur:.2f}s), ignoring")
                    return False
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)
        return False

    def _try_cast_e(self) -> bool:
        timer = self.clock.timer(timeout=self.E_WAIT_TIMEOUT)
        while not timer.expired():
            self.check_combat()
            if self.skill_available():
                cast_start = self.clock.now()
                if self.click_skill(time_out=self.SKILL_TIMEOUT):
                    self._last_e_cast = cast_start
                    self.logger.info(f"FadiaSoul: E cast confirmed in {timer.elapsed():.2f}s")
                    return True
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)
        self.logger.warning(f"FadiaSoul: E unavailable within {self.E_WAIT_TIMEOUT:.1f}s")
        return False

    def step_qe(self) -> bool:
        """[2] 法帝娅 Q -> E 生存铺垫."""
        step_start = self.clock.now()
        self.logger.info(f"FadiaSoul: step_qe [2] (has_intro={self.has_intro})")
        q_ok = self._try_real_q()
        e_ok = self._try_cast_e()
        self._ensure_min_dwell(step_start)
        self.logger.info(f"FadiaSoul: step_qe end (q_ok={q_ok}, e_ok={e_ok})")
        return True

    def reset_state(self):
        super().reset_state()
        self._last_q_cast = None
        self._last_e_cast = None

    def on_combat_end(self, chars):
        super().on_combat_end(chars)
        self._last_q_cast = None
        self._last_e_cast = None
