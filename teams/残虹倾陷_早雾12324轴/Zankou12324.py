"""残虹倾陷·早雾12324轴 - 1号位 残虹 (Zankou12324).

严格按新版双阶段循环轴执行主 C 爆发与充能:
- 启动流程: 开局满环合空过 (由达芙蒂尔抢占 combat_start_priority=100, 直接从残虹满环合切入达芙 Q->E)
- 爆发阶段 step_burst_eeqqee:
  1. 前段双E: 可中断长A出黄E -> 长A出紫E
  2. 中段双Q: 紫Q窗口连放 Q#1 -> Q#2
  3. 后段双E: 双Q后持续平A等技能冷却, 冷却转好后再打出黄E -> 紫E (放宽超时至 14.5s 避免截断紫E)
- 过渡/充能阶段:
  1. step_charge_gold_e: [2][3][4] 轮流放E后切回 [1], 长A释放1次黄E即切 [2] 平A3次
  2. step_charge_na_sync: [2] 平A3次后切回 [1] 持续平A为 [1]Q 充能, 同时动态对齐 [3]早雾Q 与 [4]阿德勒E 冷却窗口
"""

from src.char.Zankou import Zankou
from src.combat.planner import Planner, RoleProfile


class Zankou12324(Zankou):
    en_name = "Zankou12324"
    cn_name = "残虹"
    _zk12324_role = "zankou"

    # ---- 可微调参数区 ----
    PRE_QQ_EE_TIMEOUT = 12.5      # 爆发前段 ee (黄E+紫E) 最长耗时上限
    PURPLE_ULT_WAIT = 2.0         # 前段 ee 后等待紫 Q 亮起上限
    SECOND_Q_WAIT = 3.2           # 第一段 Q 后等待第二段 Q 亮起上限
    POST_QQ_EE_TIMEOUT = 14.5     # 双 Q 后"持续平A等CD -> 再双E"最长耗时上限 (实测需 10~12.5s)
    GOLD_E_CHARGE_TIMEOUT = 6.5   # 过渡充能段单次黄E最长耗时上限
    CHARGE_NA_MIN_SECONDS = 2.5   # 过渡段 [1] 持续平A充能最短时长 (压缩循环周期至 ~50s, 兼顾残虹 Q 能量)
    CHARGE_NA_READY_MIN = 2.0     # 若残虹紫Q/大招已亮, 最短停留 2.0s 且全队CD对齐即可提早切入爆发
    CHARGE_NA_MAX_SECONDS = 6.8   # 过渡段 [1] 持续平A充能最长时长 (防拖沓兜底)
    ADLER_E_SYNC_TARGET = 10.2    # 切入爆发前戏前, 距上次阿德勒E至少已过非冻结秒数 (10.2 + 前戏~5.0s + 4.5s容错 精准踩16s CD)
    SAKIRI_Q_SYNC_TARGET = 23.0   # 切入爆发前戏前, 距上次早雾真Q至少已过非冻结秒数 (紧贴早雾约22~24s实战周期)
    HEAVY_HOLD_MAX = 0.55         # 单次蓄力重击最长按住时长 (亮E/亮紫Q立刻松手中断)
    HEAVY_POLL_STEP = 0.06        # 蓄力期间轮询间隔
    POST_HEAVY_PAUSE = 0.08       # 松手后短暂间隔防连按吞输入
    NA_INTERVAL = 0.12            # 冷却等待/充能普攻间隔
    FAST_SOUND_CHECK_INTERVAL = 0.025  # 长站场普攻期 25ms 轮询声音闪避标志 (不改阈值, 零假闪副作用)
    MIN_SWITCH_DWELL = 1.15       # 单步最短驻场非冻结秒数 (规避 1.0s 切人 CD 卡死)
    REAL_Q_MIN_DURATION = 1.0     # 真大招动画最短耗时门槛 (过滤 0.08s 假 Q 误判)
    INTRO_POLL_INTERVAL = 0.06    # 入场早退轮询间隔

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.planner_handles_arc = True
        self._last_q_cast = None

    def describe_role(self):
        return RoleProfile(
            role=Planner.Role.MAIN_DPS,
            max_field_time=0 if self._is_12324_team_active() else 1.5,
            combat_start_priority=0,
        )

    def _find_12324_teammates(self):
        roles = {}
        for c in self.task.chars:
            if c is None or c.is_dead:
                continue
            r = getattr(c, "_zk12324_role", None)
            if r:
                roles[r] = c
        return roles

    def _is_12324_team_active(self) -> bool:
        roles = self._find_12324_teammates()
        return {"zankou", "daffodill", "sakiri", "adler"}.issubset(roles.keys())

    def combat_plan(self):
        if not self._is_12324_team_active():
            return super().combat_plan()
        plan = self.plan()
        self.register_skill(plan)
        self.register_ultimate(plan)
        plan.entry = self.perform_12324_entry
        return plan

    def perform_12324_entry(self):
        if self.combat_context.has_active_request():
            return
        self.step_burst_eeqqee()

    def wait_intro(self, time_out=-1, click=True):
        if not self.has_intro:
            return
        if not self._is_12324_team_active():
            super().wait_intro(time_out=time_out, click=click)
            return
        duration = min(
            self.INTRO_MOTION_FREEZE_DURATION if time_out < 0 else time_out,
            0.70,
        )
        timer = self.clock.timer(timeout=duration)
        while not timer.expired():
            if self.find_zankou_skill() or self.find_ult_purple() or self.ultimate_available():
                break
            if click:
                self.click()
            self.sleep(self.INTRO_POLL_INTERVAL)

    def _ensure_min_dwell(self, step_start: float):
        """确保单步驻场非冻结时间 >= 1.15s, 彻底避免切人 CD 被游戏吞键."""
        while self.time_elapsed_accounting_for_freeze(step_start) < self.MIN_SWITCH_DWELL:
            self.check_combat()
            self.normal_attack()
            self.sleep(self.NA_INTERVAL)

    def _interruptible_heavy(self, stop_on_ult_purple: bool):
        """单次可中断蓄力重击: 检测到黄E/紫E(或紫Q)立刻松手."""
        self.check_combat()
        try:
            self.task.mouse_down()
            hold_timer = self.clock.timer(timeout=self.HEAVY_HOLD_MAX)
            while not hold_timer.expired():
                if self.find_zankou_skill():
                    break
                if stop_on_ult_purple and self.find_ult_purple():
                    break
                self.sleep(self.HEAVY_POLL_STEP)
        finally:
            self.task.mouse_up()
        self.sleep(self.POST_HEAVY_PAUSE)

    def _cast_ee_pair(
        self,
        timeout: float,
        stop_on_ult_purple: bool,
        wait_cd_with_na: bool,
        label: str,
    ) -> int:
        """执行一组 ee (黄E -> 紫E).

        wait_cd_with_na=True 时 (双Q后阶段): 若技能尚在冷却中则持续平A等CD,
        CD转好后再长A点亮黄E -> 紫E.
        """
        timer = self.clock.timer(timeout=timeout)
        e_casts = 0
        while not timer.expired() and e_casts < 2:
            self.check_combat()
            if stop_on_ult_purple and self.find_ult_purple():
                break
            if self.find_zankou_skill():
                clicked, purple_skill = self.click_zankou_skill()
                if clicked:
                    e_casts += 1
                    self.logger.info(f"Zankou12324: {label} E#{e_casts} cast (purple={purple_skill})")
                    if purple_skill:
                        break
                    if stop_on_ult_purple and self.find_ult_purple():
                        break
                    continue
            if wait_cd_with_na and self.has_cd("skill"):
                self.normal_attack()
                self.sleep(self.NA_INTERVAL)
                continue
            self._interruptible_heavy(stop_on_ult_purple=stop_on_ult_purple)
        return e_casts

    def _try_real_ultimate(self, label: str) -> bool:
        t0 = self.clock.now()
        if not self.click_ultimate():
            return False
        dur = self.clock.now() - t0
        if dur < self.REAL_Q_MIN_DURATION:
            self.logger.warning(
                f"Zankou12324: {label} animation too short ({dur:.2f}s), treating as not cast"
            )
            return False
        self._last_q_cast = t0
        self.logger.info(f"Zankou12324: {label} cast ({dur:.2f}s)")
        return True

    def step_burst_eeqqee(self) -> bool:
        """爆发阶段 [1]: 长A黄E -> 长A紫E -> 双Q -> 持续平A等CD -> 再次双E."""
        step_start = self.clock.now()
        self.logger.info("Zankou12324: step_burst_eeqqee [1] start")
        prev_interval = getattr(self.task, "sleep_check_interval", 0.1)
        self.task.sleep_check_interval = min(prev_interval, self.FAST_SOUND_CHECK_INTERVAL)
        pre_e = 0
        q_casts = 0
        post_e = 0
        try:
            # 1) 前段双E (若进场紫Q已亮则直接双Q, 吃满早雾20s增益窗)
            if not self.find_ult_purple():
                pre_e = self._cast_ee_pair(
                    timeout=self.PRE_QQ_EE_TIMEOUT,
                    stop_on_ult_purple=True,
                    wait_cd_with_na=False,
                    label="pre-qq",
                )
                if not self.find_ult_purple():
                    self.task.wait_until(
                        self.find_ult_purple,
                        post_action=self.click_with_interval,
                        time_out=self.PURPLE_ULT_WAIT,
                    )

            # 2) 中段双Q
            if self.task.combat_session.use_ultimate and (self.find_ult_purple() or self.ultimate_available()):
                if self._try_real_ultimate("Q#1"):
                    q_casts += 1
                    self.task.wait_until(
                        self.ultimate_available,
                        post_action=self.click_with_interval,
                        time_out=self.SECOND_Q_WAIT,
                    )
                    self.check_combat()
                    if self.ultimate_available() and self._try_real_ultimate("Q#2"):
                        q_casts += 1

            # 3) 后段双E: 双Q后持续平A, 待技能冷却后再打出黄E -> 紫E
            post_e = self._cast_ee_pair(
                timeout=self.POST_QQ_EE_TIMEOUT,
                stop_on_ult_purple=False,
                wait_cd_with_na=True,
                label="post-qq",
            )

            self._ensure_min_dwell(step_start)
        finally:
            self.task.sleep_check_interval = prev_interval
        self.logger.info(
            f"Zankou12324: step_burst_eeqqee end "
            f"(pre_e={pre_e}, qq={q_casts}, post_e={post_e}, cycle_full={bool(self.is_cycle_full())})"
        )
        return True

    def step_charge_gold_e(self) -> bool:
        """过渡充能 [1]-A: 长A释放1次黄E, 立刻交接 [2]达芙平A3次."""
        step_start = self.clock.now()
        self.logger.info("Zankou12324: step_charge_gold_e [1] (过渡长A释放黄E)")
        timer = self.clock.timer(timeout=self.GOLD_E_CHARGE_TIMEOUT)
        cast_ok = False
        while not timer.expired():
            self.check_combat()
            if self.find_zankou_skill():
                clicked, purple_skill = self.click_zankou_skill()
                if clicked:
                    cast_ok = True
                    self.logger.info(
                        f"Zankou12324: charge gold E cast in {timer.elapsed():.2f}s (purple={purple_skill})"
                    )
                    break
            if self.has_cd("skill"):
                self.normal_attack()
                self.sleep(self.NA_INTERVAL)
                continue
            self._interruptible_heavy(stop_on_ult_purple=False)
        self._ensure_min_dwell(step_start)
        self.logger.info(f"Zankou12324: step_charge_gold_e end (cast_ok={cast_ok})")
        return True

    def _team_burst_window_ready(self) -> tuple[bool, str]:
        """检查 [3]早雾Q 与 [4]阿德勒E 是否已对齐到爆发前戏的冷却窗口."""
        roles = self._find_12324_teammates()
        sakiri = roles.get("sakiri")
        adler = roles.get("adler")

        # 1) 检查 [4]阿德勒E 冷却对齐 (切到爆发前戏 [2]QE->[3]QE->[2]A 还会消耗约4.1s非冻结时间)
        adler_ready = True
        if adler is not None:
            last_ae = getattr(adler, "_last_e_cast", None)
            if last_ae is not None:
                ae_elapsed = adler.time_elapsed_accounting_for_freeze(last_ae)
                adler_ready = (ae_elapsed >= self.ADLER_E_SYNC_TARGET) or bool(adler.skill_available())

        # 2) 检查 [3]早雾Q 是否就绪 (后台大招亮起 OR 距上次真Q非冻结时间已够周期)
        sakiri_q_ready = True
        if sakiri is not None and self.task.combat_session.use_ultimate:
            bg_q_ready = bool(sakiri.ultimate_available())
            last_sq = getattr(sakiri, "_last_q_cast", None)
            sq_elapsed = (
                sakiri.time_elapsed_accounting_for_freeze(last_sq)
                if last_sq is not None
                else 999.0
            )
            sakiri_q_ready = bg_q_ready or (sq_elapsed >= self.SAKIRI_Q_SYNC_TARGET)

        if adler_ready and sakiri_q_ready:
            return True, f"adler_ready={adler_ready}, sakiri_q_ready={sakiri_q_ready}"
        return False, f"adler_ready={adler_ready}, sakiri_q_ready={sakiri_q_ready}"

    def step_charge_na_sync(self) -> bool:
        """过渡充能 [1]-B: 持续平A为残虹Q充能, 并在早雾Q与阿德勒E冷却对齐后切入爆发前戏."""
        step_start = self.clock.now()
        self.logger.info("Zankou12324: step_charge_na_sync [1] (过渡平A充能+对齐早雾Q/阿德勒E冷却)")
        timer = self.clock.timer(timeout=self.CHARGE_NA_MAX_SECONDS)
        exit_reason = "max_timeout"
        prev_interval = getattr(self.task, "sleep_check_interval", 0.1)
        self.task.sleep_check_interval = min(prev_interval, self.FAST_SOUND_CHECK_INTERVAL)
        try:
            while not timer.expired():
                self.check_combat()
                self.normal_attack()
                self.sleep(self.NA_INTERVAL)

                elapsed_nf = self.time_elapsed_accounting_for_freeze(step_start)
                q_ready_self = bool(self.find_ult_purple() or self.ultimate_available())
                min_needed = self.CHARGE_NA_READY_MIN if q_ready_self else self.CHARGE_NA_MIN_SECONDS
                if elapsed_nf >= min_needed:
                    ready, detail = self._team_burst_window_ready()
                    if ready:
                        exit_reason = f"synced({detail}, nf={elapsed_nf:.2f}s, self_q={q_ready_self})"
                        break

            self._ensure_min_dwell(step_start)
        finally:
            self.task.sleep_check_interval = prev_interval
        self.logger.info(
            f"Zankou12324: step_charge_na_sync end (reason={exit_reason}, "
            f"ult_purple={bool(self.find_ult_purple())}, ult_avail={bool(self.ultimate_available())})"
        )
        return True

    def reset_state(self):
        super().reset_state()
        self._last_q_cast = None

    def on_combat_end(self, chars):
        super().on_combat_end(chars)
        self._last_q_cast = None
