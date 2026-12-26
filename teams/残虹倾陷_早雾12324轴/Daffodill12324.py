"""残虹倾陷·早雾12324轴 - 2号位 达芙蒂尔 (Daffodill12324, 全队双阶段总控).

严格按新版双阶段 12324 流程执行:
1. 启动流程 (开局满环合):
   [1]残虹(满环合空过直切[2]) -> [2]达芙 Q->E -> [3]早雾 Q->E -> [2]切回达芙平A(触发2次特殊平A) -> [4]阿德勒 Q->E -> 进入[1]爆发
2. 爆发阶段:
   [1]残虹站场: 长A黄E -> 长A紫E -> 双Q -> 持续平A等CD -> 再次双E
3. 过渡/充能阶段 (等待早雾Q与全队CD, 为残虹充能):
   [2]放E(若有Q则Q->E) -> [3]放E -> (若达芙放了Q则切回[2]平A触发特殊平A) -> [4]放E
   -> [1]长A释放黄E -> [2]平A 3次 -> [1]持续平A充能并对齐 [3]早雾Q & [4]阿德勒E 冷却
4. 循环爆发前戏 (早雾Q充满、全队CD对齐):
   [2]Q->E -> [3]Q->E -> [2]切回达芙特殊平A -> [4]Q->E -> 回到[1]爆发阶段无限循环
"""

from src.char.BaseChar import BaseChar
from src.char.Daffodill import Daffodill
from src.combat.planner import FieldClaim, Planner, RoleProfile


