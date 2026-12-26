"""残虹倾陷·早雾12324轴 - 3号位 早雾 (Sakiri12324).

双阶段执行:
- 爆发前戏 step_burst_qe: 早雾 Q -> E 上团队攻击增益与减防, 并记录真 Q / E 时间戳供冷却对齐
- 过渡阶段 step_fill_e: 仅放 E (若此时早雾 Q 已提前充满且达芙刚放过Q+阿德勒E已就绪, 自动升级为爆发 Q->E)
"""

from src.char.Sakiri import Sakiri
from src.combat.planner import Planner, RoleProfile


class Sakiri12324(Sakiri):
    en_name = "Sakiri12324"
    cn_name = "早雾"
    _zk12324_role = "sakiri"

    # ---- 可微调参数区 ----
    BURST_Q_WAIT_TIMEOUT = 2.0    # 爆发阶段等待 Q 亮起上限
    E_WAIT_TIMEOUT = 4.5          # 等待 E 就绪上限 (兼容 16s CD)
    SKILL_DOWN_TIME = 0.25        # 早雾 E 按住时长
    SKILL_TIMEOUT = 3.0           # E 释放超时
    MIN_SWITCH_DWELL = 1.15       # 单步最短非冻结驻场时间 (防换人 CD 卡死)
    REAL_Q_MIN_DURATION = 1.0     # 真大招最短耗时门槛 (过滤 0.08s 假 Q 误判)
    EARLY_BURST_Q_MIN_GAP = 22.0  # 过渡段提前转爆发的最小早雾 Q 间隔
    INTRO_POLL_INTERVAL = 0.06    # 入场早退轮询间隔
    LOOP_TICK = 0.05              # 通用轮询间隔

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.planner_handles_arc = True
        self._last_q_cast = None
        self._last_e_cast = None
        self._early_burst_triggered = False

    def describe_role(self):
        return RoleProfile(
            role=Planner.Role.SUPPORT,
            field_preference=Planner.FieldPreference.SETUP_ONLY,
            max_field_time=0,
            combat_start_priority=0,
        )

    def _find_12324_roles(self):
        roles = {}
        for c in self.task.chars:
            if c is None or c.is_dead:
                continue
            r = getattr(c, "_zk12324_role", None)
            if r:
                roles[r] = c
        return roles

    def _is_12324_team_active(self) -> bool:
        return {"zankou", "daffodill", "sakiri", "adler"}.issubset(self._find_12324_roles().keys())

    def combat_plan(self):
        if not self._is_12324_team_active():
            return super().combat_plan()
        plan = self.plan()
        self.register_ultimate(plan, add_tags=Planner.ActionTag.TEAM_BUFF)
        self.register_skill(plan, add_tags=Planner.ActionTag.TEAM_BUFF)
        plan.entry = self.perform_12324_entry
        return plan

    def perform_12324_entry(self):
        if self.combat_context.has_active_request():
            return
        self.step_burst_qe()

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

    def _ensure_min_dwell(self, step_start: float):
        while self.time_elapsed_accounting_for_freeze(step_start) < self.MIN_SWITCH_DWELL:
            self.check_combat()
            self.normal_attack()
            self.sleep(self.LOOP_TICK)

    def _cast_real_q(self) -> bool:
        if not self.task.combat_session.use_ultimate:
            return False
        t0 = self.clock.now()
        if not self.click_ultimate():
            return False
        dur = self.clock.now() - t0
        if dur < self.REAL_Q_MIN_DURATION:
            self.logger.warning(
                f"Sakiri12324: Q animation too short ({dur:.2f}s), ignoring false Q trigger"
            )
            return False
        self._last_q_cast = t0
        self.logger.info(f"Sakiri12324: real Q cast ({dur:.2f}s)")
        return True

    def _try_cast_e(self) -> bool:
        e_timer = self.clock.timer(timeout=self.E_WAIT_TIMEOUT)
        while not e_timer.expired():
            self.check_combat()
            if self.skill_available():
                cast_start = self.clock.now()
                if self.click_skill(down_time=self.SKILL_DOWN_TIME, time_out=self.SKILL_TIMEOUT):
                    self._last_e_cast = cast_start
                    self.logger.info(f"Sakiri12324: E cast confirmed in {e_timer.elapsed():.2f}s")
                    return True
            self.normal_attack()
            self.sleep(self.LOOP_TICK)
        self.logger.warning(f"Sakiri12324: E unavailable within {self.E_WAIT_TIMEOUT:.1f}s")
        return False

    def step_burst_qe(self) -> bool:
        """启动 / 爆发前戏 [3]: 早雾 Q -> E 上增益."""
        step_start = self.clock.now()
        self._early_burst_triggered = False
        self.logger.info("Sakiri12324: step_burst_qe [3] (爆发早雾QE)")
        q_ok = False
        if self.task.combat_session.use_ultimate:
            q_timer = self.clock.timer(timeout=self.BURST_Q_WAIT_TIMEOUT)
            while not q_timer.expired():
                self.check_combat()
                if self.ultimate_available():
                    q_ok = self._cast_real_q()
                    break
                self.sleep(self.LOOP_TICK)
        e_ok = self._try_cast_e()
        self._ensure_min_dwell(step_start)
        self.logger.info(f"Sakiri12324: step_burst_qe end (q_ok={q_ok}, e_ok={e_ok})")
        return True

    def step_fill_e(self) -> bool:
        """过渡段 [3]: 放 E; 若早雾 Q 提前充满且达芙刚开Q+阿德勒E可用, 原地转入爆发 Q->E."""
        step_start = self.clock.now()
        self._early_burst_triggered = False
        self.logger.info("Sakiri12324: step_fill_e [3] (过渡早雾E)")

        roles = self._find_12324_roles()
        daff = roles.get("daffodill")
        adler = roles.get("adler")
        q_gap_ok = (
            self._last_q_cast is None
            or self.time_elapsed_accounting_for_freeze(self._last_q_cast) >= self.EARLY_BURST_Q_MIN_GAP
        )
        can_upgrade_burst = (
            self.task.combat_session.use_ultimate
            and self.ultimate_available()
            and q_gap_ok
            and bool(getattr(daff, "_pending_special_na", False))
            and (adler is None or bool(adler.skill_available()))
        )

        q_ok = False
        if can_upgrade_burst:
            self.logger.info("Sakiri12324: Q ready in fill phase with Daff Q & Adler E -> upgrading to BURST QE")
            q_ok = self._cast_real_q()
            if q_ok:
                self._early_burst_triggered = True

        e_ok = self._try_cast_e()
        self._ensure_min_dwell(step_start)
        self.logger.info(
            f"Sakiri12324: step_fill_e end (q_ok={q_ok}, e_ok={e_ok}, early_burst={self._early_burst_triggered})"
        )
        return True

    def reset_state(self):
        super().reset_state()
        self._last_q_cast = None
        self._last_e_cast = None
        self._early_burst_triggered = False

    def on_combat_end(self, chars):
        super().on_combat_end(chars)
        self._last_q_cast = None
        self._last_e_cast = None
        self._early_burst_triggered = False
