"""妮夏暗咒核爆轴 (早雾极限变体, 138k DPS) - 2号位 早雾 (SakiriTeamA, 咒系增益辅助).

与 HanielTeamA 共用同一套 `_nteama_role = "buffer"` 接口:
- 在 [1] 妮夏站场爆发前压轴出场: Q 全队攻击↑ -> E 长按聚怪减防 -> 立刻交接给 [1] 妮夏吃满 20s 增益窗!
"""

from src.char.Sakiri import Sakiri
from src.combat.planner import Planner, RoleProfile


class SakiriTeamA(Sakiri):
    en_name = "SakiriTeamA"
    cn_name = "早雾"
    _nteama_role = "buffer"

    # ---- 可微调参数区 ----
    Q_WAIT_TIMEOUT = 1.4          # 等待 Q 亮起上限
    E_WAIT_TIMEOUT = 4.5          # 等待 E 冷却转好上限
    SKILL_DOWN_TIME = 0.25        # 早雾 E 长按聚怪时长
    SKILL_TIMEOUT = 3.0           # E 释放超时
    MIN_SWITCH_DWELL = 1.18       # 单步最短非冻结驻场时间
    REAL_Q_MIN_DURATION = 1.0     # 真大招最短耗时门槛
    ATTACK_INTERVAL = 0.12        # 等待期普攻间隔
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
            combat_start_priority=0,
        )

    def _is_teama_active(self) -> bool:
        roles = {
            getattr(c, "_nteama_role", None)
            for c in self.task.chars
            if c is not None and not c.is_dead
        }
        return {"nitsa", "buffer", "daffodill", "zankou"}.issubset(roles)

    def combat_plan(self):
        if not self._is_teama_active():
            return super().combat_plan()
        plan = self.plan()
        self.register_ultimate(plan, add_tags=Planner.ActionTag.TEAM_BUFF)
        self.register_skill(plan, add_tags=Planner.ActionTag.TEAM_BUFF)
        plan.entry = self.perform_teama_entry
        return plan

    def perform_teama_entry(self):
        if self.combat_context.has_active_request():
            return
        self.step_buff_qe()

    def wait_intro(self, time_out=-1, click=True):
        if not self.has_intro:
            return
        if not self._is_teama_active():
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
                        self.logger.info(f"SakiriTeamA: real Q cast ({dur:.2f}s)")
                        return True
                    self.logger.warning(f"SakiriTeamA: Q too short ({dur:.2f}s), ignoring false Q")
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
                if self.click_skill(down_time=self.SKILL_DOWN_TIME, time_out=self.SKILL_TIMEOUT):
                    self._last_e_cast = cast_start
                    self.logger.info(f"SakiriTeamA: E cast confirmed in {timer.elapsed():.2f}s")
                    return True
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)
        self.logger.warning(f"SakiriTeamA: E unavailable within {self.E_WAIT_TIMEOUT:.1f}s")
        return False

    def step_buff_qe(self) -> bool:
        """[2] 早雾压轴上增益: Q(全队攻击↑) -> E(长按聚怪减防) -> 交接妮夏爆发."""
        step_start = self.clock.now()
        self.logger.info(f"SakiriTeamA: step_buff_qe [2] (has_intro={self.has_intro})")
        q_ok = self._try_real_q()
        e_ok = self._try_cast_e()
        self._ensure_min_dwell(step_start)
        self.logger.info(f"SakiriTeamA: step_buff_qe end (q_ok={q_ok}, e_ok={e_ok})")
        return True

    def reset_state(self):
        super().reset_state()
        self._last_q_cast = None
        self._last_e_cast = None

    def on_combat_end(self, chars):
        super().on_combat_end(chars)
        self._last_q_cast = None
        self._last_e_cast = None