class Daffodill12324(Daffodill):
    en_name = "Daffodill12324"
    cn_name = "达芙蒂尔"
    element = BaseChar.ElementType.PURPLE
    _zk12324_role = "daffodill"

    # ---- 可微调参数区 ----
    FIRST_Q_CHARGE_SECONDS = 5.5   # 开场首 Q 未亮时最多重击充能秒数
    BURST_Q_WAIT_TIMEOUT = 2.0     # 循环爆发前戏等待 Q 亮起上限
    BURST_Q_RECENT_SKIP_GAP = 14.0 # 若过渡段刚放过真Q (<14s, 洞察45s/幻影移行30s仍在效), 不空等2s直接速检放E
    BURST_Q_QUICK_CHECK = 0.25     # 过渡段刚放过Q时的快速Q检测上限
    HEAVY_ATTACK_TIME = 0.45       # 开场重击充能长按时长
    E_WAIT_TIMEOUT = 4.5           # 等待并释放 E 上限 (兼容 16s CD)
    SKILL_TIMEOUT = 3.0            # E 释放超时
    SPECIAL_NA_DURATION = 1.40     # Q 后切回达芙平A时长 (稳定打出2次特殊平A, 且 >1.1s 防切阿德勒卡CD)
    CHARGE_NA3_HITS = 3            # 过渡段 [1]黄E -> [2]平A 3 次
    CHARGE_NA3_INTERVAL = 0.34     # 3次普攻间隔 (3*0.34=1.02s, 再由 MIN_SWITCH_DWELL 补足到 >=1.20s)
    MIN_SWITCH_DWELL = 1.18        # 单步最短非冻结驻场时间 (彻底规避 1.0s 换人 CD 假切人)
    REAL_Q_MIN_DURATION = 1.0      # 真大招最短耗时门槛 (过滤 0.09s 假 Q 误判)
    FILL_Q_MIN_INTERVAL = 12.0     # 过渡段允许达芙放Q的最小间隔 (防刚放完Q误识别)
    ATTACK_INTERVAL = 0.14         # 常规普攻间隔
    INTRO_POLL_INTERVAL = 0.06     # 入场早退轮询间隔
    LOOP_TICK = 0.05               # 通用轮询间隔

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.planner_handles_arc = True
        self._charge_session = None
        self._pending_special_na = False
        self._last_q_cast = None
        self._last_e_cast = None

    def describe_role(self):
        # 开局时残虹满环合空过, 由达芙担任 combat_start_priority=100 首切触发 [1]->[2]
        return RoleProfile(
            role=Planner.Role.SUPPORT,
            field_preference=Planner.FieldPreference.SETUP_ONLY,
            max_field_time=0,
            combat_start_priority=100 if self._is_12324_team_active() else 0,
        )

    def _find_12324_team(self):
        roles = {}
        for char in self.task.chars:
            if char is None or char.is_dead:
                continue
            role = getattr(char, "_zk12324_role", None)
            if role:
                roles[role] = char
        if all(r in roles for r in ("zankou", "daffodill", "sakiri", "adler")):
            return roles["zankou"], roles["sakiri"], roles["adler"]
        return None

    def _is_12324_team_active(self) -> bool:
        return not self.is_dead and self._find_12324_team() is not None

    def combat_plan(self):
        if not self._is_12324_team_active():
            return super().combat_plan()
        plan = self.plan()
        self.register_ultimate(plan)
        self.register_skill(plan)
        if not self.combat_context.has_strict_route() and not self.combat_context.has_active_request():
            plan.add(FieldClaim.strict(reason="start zankou-sakiri 12324 rotation"))
        plan.entry = self.perform_12324_entry
        return plan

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
            if self.ultimate_available() or self.skill_available():
                break
            if click:
                self.click()
            self.sleep(self.INTRO_POLL_INTERVAL)

    # ---- 总控状态机编排 ----

    def perform_12324_entry(self):
        if self.combat_context.has_active_request():
            return
        team = self._find_12324_team()
        if team is None:
            super().perform_entry()
            return
        zankou, sakiri, adler = team
        # 启动: [1]残虹满环合空过直切[2] -> [2]达芙 Q->E
        self.step_startup_qe()
        self._schedule_after_burst_daff()

    def _schedule_after_burst_daff(self):
        team = self._find_12324_team()
        if team is None:
            return
        _, sakiri, _ = team
        self.logger.info("Daffodill12324: scheduling BURST mid -> [3]早雾QE")
        handle = self.combat_context.request_route(
            [sakiri.step_burst_qe],
            reason="zankou-sakiri 12324 burst-sakiri",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_after_burst_sakiri)

    def _schedule_after_burst_sakiri(self):
        team = self._find_12324_team()
        if team is None:
            return
        zankou, _, adler = team
        steps = []
        if self._pending_special_na:
            steps.append(self.step_special_na)
        steps.extend([adler.step_burst_qe, zankou.step_burst_eeqqee])
        desc = "切回达芙特殊平A -> " if self._pending_special_na else ""
        self.logger.info(
            f"Daffodill12324: scheduling BURST tail -> {desc}[4]阿德勒QE -> [1]残虹爆发eeqqee"
        )
        handle = self.combat_context.request_route(
            steps,
            reason="zankou-sakiri 12324 burst-tail",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_post_burst_cycle)

    def _schedule_post_burst_cycle(self):
        team = self._find_12324_team()
        if team is None:
            return
        _, sakiri, _ = team
        self.logger.info("Daffodill12324: scheduling FILL head -> [2]达芙E(有Q则QE) -> [3]早雾E")
        handle = self.combat_context.request_route(
            [self.step_fill_e_or_qe, sakiri.step_fill_e],
            reason="zankou-sakiri 12324 fill-head",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_after_fill_sakiri)

    def _schedule_after_fill_sakiri(self):
        team = self._find_12324_team()
        if team is None:
            return
        zankou, sakiri, adler = team

        # 若早雾在过渡段提前满足爆发条件并已放出早雾Q+E, 直接接爆发收尾
        if getattr(sakiri, "_early_burst_triggered", False):
            sakiri._early_burst_triggered = False
            self._schedule_after_burst_sakiri()
            return

        steps = []
        if self._pending_special_na:
            steps.append(self.step_special_na)
        steps.extend(
            [
                adler.step_fill_e,
                zankou.step_charge_gold_e,
                self.step_charge_na3,
                zankou.step_charge_na_sync,
            ]
        )
        desc = "[2]特殊平A -> " if self._pending_special_na else ""
        self.logger.info(
            f"Daffodill12324: scheduling FILL tail -> {desc}[4]阿德勒E -> [1]黄E -> [2]平A3次 -> [1]平A充能同步"
        )
        handle = self.combat_context.request_route(
            steps,
            reason="zankou-sakiri 12324 fill-tail",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_burst_setup)

    def _schedule_burst_setup(self):
        team = self._find_12324_team()
        if team is None:
            return
        _, sakiri, _ = team
        self.logger.info(
            "Daffodill12324: scheduling BURST setup -> [2]达芙QE -> [3]早雾QE -> [2]特殊平A -> [4]阿德勒QE -> [1]爆发"
        )
        handle = self.combat_context.request_route(
            [self.step_burst_qe, sakiri.step_burst_qe],
            reason="zankou-sakiri 12324 burst-setup",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_after_burst_sakiri)

    # ---- 原子动作工具 ----

    def _ensure_min_dwell(self, step_start: float):
        """确保单步驻场非冻结时间 >= 1.18s, 彻底规避游戏 1.0s 换人 CD 导致的假切人."""
        while self.time_elapsed_accounting_for_freeze(step_start) < self.MIN_SWITCH_DWELL:
            self.check_combat()
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)

    def _cast_real_q(self) -> bool:
        """执行 click_ultimate 并校验动画耗时 >= 1.0s, 过滤 0.09s 假 Q 误判."""
        if not self.task.combat_session.use_ultimate:
            return False
        t0 = self.clock.now()
        if not self.click_ultimate():
            return False
        dur = self.clock.now() - t0
        if dur < self.REAL_Q_MIN_DURATION:
            self.logger.warning(
                f"Daffodill12324: Q animation too short ({dur:.2f}s), ignoring false Q trigger"
            )
            return False
        self._last_q_cast = t0
        self._pending_special_na = True
        self.logger.info(f"Daffodill12324: real Q cast ({dur:.2f}s), pending_special_na=True")
        return True

    def _try_cast_e(self) -> bool:
        timer = self.clock.timer(timeout=self.E_WAIT_TIMEOUT)
        while not timer.expired():
            self.check_combat()
            if self.skill_available():
                cast_start = self.clock.now()
                if self.click_skill(time_out=self.SKILL_TIMEOUT):
                    self._last_e_cast = cast_start
                    self.logger.info(f"Daffodill12324: E cast confirmed in {timer.elapsed():.2f}s")
                    return True
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)
        self.logger.warning(f"Daffodill12324: E unavailable within {self.E_WAIT_TIMEOUT:.1f}s")
        return False

    # ---- 路由步骤 ----

    def step_startup_qe(self) -> bool:
        """启动 [2]: 承接 [1]残虹满环合空过切入, 放 Q -> E."""
        step_start = self.clock.now()
        self.logger.info(f"Daffodill12324: step_startup_qe [2] (启动达芙QE, has_intro={self.has_intro})")
        self._charge_session = getattr(self.task, "combat_session", None)
        self._pending_special_na = False
        q_ok = False
        if self.task.combat_session.use_ultimate:
            if self.ultimate_available():
                q_ok = self._cast_real_q()
            else:
                timer = self.clock.timer(timeout=self.FIRST_Q_CHARGE_SECONDS)
                while not timer.expired() and not self.ultimate_available():
                    self.check_combat()
                    self.heavy_attack(duration=self.HEAVY_ATTACK_TIME)
                    self.sleep(self.LOOP_TICK)
                if self.ultimate_available():
                    q_ok = self._cast_real_q()
        e_ok = self._try_cast_e()
        self._ensure_min_dwell(step_start)
        self.logger.info(
            f"Daffodill12324: step_startup_qe end (q_ok={q_ok}, e_ok={e_ok}, pending_na={self._pending_special_na})"
        )
        return True

    def step_burst_qe(self) -> bool:
        """爆发前戏 [2]: 达芙 Q -> E (真 Q 放出后标记切回打特殊平A; 若过渡段刚放过真Q则跳过2s空等直放E)."""
        step_start = self.clock.now()
        self.logger.info(f"Daffodill12324: step_burst_qe [2] (爆发达芙QE, has_intro={self.has_intro})")
        q_ok = False
        if self.task.combat_session.use_ultimate:
            recently_cast_q = (
                self._last_q_cast is not None
                and self.time_elapsed_accounting_for_freeze(self._last_q_cast) < self.BURST_Q_RECENT_SKIP_GAP
            )
            q_wait = self.BURST_Q_QUICK_CHECK if (recently_cast_q and not self.ultimate_available()) else self.BURST_Q_WAIT_TIMEOUT
            timer = self.clock.timer(timeout=q_wait)
            while not timer.expired():
                self.check_combat()
                if self.ultimate_available():
                    q_ok = self._cast_real_q()
                    break
                self.normal_attack()
                self.sleep(self.ATTACK_INTERVAL)
        e_ok = self._try_cast_e()
        self._ensure_min_dwell(step_start)
        self.logger.info(
            f"Daffodill12324: step_burst_qe end (q_ok={q_ok}, e_ok={e_ok}, pending_na={self._pending_special_na})"
        )
        return True

    def step_fill_e_or_qe(self) -> bool:
        """过渡段 [2]: 放 E; 若此时达芙 Q 已充满则按规则放 Q->E 并标记切回打特殊平A."""
        step_start = self.clock.now()
        self.logger.info(f"Daffodill12324: step_fill_e_or_qe [2] (过渡达芙E/QE, has_intro={self.has_intro})")
        q_ok = False
        can_try_q = self.task.combat_session.use_ultimate and self.ultimate_available()
        if can_try_q and self._last_q_cast is not None:
            if self.time_elapsed_accounting_for_freeze(self._last_q_cast) < self.FILL_Q_MIN_INTERVAL:
                can_try_q = False
        if can_try_q:
            q_ok = self._cast_real_q()
        e_ok = self._try_cast_e()
        self._ensure_min_dwell(step_start)
        self.logger.info(
            f"Daffodill12324: step_fill_e_or_qe end (q_ok={q_ok}, e_ok={e_ok}, pending_na={self._pending_special_na})"
        )
        return True

    def step_special_na(self) -> bool:
        """切回 [2]: 触发达芙 Q 后 2 次特殊平A (停留 >=1.40s, 彻底避免切阿德勒卡换人CD)."""
        step_start = self.clock.now()
        self.logger.info(f"Daffodill12324: step_special_na [2] (切回达芙触发2次特殊平A, has_intro={self.has_intro})")
        self._pending_special_na = False
        timer = self.clock.timer(timeout=self.SPECIAL_NA_DURATION)
        while not timer.expired():
            self.check_combat()
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)
        self._ensure_min_dwell(step_start)
        return True

    def step_charge_na3(self) -> bool:
        """过渡充能 [2]: 承接 [1]黄E, 平A 3 次后切回 [1]继续平A充能."""
        step_start = self.clock.now()
        self.logger.info(f"Daffodill12324: step_charge_na3 [2] (过渡达芙平A3次, has_intro={self.has_intro})")
        for _ in range(self.CHARGE_NA3_HITS):
            self.check_combat()
            self.normal_attack()
            self.sleep(self.CHARGE_NA3_INTERVAL)
        self._ensure_min_dwell(step_start)
        return True

    def reset_state(self):
        super().reset_state()
        self._charge_session = None
        self._pending_special_na = False
        self._last_q_cast = None
        self._last_e_cast = None

    def on_combat_end(self, chars):
        super().on_combat_end(chars)
        self._charge_session = None
        self._pending_special_na = False
        self._last_q_cast = None
        self._last_e_cast = None
