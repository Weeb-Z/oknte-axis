"""妮夏暗咒核爆轴 (截图A队) - 1号位 妮夏 (NitsaTeamA, 魂系主C站场爆发).

配队 (对齐截图A队, 同时吃满 魂+暗 黯星×2 / 暗+咒 常驻浊燃 / 暗+魂+咒 失谐):
- [1] 妮夏 (0觉 · 魂 · 主C): 轻A铺垫 -> E连放(至真CD) -> 长按Z(3.4s) -> Q终结 -> 补A攒环合交接达芙触发黯星
- [2] 哈尼娅 (6觉 · 魂 · 增益) 或 早雾 (1觉 · 咒 · 增益, 138k极限变体)
- [3] 达芙蒂尔 (2觉 · 暗 · 副C总控): Q->E 挂45s洞察 + 切回触发2次特殊平A
- [4] 残虹 (0觉 · 咒 · 速切副C): Z蓄力 -> 黄E绯影闪 -> 有Q放Q 挂常驻浊燃速切
"""

from src.char.Nitsa import Nitsa
from src.combat.planner import Planner, RoleProfile


class NitsaTeamA(Nitsa):
    en_name = "NitsaTeamA"
    cn_name = "妮夏"
    _nteama_role = "nitsa"

    # ---- 可微调参数区 ----
    PRE_SKILL_NA_DURATION = 0.20      # 入场轻普攻铺垫
    SKILL_CD_WAIT = 5.0               # 若进场 E 尚在冷却则边平A边等转好上限
    SKILL_CHAIN_TIMEOUT = 14.0        # E 连放总上限 (覆盖 E -> 5A -> 强化E连放至真CD)
    SKILL_TAP_PAUSE = 0.16            # 每次连放 E 间隔
    SKILL_NO_READY_BREAK = 0.45       # 连续检测技能不可用达到此时长即确认 E 连放结束
    BURST_MIN_ELAPSED = 1.5           # 判定成功打出多段 E 爆发的最短耗时 (触发后续 Z + Q)
    HEAVY_Z_DURATION = 3.4            # 爆发后长按重击 Z 时长 (沿用官方 Nitsa 实机参数)
    POST_Q_NA_MAX = 2.6               # Q 后普攻攒环合最长时长 (满环合提前交接达芙触发黯星)
    POST_Q_NA_MIN = 0.7               # Q 后最短补A时长再检满环合
    NA_INTERVAL = 0.12                # 普攻轮询间隔
    FAST_SOUND_CHECK_INTERVAL = 0.025 # 25ms 轮询声音闪避标志 (不改阈值, 零假闪提升无奶队生存)
    MIN_SWITCH_DWELL = 1.18           # 单步最短非冻结驻场时间 (防 1.0s 换人 CD 假切人)
    REAL_Q_MIN_DURATION = 1.0         # 真大招最短耗时门槛 (过滤 UI 闪烁假 Q)
    INTRO_POLL_INTERVAL = 0.06        # 入场早退轮询间隔

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.planner_handles_arc = True
        self._last_q_cast = None

    def describe_role(self):
        return RoleProfile(
            role=Planner.Role.MAIN_DPS,
            max_field_time=0 if self._is_teama_active() else 2.0,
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
        self.register_ultimate(plan)
        self.register_skill(plan)
        plan.entry = self.perform_teama_entry
        return plan

    def perform_teama_entry(self):
        if self.combat_context.has_active_request():
            return
        self.step_burst()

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
            if self.skill_available() or self.ultimate_available():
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
        if not self.task.combat_session.use_ultimate or not self.ultimate_available():
            return False
        t0 = self.clock.now()
        if not self.click_ultimate():
            return False
        dur = self.clock.now() - t0
        if dur < self.REAL_Q_MIN_DURATION:
            self.logger.warning(f"NitsaTeamA: Q animation too short ({dur:.2f}s), treating as not cast")
            return False
        self._last_q_cast = t0
        self.logger.info(f"NitsaTeamA: real Q cast ({dur:.2f}s)")
        return True

    def step_burst(self) -> bool:
        """[1] 妮夏站场爆发: 轻A -> E连放(至进CD) -> 长按Z(3.4s) -> Q终结 -> 补A攒环合交接达芙."""
        step_start = self.clock.now()
        self.logger.info(f"NitsaTeamA: step_burst [1] start (has_intro={self.has_intro})")
        prev_interval = getattr(self.task, "sleep_check_interval", 0.1)
        self.task.sleep_check_interval = min(prev_interval, self.FAST_SOUND_CHECK_INTERVAL)
        e_casts = 0
        bursted = False
        q_ok = False
        try:
            # 1) 轻普攻铺垫
            if self.PRE_SKILL_NA_DURATION > 0:
                self.continues_normal_attack(self.PRE_SKILL_NA_DURATION)

            # 2) E 连放阶段 (若进场 E 尚在冷却则边平A边等转好)
            if not self.skill_available():
                wait_t = self.clock.timer(timeout=self.SKILL_CD_WAIT)
                while not wait_t.expired() and not self.skill_available():
                    self.check_combat()
                    self.normal_attack()
                    self.sleep(self.NA_INTERVAL)

            chain_elapsed = 0.0
            if self.skill_available():
                chain_timer = self.clock.timer(timeout=self.SKILL_CHAIN_TIMEOUT)
                unavail_since = None
                while not chain_timer.expired():
                    self.check_combat()
                    if self.skill_available():
                        unavail_since = None
                        if self.click_skill():
                            e_casts += 1
                        self.sleep(self.SKILL_TAP_PAUSE)
                    else:
                        if unavail_since is None:
                            unavail_since = self.clock.now()
                        elif self.time_elapsed_accounting_for_freeze(unavail_since) >= self.SKILL_NO_READY_BREAK:
                            break
                        self.normal_attack()
                        self.sleep(self.NA_INTERVAL)
                chain_elapsed = chain_timer.elapsed()

            # 3) 爆发收尾: 长按重击 Z (3.4s) + Q 终结技
            bursted = e_casts >= 1 and (chain_elapsed >= self.BURST_MIN_ELAPSED or e_casts >= 2)
            if bursted:
                self.logger.info(
                    f"NitsaTeamA: E chain done (casts={e_casts}, {chain_elapsed:.2f}s) -> heavy Z ({self.HEAVY_Z_DURATION}s)"
                )
                self.heavy_attack(duration=self.HEAVY_Z_DURATION)

            q_ok = self._try_real_q()

            # 4) 补普攻攒环合 (满环合提前交接 [3] 达芙蒂尔触发 魂->暗 黯星×2)
            na_timer = self.clock.timer(timeout=self.POST_Q_NA_MAX)
            while not na_timer.expired():
                self.check_combat()
                if na_timer.elapsed() >= self.POST_Q_NA_MIN and self._is_cycle_full_stable():
                    break
                self.normal_attack()
                self.sleep(self.NA_INTERVAL)

            self._ensure_min_dwell(step_start)
        finally:
            self.task.sleep_check_interval = prev_interval

        self.logger.info(
            f"NitsaTeamA: step_burst end (e_casts={e_casts}, bursted={bursted}, q_ok={q_ok}, "
            f"cycle_full={bool(self.is_cycle_full())})"
        )
        return True

    def reset_state(self):
        super().reset_state()
        self._last_q_cast = None

    def on_combat_end(self, chars):
        super().on_combat_end(chars)
        self._last_q_cast = None
