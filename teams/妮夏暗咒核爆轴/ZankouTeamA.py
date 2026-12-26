"""妮夏暗咒核爆轴 (截图A队) - 4号位 残虹 (ZankouTeamA, 速切副C).

按 ntetools 「残虹-副C-模板」机制执行, 不抢妮夏站场时间:
- 承接 [3]达芙(暗) 切入触发 暗+咒 常驻浊燃 + 暗+魂+咒 三色失谐!
- 动作: 可中断蓄力重击 Z -> 释放 1 次黄E(绯影闪) -> 若紫Q/大招就绪则释放 Q (若Q2瞬亮则顺手补Q2) -> 立刻速切!
- 总驻场控制在 ~3.5~5.0s, 兼顾 18,300+ DPS 副C贡献与妮夏 20s 爆发节奏。
"""

from src.char.Zankou import Zankou
from src.combat.planner import Planner, RoleProfile


class ZankouTeamA(Zankou):
    en_name = "ZankouTeamA"
    cn_name = "残虹"
    _nteama_role = "zankou"

    # ---- 可微调参数区 ----
    SUB_E_TIMEOUT = 5.5          # 速切副C打 1 次黄E(绯影闪) 最长等待上限
    HEAVY_HOLD_MAX = 0.55        # 单次蓄力重击最长按住时长 (亮E/亮紫Q立刻松手)
    HEAVY_POLL_STEP = 0.06       # 蓄力期间轮询间隔
    POST_HEAVY_PAUSE = 0.08      # 松手短停顿
    POST_E_Q_WAIT = 0.6          # 黄E后短检紫Q/大招亮起上限
    SECOND_Q_WAIT = 1.6          # Q1后若Q2就绪则顺手补放Q2上限
    NA_INTERVAL = 0.12           # 冷却等待普攻间隔
    MIN_SWITCH_DWELL = 1.18      # 单步最短非冻结驻场时间
    REAL_Q_MIN_DURATION = 1.0    # 真大招最短耗时门槛
    INTRO_POLL_INTERVAL = 0.06   # 入场早退轮询间隔

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.planner_handles_arc = True
        self._last_q_cast = None

    def describe_role(self):
        return RoleProfile(
            role=Planner.Role.SUB_DPS,
            field_preference=Planner.FieldPreference.SETUP_ONLY,
            max_field_time=0 if self._is_teama_active() else 1.5,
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
        self.register_skill(plan)
        self.register_ultimate(plan)
        plan.entry = self.perform_teama_entry
        return plan

    def perform_teama_entry(self):
        if self.combat_context.has_active_request():
            return
        self.step_sub_burst()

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
            if self.find_zankou_skill() or self.find_ult_purple() or self.ultimate_available():
                break
            if click:
                self.click()
            self.sleep(self.INTRO_POLL_INTERVAL)

    def _ensure_min_dwell(self, step_start: float):
        while self.time_elapsed_accounting_for_freeze(step_start) < self.MIN_SWITCH_DWELL:
            self.check_combat()
            self.normal_attack()
            self.sleep(self.NA_INTERVAL)

    def _interruptible_heavy(self):
        self.check_combat()
        try:
            self.task.mouse_down()
            hold_timer = self.clock.timer(timeout=self.HEAVY_HOLD_MAX)
            while not hold_timer.expired():
                if self.find_zankou_skill() or self.find_ult_purple():
                    break
                self.sleep(self.HEAVY_POLL_STEP)
        finally:
            self.task.mouse_up()
        self.sleep(self.POST_HEAVY_PAUSE)

    def _try_real_q(self, label: str) -> bool:
        if not self.task.combat_session.use_ultimate:
            return False
        t0 = self.clock.now()
        if not self.click_ultimate():
            return False
        dur = self.clock.now() - t0
        if dur < self.REAL_Q_MIN_DURATION:
            self.logger.warning(f"ZankouTeamA: {label} too short ({dur:.2f}s), treating as not cast")
            return False
        self._last_q_cast = t0
        self.logger.info(f"ZankouTeamA: {label} cast ({dur:.2f}s)")
        return True

    def step_sub_burst(self) -> bool:
        """[4] 残虹速切副C: Z蓄力 -> 黄E绯影闪 -> 有紫Q/大招放Q -> 速切."""
        step_start = self.clock.now()
        self.logger.info(f"ZankouTeamA: step_sub_burst [4] start (has_intro={self.has_intro})")

        # 1) 蓄力 Z 打出 1 次黄E (绯影闪) 刷新常驻浊燃
        e_ok = False
        timer = self.clock.timer(timeout=self.SUB_E_TIMEOUT)
        while not timer.expired():
            self.check_combat()
            if self.find_zankou_skill():
                clicked, purple_skill = self.click_zankou_skill()
                if clicked:
                    e_ok = True
                    self.logger.info(
                        f"ZankouTeamA: sub E cast in {timer.elapsed():.2f}s (purple={purple_skill})"
                    )
                    break
            if self.has_cd("skill"):
                self.normal_attack()
                self.sleep(self.NA_INTERVAL)
                continue
            self._interruptible_heavy()

        # 2) 若紫Q/大招就绪, 释放 Q1 (若 Q2 瞬亮顺手补 Q2), 绝不拖沓
        q_casts = 0
        if self.task.combat_session.use_ultimate:
            if not (self.find_ult_purple() or self.ultimate_available()):
                self.task.wait_until(
                    lambda: bool(self.find_ult_purple() or self.ultimate_available()),
                    post_action=self.click_with_interval,
                    time_out=self.POST_E_Q_WAIT,
                )
            if self.find_ult_purple() or self.ultimate_available():
                if self._try_real_q("Q#1"):
                    q_casts += 1
                    self.task.wait_until(
                        self.ultimate_available,
                        post_action=self.click_with_interval,
                        time_out=self.SECOND_Q_WAIT,
                    )
                    self.check_combat()
                    if self.ultimate_available() and self._try_real_q("Q#2"):
                        q_casts += 1

        self._ensure_min_dwell(step_start)
        self.logger.info(f"ZankouTeamA: step_sub_burst end (e_ok={e_ok}, q_casts={q_casts})")
        return True

    def reset_state(self):
        super().reset_state()
        self._last_q_cast = None

    def on_combat_end(self, chars):
        super().on_combat_end(chars)
        self._last_q_cast = None
