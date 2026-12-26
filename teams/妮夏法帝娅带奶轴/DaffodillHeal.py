"""妮夏法帝娅带奶轴 (实战均衡1队) - 3号位 达芙蒂尔 (DaffodillHeal, 全队总控).

完整闭环 (~17.7s 非冻结单轮, 全队 16s E CD 100% 对齐):
1. 启动: [1]妮夏满环合直切 [3]达芙 -> 触发 魂+暗 双重黯星!
2. [3]达芙 Q -> E (挂 45s 洞察倾陷, 标记切回打特殊平A)
3. [2]法帝娅 Q -> E (共享承伤+治疗, 同时 暗->魂 触发黯星)
4. (若达芙放出真Q) [3]切回达芙 特殊平A (1.40s 打满2次幻影移行且规避换人CD)
5. [4]哈尼娅 Q -> E (爆发前压轴上全队攻击增益域 + 召唤物)
6. [1]妮夏 站场核爆: E连放 -> 长按Z(3.4s) -> Q终结 -> 补A攒环合 -> 回到 [3]达芙无限闭环
"""

from src.char.BaseChar import BaseChar
from src.char.Daffodill import Daffodill
from src.combat.planner import FieldClaim, Planner, RoleProfile


class DaffodillHeal(Daffodill):
    en_name = "DaffodillHeal"
    cn_name = "达芙蒂尔"
    element = BaseChar.ElementType.PURPLE
    _nheal_role = "daffodill"

    # ---- 可微调参数区 ----
    FIRST_Q_CHARGE_SECONDS = 5.0    # 开局首 Q 未亮时最多重击充能秒数
    LOOP_Q_WAIT_TIMEOUT = 1.2       # 循环轮等待 Q 亮起上限
    RECENT_Q_SKIP_GAP = 14.0        # 距上次真 Q <14s (洞察45s仍在效) 则跳过等待直放 E
    HEAVY_ATTACK_TIME = 0.45        # 开场重击充能长按时长
    E_WAIT_TIMEOUT = 4.5            # 等待 E 就绪上限
    SKILL_TIMEOUT = 3.0             # E 释放超时
    SPECIAL_NA_DURATION = 1.40      # Q 后切回达芙打 2 次幻影移行特殊平A时长
    MIN_SWITCH_DWELL = 1.18         # 单步最短非冻结驻场时间
    REAL_Q_MIN_DURATION = 1.0       # 真大招最短耗时门槛
    ATTACK_INTERVAL = 0.14          # 普攻间隔
    INTRO_POLL_INTERVAL = 0.06      # 入场早退轮询间隔
    LOOP_TICK = 0.05                # 通用轮询间隔

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.planner_handles_arc = True
        self._pending_special_na = False
        self._last_q_cast = None
        self._last_e_cast = None

    def describe_role(self):
        return RoleProfile(
            role=Planner.Role.SUPPORT,
            field_preference=Planner.FieldPreference.SETUP_ONLY,
            max_field_time=0,
            combat_start_priority=100 if self._is_nheal_team_active() else 0,
        )

    def _find_nheal_members(self):
        roles = {}
        for c in self.task.chars:
            if c is None or c.is_dead:
                continue
            r = getattr(c, "_nheal_role", None)
            if r:
                roles[r] = c
        if all(k in roles for k in ("nitsa", "fadia", "daffodill", "haniel")):
            return roles["nitsa"], roles["fadia"], roles["haniel"]
        return None

    def _is_nheal_team_active(self) -> bool:
        return not self.is_dead and self._find_nheal_members() is not None

    def combat_plan(self):
        if not self._is_nheal_team_active():
            return super().combat_plan()
        plan = self.plan()
        self.register_ultimate(plan)
        self.register_skill(plan)
        if not self.combat_context.has_strict_route() and not self.combat_context.has_active_request():
            plan.add(FieldClaim.strict(reason="start nitsa-fadia-daff-haniel rotation"))
        plan.entry = self.perform_nheal_entry
        return plan

    def wait_intro(self, time_out=-1, click=True):
        if not self.has_intro:
            return
        if not self._is_nheal_team_active():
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

    # ---- 总控路由编排 ----

    def perform_nheal_entry(self):
        if self.combat_context.has_active_request():
            return
        if self._find_nheal_members() is None:
            super().perform_entry()
            return
        self.step_startup_qe()
        self._schedule_after_daff_qe()

    def _schedule_after_daff_qe(self):
        team = self._find_nheal_members()
        if team is None:
            return
        _, fadia, _ = team
        self.logger.info("DaffodillHeal: scheduling [2]法帝娅QE")
        handle = self.combat_context.request_route(
            [fadia.step_heal_qe],
            reason="nitsa-heal fadia-qe",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_after_fadia)

    def _schedule_after_fadia(self):
        team = self._find_nheal_members()
        if team is None:
            return
        nitsa, _, haniel = team
        steps = []
        if self._pending_special_na:
            steps.append(self.step_special_na)
        steps.extend([haniel.step_buff_qe, nitsa.step_burst])
        desc = "[3]达芙特殊平A -> " if self._pending_special_na else ""
        self.logger.info(f"DaffodillHeal: scheduling tail -> {desc}[4]哈尼娅QE -> [1]妮夏站场核爆")
        handle = self.combat_context.request_route(
            steps,
            reason="nitsa-heal burst-tail",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_next_loop)

    def _schedule_next_loop(self):
        team = self._find_nheal_members()
        if team is None:
            return
        _, fadia, _ = team
        self.logger.info("DaffodillHeal: scheduling NEXT loop -> [3]达芙QE -> [2]法帝娅QE")
        handle = self.combat_context.request_route(
            [self.step_loop_qe, fadia.step_heal_qe],
            reason="nitsa-heal loop-head",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_after_fadia)

    # ---- 原子动作工具 ----

    def _ensure_min_dwell(self, step_start: float):
        while self.time_elapsed_accounting_for_freeze(step_start) < self.MIN_SWITCH_DWELL:
            self.check_combat()
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)

    def _cast_real_q(self) -> bool:
        if not self.task.combat_session.use_ultimate:
            return False
        t0 = self.clock.now()
        if not self.click_ultimate():
            return False
        dur = self.clock.now() - t0
        if dur < self.REAL_Q_MIN_DURATION:
            self.logger.warning(f"DaffodillHeal: Q too short ({dur:.2f}s), ignoring false Q")
            return False
        self._last_q_cast = t0
        self._pending_special_na = True
        self.logger.info(f"DaffodillHeal: real Q cast ({dur:.2f}s), pending_special_na=True")
        return True

    def _try_cast_e(self) -> bool:
        timer = self.clock.timer(timeout=self.E_WAIT_TIMEOUT)
        while not timer.expired():
            self.check_combat()
            if self.skill_available():
                cast_start = self.clock.now()
                if self.click_skill(time_out=self.SKILL_TIMEOUT):
                    self._last_e_cast = cast_start
                    self.logger.info(f"DaffodillHeal: E cast confirmed in {timer.elapsed():.2f}s")
                    return True
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)
        self.logger.warning(f"DaffodillHeal: E unavailable within {self.E_WAIT_TIMEOUT:.1f}s")
        return False

    # ---- 路由步骤 ----

    def step_startup_qe(self) -> bool:
        step_start = self.clock.now()
        self.logger.info(f"DaffodillHeal: step_startup_qe [3] (has_intro={self.has_intro})")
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
            f"DaffodillHeal: step_startup_qe end (q_ok={q_ok}, e_ok={e_ok}, pending_na={self._pending_special_na})"
        )
        return True

    def step_loop_qe(self) -> bool:
        step_start = self.clock.now()
        self.logger.info(f"DaffodillHeal: step_loop_qe [3] (has_intro={self.has_intro})")
        q_ok = False
        if self.task.combat_session.use_ultimate:
            recently_q = (
                self._last_q_cast is not None
                and self.time_elapsed_accounting_for_freeze(self._last_q_cast) < self.RECENT_Q_SKIP_GAP
            )
            q_wait = 0.25 if (recently_q and not self.ultimate_available()) else self.LOOP_Q_WAIT_TIMEOUT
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
            f"DaffodillHeal: step_loop_qe end (q_ok={q_ok}, e_ok={e_ok}, pending_na={self._pending_special_na})"
        )
        return True

    def step_special_na(self) -> bool:
        step_start = self.clock.now()
        self.logger.info(f"DaffodillHeal: step_special_na [3] (has_intro={self.has_intro})")
        self._pending_special_na = False
        timer = self.clock.timer(timeout=self.SPECIAL_NA_DURATION)
        while not timer.expired():
            self.check_combat()
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)
        self._ensure_min_dwell(step_start)
        return True

    def reset_state(self):
        super().reset_state()
        self._pending_special_na = False
        self._last_q_cast = None
        self._last_e_cast = None

    def on_combat_end(self, chars):
        super().on_combat_end(chars)
        self._pending_special_na = False
        self._last_q_cast = None
        self._last_e_cast = None
