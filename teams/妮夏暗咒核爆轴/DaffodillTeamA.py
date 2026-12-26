"""妮夏暗咒核爆轴 (截图A队) - 3号位 达芙蒂尔 (DaffodillTeamA, 全队总控).

完整闭环 (~19.6s 非冻结单轮, 全队 16s E CD 100% 对齐, 零卡手):
1. 启动 (开局满环合): [1]妮夏(满环合直切[3]) -> 触发 魂+暗 黯星×2!
2. [3]达芙 Q->E (挂 45s 洞察倾陷, 标记待切回打 2 次特殊平A)
3. [4]残虹 速切副C: Z蓄力 -> 黄E绯影闪 -> 有Q放Q (触发 暗+咒 常驻浊燃 + 暗+魂+咒 三色失谐)
4. (若达芙放了真Q) [3]切回达芙 特殊平A (1.40s, 打满2次幻影移行且规避换人CD)
5. [2]哈尼娅/早雾 Q->E (爆发前压轴上满全队攻击/减防增益域)
6. [1]妮夏 站场核爆: E连放 -> 长按Z(3.4s) -> Q终结 -> 补A攒环合 -> 回到 [3]达芙无限循环
"""

from src.char.BaseChar import BaseChar
from src.char.Daffodill import Daffodill
from src.combat.planner import FieldClaim, Planner, RoleProfile


