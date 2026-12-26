"""薄荷残虹带盾轴 (实战均衡3队) - 3号位 早雾 (SakiriShield, 全队总控).

完整闭环 (~17.2s 非冻结单轮, 全队 16s E CD 100% 对齐):
1. 启动: [1]薄荷(灵) 满环合开局直切 [3]早雾(咒) -> 起手触发 灵+咒「覆纹」!
2. [3]早雾 Q -> E(长按0.25s聚怪减防) 上满团队攻击增益
3. [4]阿德勒 Q -> E 套6觉护盾保命
4. [2]残虹 速切副C: Z蓄力 -> 黄E绯影闪 -> 有Q放Q
5. [1]薄荷 站场主C: Q -> E -> 闪避接E(至多5次) -> 5A×3 攒满环合 -> 切回 [3]早雾触发下轮覆纹!
"""

from src.char.Sakiri import Sakiri
from src.combat.planner import FieldClaim, Planner, RoleProfile


class SakiriShield(Sakiri):
    en_name = "SakiriShield"
    cn_name = "早雾"
    _mshield_role = "sakiri"

    # ---- 可微调参数区 ----
    Q_WAIT_TIMEOUT = 1.4          # 等待 Q 亮起上限
    E_WAIT_TIMEOUT = 4.5          # 等待 E 冷却转好上限 (兼容 16s CD)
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
        # 开局 [1] 薄荷满环合直切 [3] 早雾, 触发 灵->咒 覆纹并先手聚怪加攻
        return RoleProfile(
            role=Planner.Role.SUPPORT,
            field_preference=Planner.FieldPreference.SETUP_ONLY,
            max_field_time=0,
            combat_start_priority=100 if self._is_mshield_team_active() else 0,
        )

    def _find_mshield_members(self):
        roles = {}
        for c in self.task.chars:
            if c is None or c.is_dead:
                continue
            r = getattr(c, "_mshield_role", None)
            if r:
                roles[r] = c
        if all(k in roles for k in ("mint", "zankou", "sakiri", "adler")):
            return roles["mint"], roles["zankou"], roles["adler"]
        return None

    def _is_mshield_team_active(self) -> bool:
        return not self.is_dead and self._find_mshield_members() is not None

    def combat_plan(self):
        if not self._is_mshield_team_active():
            return super().combat_plan()
        plan = self.plan()
        self.register_ultimate(plan, add_tags=Planner.ActionTag.TEAM_BUFF)
        self.register_skill(plan, add_tags=Planner.ActionTag.TEAM_BUFF)
        if not self.combat_context.has_strict_route() and not self.combat_context.has_active_request():
            plan.add(FieldClaim.strict(reason="start mint-zankou-sakiri-adler shield rotation"))
        plan.entry = self.perform_mshield_entry
        return plan

    def wait_intro(self, time_out=-1, click=True):
        if not self.has_intro:
            return
        if not self._is_mshield_team_active():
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

    # ---- 总控路由编排 ----

    def perform_mshield_entry(self):
        if self.combat_context.has_active_request():
            return
        if self._find_mshield_members() is None:
            super().perform_entry()
            return
        self.step_buff_qe()
        self._schedule_rest_of_loop()

    def _schedule_rest_of_loop(self):
        team = self._find_mshield_members()
        if team is None:
            return
        mint, zankou, adler = team
        self.logger.info("SakiriShield: scheduling [4]阿德勒QE -> [2]残虹副C -> [1]薄荷主C爆发")
        handle = self.combat_context.request_route(
            [adler.step_shield_qe, zankou.step_sub_burst, mint.step_burst],
            reason="mint-shield core-loop",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_full_loop)

    def _schedule_full_loop(self):
        team = self._find_mshield_members()
        if team is None:
            return
        mint, zankou, adler = team
        self.logger.info("SakiriShield: scheduling FULL loop [3]早雾QE -> [4]阿德勒QE -> [2]残虹副C -> [1]薄荷主C")
        handle = self.combat_context.request_route(
            [self.step_buff_qe, adler.step_shield_qe, zankou.step_sub_burst, mint.step_burst],
            reason="mint-shield full-loop",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_full_loop)

    # ---- 原子动作工具 ----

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
                        self.logger.info(f"SakiriShield: real Q cast ({dur:.2f}s)")
                        return True
                    self.logger.warning(f"SakiriShield: Q too short ({dur:.2f}s), ignoring false Q")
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
                    self.logger.info(f"SakiriShield: E cast confirmed in {timer.elapsed():.2f}s")
                    return True
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)
        self.logger.warning(f"SakiriShield: E unavailable within {self.E_WAIT_TIMEOUT:.1f}s")
        return False

    def step_buff_qe(self) -> bool:
        """[3] 早雾增益聚怪: Q(全队攻击↑) -> E(长按0.25s聚怪减防)."""
        step_start = self.clock.now()
        self.logger.info(f"SakiriShield: step_buff_qe [3] (has_intro={self.has_intro})")
        q_ok = self._try_real_q()
        e_ok = self._try_cast_e()
        self._ensure_min_dwell(step_start)
        self.logger.info(f"SakiriShield: step_buff_qe end (q_ok={q_ok}, e_ok={e_ok})")
        return True

    def reset_state(self):
        super().reset_state()
        self._last_q_cast = None
        self._last_e_cast = None

    def on_combat_end(self, chars):
        super().on_combat_end(chars)
        self._last_q_cast = None
        self._last_e_cast = None
