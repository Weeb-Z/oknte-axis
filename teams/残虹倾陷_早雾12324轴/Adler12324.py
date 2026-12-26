"""残虹倾陷·早雾12324轴 - 4号位 阿德勒 (Adler12324).

双阶段执行:
- 启动 / 爆发前戏 step_burst_qe: 阿德勒 Q -> E 套盾 (若进场 Q 尚未亮则先 E 套盾再顺检一次 Q, 不漏盾也不漏大)
- 过渡阶段 step_fill_e: 仅放 E 套盾速切, 记录 _last_e_cast 供 [1]残虹平A充能段对齐 16s 冷却窗口
"""

from src.char.Adler import Adler
from src.combat.planner import Planner, RoleProfile


class Adler12324(Adler):
    en_name = "Adler12324"
    cn_name = "阿德勒"
    _zk12324_role = "adler"

    # ---- 可微调参数区 ----
    PRE_E_ATTACK_TIME = 0.0     # E 前普攻叠层时长 (默认 0.0s 速切保早雾增益)
    E_WAIT_TIMEOUT = 4.5        # 等待 E 就绪上限 (兼容 16s CD)
    Q_WAIT_TIMEOUT = 1.0        # 爆发阶段等待 Q 亮起上限
    POST_E_Q_CHECK = 0.25       # 若先放了 E, 短等顺检一次 Q
    SKILL_TIMEOUT = 3.0         # E 释放超时
    MIN_SWITCH_DWELL = 1.15     # 单步最短非冻结驻场时间 (防切残虹卡换人 CD)
    REAL_Q_MIN_DURATION = 1.0   # 真大招最短耗时门槛
    INTRO_POLL_INTERVAL = 0.06  # 入场早退轮询间隔
    LOOP_TICK = 0.05            # 通用轮询间隔

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.planner_handles_arc = True
        self._last_e_cast = None
        self._last_q_cast = None

    def describe_role(self):
        return RoleProfile(
            role=Planner.Role.SUPPORT,
            field_preference=Planner.FieldPreference.SETUP_ONLY,
            max_field_time=0,
            combat_start_priority=0,
        )

    def _is_12324_team_active(self) -> bool:
        roles = {
            getattr(c, "_zk12324_role", None)
            for c in self.task.chars
            if c is not None and not c.is_dead
        }
        return {"zankou", "daffodill", "sakiri", "adler"}.issubset(roles)

    def combat_plan(self):
        if not self._is_12324_team_active():
            return super().combat_plan()
        plan = self.plan()
        self.register_skill(plan, add_tags=Planner.ActionTag.TEAM_BUFF)
        self.register_ultimate(plan)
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
            if self.skill_available() or self.ultimate_available():
                break
            if click:
                self.click()
            self.sleep(self.INTRO_POLL_INTERVAL)

    def _ensure_min_dwell(self, step_start: float):
        while self.time_elapsed_accounting_for_freeze(step_start) < self.MIN_SWITCH_DWELL:
            self.check_combat()
            self.normal_attack()
            self.sleep(self.LOOP_TICK)

    def _try_cast_e(self) -> bool:
        if self.PRE_E_ATTACK_TIME > 0 and self.skill_available():
            self.continues_normal_attack(self.PRE_E_ATTACK_TIME)
        timer = self.clock.timer(timeout=self.E_WAIT_TIMEOUT)
        while not timer.expired():
            self.check_combat()
            if self.skill_available():
                cast_start = self.clock.now()
                if self.click_skill(time_out=self.SKILL_TIMEOUT):
                    self._last_e_cast = cast_start
                    self.logger.info(f"Adler12324: E shield cast in {timer.elapsed():.2f}s")
                    return True
            self.normal_attack()
            self.sleep(self.LOOP_TICK)
        self.logger.warning(f"Adler12324: E unavailable within {self.E_WAIT_TIMEOUT:.1f}s")
        return False

    def _try_cast_real_q(self, timeout: float) -> bool:
        if not self.task.combat_session.use_ultimate:
            return False
        timer = self.clock.timer(timeout=timeout)
        while not timer.expired():
            self.check_combat()
            if self.ultimate_available():
                t0 = self.clock.now()
                if self.click_ultimate():
                    dur = self.clock.now() - t0
                    if dur >= self.REAL_Q_MIN_DURATION:
                        self._last_q_cast = t0
                        self.logger.info(f"Adler12324: real Q cast ({dur:.2f}s)")
                        return True
                    self.logger.warning(
                        f"Adler12324: Q animation too short ({dur:.2f}s), ignoring false Q trigger"
                    )
                    return False
            self.sleep(self.LOOP_TICK)
        return False

    def step_burst_qe(self) -> bool:
        """启动 / 爆发前戏 [4]: 阿德勒 Q -> E 套盾 (若 Q 未亮则先 E 套盾再顺检一次 Q)."""
        step_start = self.clock.now()
        self.logger.info("Adler12324: step_burst_qe [4] (爆发阿德勒QE套盾)")
        q_ok = self._try_cast_real_q(self.Q_WAIT_TIMEOUT)
        e_ok = self._try_cast_e()
        if not q_ok and self.task.combat_session.use_ultimate and self.ultimate_available():
            if e_ok and self.POST_E_Q_CHECK > 0:
                self.sleep(self.POST_E_Q_CHECK)
            q_ok = self._try_cast_real_q(0.4)
        self._ensure_min_dwell(step_start)
        self.logger.info(f"Adler12324: step_burst_qe end (q_ok={q_ok}, e_ok={e_ok})")
        return True

    def step_fill_e(self) -> bool:
        """过渡段 [4]: 仅放 E 套盾速切, 保留 Q 给爆发阶段."""
        step_start = self.clock.now()
        self.logger.info("Adler12324: step_fill_e [4] (过渡阿德勒E套盾)")
        e_ok = self._try_cast_e()
        self._ensure_min_dwell(step_start)
        self.logger.info(f"Adler12324: step_fill_e end (e_ok={e_ok})")
        return True

    def reset_state(self):
        super().reset_state()
        self._last_e_cast = None
        self._last_q_cast = None

    def on_combat_end(self, chars):
        super().on_combat_end(chars)
        self._last_e_cast = None
        self._last_q_cast = None