class DaffodillTeamA(Daffodill):
    en_name = "DaffodillTeamA"
    cn_name = "达芙蒂尔"
    element = BaseChar.ElementType.PURPLE
    _nteama_role = "daffodill"

    # ---- 可微调参数区 ----
    FIRST_Q_CHARGE_SECONDS = 5.0    # 开局首 Q 未亮时最多重击充能秒数
    LOOP_Q_WAIT_TIMEOUT = 1.2       # 循环轮等待 Q 亮起上限
    RECENT_Q_SKIP_GAP = 14.0        # 若距上次真 Q <14s (洞察45s/幻影移行30s仍在效) 则跳过等待直放 E
    HEAVY_ATTACK_TIME = 0.45        # 开场重击充能长按时长
    E_WAIT_TIMEOUT = 4.5            # 等待 E 就绪上限 (兼容 16s CD)
    SKILL_TIMEOUT = 3.0             # E 释放超时
    SPECIAL_NA_DURATION = 1.40      # Q 后切回达芙平A时长 (稳定打出2次幻影移行, 且 >1.15s 防换人CD)
    MIN_SWITCH_DWELL = 1.18         # 单步最短非冻结驻场时间
    REAL_Q_MIN_DURATION = 1.0       # 真大招最短耗时门槛 (过滤 0.09s 假 Q 误判)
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
        # 开局 [1] 妮夏满环合直切 [3] 达芙, 起手即触发 魂->暗 黯星×2 并挂洞察
        return RoleProfile(
            role=Planner.Role.SUPPORT,
            field_preference=Planner.FieldPreference.SETUP_ONLY,
            max_field_time=0,
            combat_start_priority=100 if self._is_teama_active() else 0,
        )

    def _find_teama_members(self):
        roles = {}
        for c in self.task.chars:
            if c is None or c.is_dead:
                continue
            r = getattr(c, "_nteama_role", None)
            if r:
                roles[r] = c
        if all(k in roles for k in ("nitsa", "buffer", "daffodill", "zankou")):
            return roles["nitsa"], roles["buffer"], roles["zankou"]
        return None

    def _is_teama_active(self) -> bool:
        return not self.is_dead and self._find_teama_members() is not None

    def combat_plan(self):
        if not self._is_teama_active():
            return super().combat_plan()
        plan = self.plan()
        self.register_ultimate(plan)
        self.register_skill(plan)
        if not self.combat_context.has_strict_route() and not self.combat_context.has_active_request():
            plan.add(FieldClaim.strict(reason="start nitsa-daff-zankou team A rotation"))
        plan.entry = self.perform_teama_entry
        return plan

    def wait_intro(self, time_out=-1, click=True):
        if not self.has_intro:
            return
        if not self._is_teama_active():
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

    def perform_teama_entry(self):
        if self.combat_context.has_active_request():
            return
        team = self._find_teama_members()
        if team is None:
            super().perform_entry()
            return
        self.step_startup_qe()
        self._schedule_after_daff_qe()

    def _schedule_after_daff_qe(self):
        team = self._find_teama_members()
        if team is None:
            return
        _, _, zankou = team
        self.logger.info("DaffodillTeamA: scheduling [4]残虹速切副C (Z->黄E->Q)")
        handle = self.combat_context.request_route(
            [zankou.step_sub_burst],
            reason="nitsa-teama zankou-sub",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_after_zankou_sub)

    def _schedule_after_zankou_sub(self):
        team = self._find_teama_members()
        if team is None:
            return
        nitsa, buf, _ = team
        steps = []
        if self._pending_special_na:
            steps.append(self.step_special_na)
        steps.extend([buf.step_buff_qe, nitsa.step_burst])
        desc = "[3]达芙特殊平A -> " if self._pending_special_na else ""
        self.logger.info(
            f"DaffodillTeamA: scheduling tail -> {desc}[2]{buf.cn_name}QE -> [1]妮夏站场核爆"
        )
        handle = self.combat_context.request_route(
            steps,
            reason="nitsa-teama burst-tail",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_next_loop)

    def _schedule_next_loop(self):
        team = self._find_teama_members()
        if team is None:
            return
        _, _, zankou = team
        self.logger.info("DaffodillTeamA: scheduling NEXT loop -> [3]达芙QE -> [4]残虹副C")
        handle = self.combat_context.request_route(
            [self.step_loop_qe, zankou.step_sub_burst],
            reason="nitsa-teama loop-head",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_after_zankou_sub)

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
            self.logger.warning(
                f"DaffodillTeamA: Q animation too short ({dur:.2f}s), ignoring false Q trigger"
            )
            return False
        self._last_q_cast = t0
        self._pending_special_na = True
        self.logger.info(f"DaffodillTeamA: real Q cast ({dur:.2f}s), pending_special_na=True")
        return True

    def _try_cast_e(self) -> bool:
        timer = self.clock.timer(timeout=self.E_WAIT_TIMEOUT)
        while not timer.expired():
            self.check_combat()
            if self.skill_available():
                cast_start = self.clock.now()
                if self.click_skill(time_out=self.SKILL_TIMEOUT):
                    self._last_e_cast = cast_start
                    self.logger.info(f"DaffodillTeamA: E cast confirmed in {timer.elapsed():.2f}s")
                    return True
            self.normal_attack()
            self.sleep(self.ATTACK_INTERVAL)
        self.logger.warning(f"DaffodillTeamA: E unavailable within {self.E_WAIT_TIMEOUT:.1f}s")
        return False

    # ---- 路由步骤 ----

    def step_startup_qe(self) -> bool:
        """启动 [3]: 承接 [1]妮夏满环合直切触发黯星×2, 放 Q -> E."""
        step_start = self.clock.now()
        self.logger.info(f"DaffodillTeamA: step_startup_qe [3] (has_intro={self.has_intro})")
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
            f"DaffodillTeamA: step_startup_qe end (q_ok={q_ok}, e_ok={e_ok}, pending_na={self._pending_special_na})"
        )
        return True

    def step_loop_qe(self) -> bool:
        """循环 [3]: 承接 [1]妮夏满环合切入触发黯星×2, 有 Q 放 Q->E, 无 Q 直放 E."""
        step_start = self.clock.now()
        self.logger.info(f"DaffodillTeamA: step_loop_qe [3] (has_intro={self.has_intro})")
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
            f"DaffodillTeamA: step_loop_qe end (q_ok={q_ok}, e_ok={e_ok}, pending_na={self._pending_special_na})"
        )
        return True

    def step_special_na(self) -> bool:
        """切回 [3]: 触发达芙 Q 后 2 次特殊平A 幻影移行 (停留 1.40s 彻底规避换人 CD)."""
        step_start = self.clock.now()
        self.logger.info(f"DaffodillTeamA: step_special_na [3] (has_intro={self.has_intro})")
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
