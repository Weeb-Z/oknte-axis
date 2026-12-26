"""薄荷残虹带盾轴 (实战均衡3队, 68,779 DPS) - 1号位 薄荷 (MintShield, 灵系6觉主C).

严格按 ntetools 「薄荷-主C-模板」机制执行:
- 完整连段: Q -> E -> 闪避(右键)接E (至多5次, E进入真CD自动早停不空耗体力) -> 5A×3 站场输出并攒满环合
- 环合反应: 薄荷(灵) <-> 早雾/阿德勒/残虹(咒) 持续触发「覆纹 (12s)」!
- 站场非冻结总时长控制在 9.5~12.5s, 保证全队 16s E CD (早雾/阿德勒/薄荷) 零撞CD无缝循环。
"""

from src.char.Mint import Mint
from src.combat.planner import Planner, RoleProfile


class MintShield(Mint):
    en_name = "MintShield"
    cn_name = "薄荷"
    _mshield_role = "mint"

    # ---- 可微调参数区 ----
    Q_WAIT_TIMEOUT = 1.2              # 等待 Q 亮起上限
    E_WAIT_TIMEOUT = 4.5              # 等待首段 E 冷却转好上限
    SKILL_TIMEOUT = 3.0               # 首段 E 释放超时
    DODGE_E_MAX_COUNT = 5             # 闪避接 E 最多连段次数 (对齐 ntetools 约5次)
    PRE_DODGE_PAUSE = 0.22            # 每次 E 后短停顿再右键闪避取消后摇
    POST_DODGE_WAIT = 0.16            # 闪避后等待技能框亮起短停顿
    DODGE_E_PROBE_TIMEOUT = 0.45      # 闪避后探测 E 可用上限 (超时即确认进入真CD, 立刻停止闪避)
    MINT_FIELD_MIN_SECONDS = 9.5      # 薄荷站场最短非冻结秒数 (配合队友~6.7s -> >=16.2s 完美对齐16s CD)
    MINT_FIELD_MAX_SECONDS = 12.5     # 薄荷站场最长非冻结秒数上限 (覆盖 5A×3 且不拖沓)
    NA_INTERVAL = 0.12                # 普攻点击间隔
    FAST_SOUND_CHECK_INTERVAL = 0.025 # 25ms 轮询声音闪避标志 (不改阈值, 零假闪)
    MIN_SWITCH_DWELL = 1.18           # 单步最短非冻结驻场时间
    REAL_Q_MIN_DURATION = 1.0         # 真大招最短耗时门槛
    INTRO_POLL_INTERVAL = 0.06        # 入场早退轮询间隔

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.planner_handles_arc = True
        self._last_q_cast = None
        self._last_e_cast = None

    def describe_role(self):
        return RoleProfile(
            role=Planner.Role.MAIN_DPS,
            max_field_time=0 if self._is_mshield_team_active() else 1.5,
            combat_start_priority=0,
        )

    def _is_mshield_team_active(self) -> bool:
        roles = {
            getattr(c, "_mshield_role", None)
            for c in self.task.chars
            if c is not None and not c.is_dead
        }
        return {"mint", "zankou", "sakiri", "adler"}.issubset(roles)

    def combat_plan(self):
        if not self._is_mshield_team_active():
            return super().combat_plan()
        plan = self.plan()
        self.register_ultimate(plan)
        self.register_skill(plan)
        plan.entry = self.perform_mshield_entry
        return plan

    def perform_mshield_entry(self):
        if self.combat_context.has_active_request():
            return
        self.step_burst()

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

    def _is_cycle_full_stable(self) -> bool:
        if not self.is_cycle_full():
            return False
        self.sleep(0.05)
        return bool(self.is_cycle_full())

    def _ensure_min_dwell(self, step_start: float):
        while self.time_elapsed_accounting_for_freeze(step_start) < self.MIN_SWITCH_DWELL:
            self.check_combat()
            self.normal_attack()
            self.sleep(self.NA_INTERVAL)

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
                        self.logger.info(f"MintShield: real Q cast ({dur:.2f}s)")
                        return True
                    self.logger.warning(f"MintShield: Q too short ({dur:.2f}s), ignoring false Q")
                    return False
            self.normal_attack()
            self.sleep(self.NA_INTERVAL)
        return False

    def _try_first_e(self) -> bool:
        timer = self.clock.timer(timeout=self.E_WAIT_TIMEOUT)
        while not timer.expired():
            self.check_combat()
            if self.skill_available():
                cast_start = self.clock.now()
                if self.click_skill(time_out=self.SKILL_TIMEOUT):
                    self._last_e_cast = cast_start
                    self.logger.info(f"MintShield: initial E cast in {timer.elapsed():.2f}s")
                    return True
            self.normal_attack()
            self.sleep(self.NA_INTERVAL)
        self.logger.warning(f"MintShield: E unavailable within {self.E_WAIT_TIMEOUT:.1f}s")
        return False

    def _dodge_e_chain(self) -> int:
        """核心机制: 闪避(右键)接 E (至多5次), 若 E 已彻底进CD则立即停止防空耗体力."""
        extra_casts = 0
        for idx in range(1, self.DODGE_E_MAX_COUNT + 1):
            self.check_combat()
            if self.PRE_DODGE_PAUSE > 0:
                self.sleep(self.PRE_DODGE_PAUSE)
            # 右键闪避取消后摇并刷新连风爪衔接
            self.click(key="right")
            if self.POST_DODGE_WAIT > 0:
                self.sleep(self.POST_DODGE_WAIT)
            probe = self.clock.timer(timeout=self.DODGE_E_PROBE_TIMEOUT)
            casted = False
            while not probe.expired():
                self.check_combat()
                if self.skill_available():
                    if self.click_skill(time_out=1.5):
                        extra_casts += 1
                        casted = True
                        self.logger.info(f"MintShield: dodge-E #{idx} cast")
                    break
                self.sleep(0.06)
            if not casted:
                break
        return extra_casts

    def step_burst(self) -> bool:
        """[1] 薄荷主C站场爆发: Q -> E -> 闪避接E(最多5次) -> 5A×3 攒满环合交接早雾."""
        step_start = self.clock.now()
        self.logger.info(f"MintShield: step_burst [1] start (has_intro={self.has_intro})")
        prev_interval = getattr(self.task, "sleep_check_interval", 0.1)
        self.task.sleep_check_interval = min(prev_interval, self.FAST_SOUND_CHECK_INTERVAL)
        q_ok = False
        e_ok = False
        dodge_e_cnt = 0
        try:
            # 1) Q 爆发开场
            q_ok = self._try_real_q()
            # 2) 首段 E + 闪避接 E 连段
            e_ok = self._try_first_e()
            if e_ok:
                dodge_e_cnt = self._dodge_e_chain()

            # 3) 5A×3 普攻站场收尾, 满环合且达到最短站场同步线后切回早雾触发覆纹
            while self.time_elapsed_accounting_for_freeze(step_start) < self.MINT_FIELD_MAX_SECONDS:
                self.check_combat()
                elapsed_nf = self.time_elapsed_accounting_for_freeze(step_start)
                if elapsed_nf >= self.MINT_FIELD_MIN_SECONDS and self._is_cycle_full_stable():
                    break
                self.normal_attack()
                self.sleep(self.NA_INTERVAL)

            self._ensure_min_dwell(step_start)
        finally:
            self.task.sleep_check_interval = prev_interval

        self.logger.info(
            f"MintShield: step_burst end (q_ok={q_ok}, e_ok={e_ok}, dodge_e={dodge_e_cnt}, "
            f"nf={self.time_elapsed_accounting_for_freeze(step_start):.2f}s, cycle_full={bool(self.is_cycle_full())})"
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
