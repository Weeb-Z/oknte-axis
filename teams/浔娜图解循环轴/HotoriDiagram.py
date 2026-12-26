"""浔+娜娜莉图解循环轴 - 4号位 浔 (HotoriDiagram, 全队总控).

严格按图解 11 步闭环执行 (结合实测 16s E / 15s Q / 钟表能数据, 约 35s 无限稳定循环):
  [1] 浔 E (开5s记录窗) -> [2] 九原 E -> [3] 零 Q+E (记录1, 满环合)
  --(环合)--> [4] 九原 (记录2, 环合入场)
  -> [5] 娜娜莉 EQR+一直A (记录3, 满环合且同步零1E CD)
  --(环合)--> [6] 零 E (满环合)
  --(环合)--> [7] 九原 Q+E
  -> [8] 浔 Q+一直A (时停内默认3跳AAAA, 可将 JUMP_COUNT 设为 0 改为纯一直A)
  -> [9] 零 A (普攻打满环合)
  --(环合)--> [10] 娜娜莉 E(QR)+一直A (满环合且同步下轮2E/3E/4E CD)
  --(环合)--> [11] 零 (环合入场触发创生, 保留1E给下轮)
  -> 回到 [1] 浔 E
"""

from src.char.BaseChar import BaseChar
from src.char.Hotori import Hotori
from src.combat.planner import FieldClaim, Planner, RoleProfile


class HotoriDiagram(Hotori):
    en_name = "HotoriDiagram"
    cn_name = "浔"
    element = BaseChar.ElementType.WHITE
    _diagram_role = "hotori"

    # ---- 可微调参数区 ----
    E_WAIT_TIMEOUT = 2.5           # 等待 4E 图标就绪上限
    SKILL_TIMEOUT = 3.0            # E 释放超时
    Q_WAIT_TIMEOUT = 3.5           # 等待 4Q 满 100 钟表能上限
    Q_UNSHEATHE_DELAY = 0.60       # Q 过场结束后等可操作再起跳
    JUMP_COUNT = 3                 # 时停内跳A次数 (默认3跳接一直A; 设为0即纯一直A)
    JUMP_KEY_DOWN = 0.14           # Space 按下时长
    JUMP_RISE_WAIT = 0.16          # 起跳到空中出刀延迟
    JUMP_LAND_WAIT = 0.72          # 跳劈落地恢复延迟 (防第2/3次起跳被落地硬直吞掉)
    TIMESTOP_AAAA_INTERVAL = 0.10  # 时停内一直A普攻间隔
    TIMESTOP_MAX_DURATION = 13.0   # 时停等待上限
    MIN_SWITCH_DWELL = 1.15        # 步骤 [1] 4E 最短非冻结驻场秒数 (防切九原撞1.0s换人CD)
    INTRO_POLL_INTERVAL = 0.08     # 入场早退轮询间隔
    LOOP_TICK = 0.05               # 通用轮询间隔

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.planner_handles_arc = True
        self._in_diagram_ult = False

    def describe_role(self):
        return RoleProfile(
            role=Planner.Role.SUB_DPS,
            field_preference=Planner.FieldPreference.SETUP_ONLY,
            max_field_time=0,
            combat_start_priority=100 if self._is_diagram_team_active() else 0,
        )

    def _find_diagram_team(self):
        """查找存活的 4 人图解创生队 (zero, nanally, jiuyuan, hotori), 不限槽位顺序."""
        roles = {}
        for char in self.task.chars:
            if char is None or char.is_dead:
                continue
            role = getattr(char, "_diagram_role", None)
            if role:
                roles[role] = char
        if all(r in roles for r in ("zero", "nanally", "jiuyuan", "hotori")):
            return roles["zero"], roles["nanally"], roles["jiuyuan"]
        return None

    def _is_diagram_team_active(self) -> bool:
        return not self.is_dead and self._find_diagram_team() is not None

    def combat_policies(self) -> None:
        if self._is_diagram_team_active():
            return
        super().combat_policies()

    def combat_plan(self):
        if not self._is_diagram_team_active():
            return super().combat_plan()
        plan = self.plan()
        self.register_ultimate(plan)
        self.register_skill(plan)
        if not self.combat_context.has_strict_route() and not self.combat_context.has_active_request():
            plan.add(FieldClaim.strict(reason="start hotori-nanally diagram 11-step loop"))
        plan.entry = self.perform_diagram_entry
        return plan

    def wait_intro(self, time_out=-1, click=True):
        if not self.has_intro:
            return
        if not self._is_diagram_team_active():
            super().wait_intro(time_out=time_out, click=click)
            return
        duration = self.INTRO_MOTION_FREEZE_DURATION if time_out < 0 else time_out
        timer = self.clock.timer(timeout=duration)
        while not timer.expired():
            if self.ultimate_available() or self.skill_available():
                break
            if click:
                self.click()
            self.sleep(self.INTRO_POLL_INTERVAL)

    def perform_diagram_entry(self):
        if self.combat_context.has_active_request():
            return
        team = self._find_diagram_team()
        if team is None:
            super().perform_entry()
            return
        zero, nanally, jiuyuan = team
        self.step_e()
        self._publish_first_cycle(zero, nanally, jiuyuan)

    def _publish_first_cycle(self, zero, nanally, jiuyuan):
        self.logger.info("HotoriDiagram: scheduling FIRST diagram cycle (steps 2..11)")
        handle = self.combat_context.request_route(
            [
                jiuyuan.step_e,
                zero.step_qe_cycle,
                jiuyuan.step_intro_record,
                nanally.step_record3_eqr_a,
                zero.step_e_cycle,
                jiuyuan.step_qe,
                self.step_q_attack,
                zero.step_a_cycle,
                nanally.step_loop_eqr_a,
                zero.step_intro_handoff,
            ],
            reason="hotori-nanally diagram cycle 1",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_full_loop)

    def _schedule_full_loop(self):
        team = self._find_diagram_team()
        if team is None:
            return
        zero, nanally, jiuyuan = team
        self.logger.info("HotoriDiagram: scheduling FULL diagram loop (steps 1..11)")
        handle = self.combat_context.request_route(
            [
                self.step_e,
                jiuyuan.step_e,
                zero.step_qe_cycle,
                jiuyuan.step_intro_record,
                nanally.step_record3_eqr_a,
                zero.step_e_cycle,
                jiuyuan.step_qe,
                self.step_q_attack,
                zero.step_a_cycle,
                nanally.step_loop_eqr_a,
                zero.step_intro_handoff,
            ],
            reason="hotori-nanally diagram loop",
        )
        if handle is not None:
            handle.on_fulfilled(self._schedule_full_loop)

    def _perform_jump_attack(self, idx: int):
        """单次跳A: Space 起跳 -> 空中左键 -> 落地恢复."""
        self.logger.info(f"HotoriDiagram: jump-A {idx}/{self.JUMP_COUNT} (space down={self.JUMP_KEY_DOWN}s)")
        self.send_key("space", down_time=self.JUMP_KEY_DOWN)
        self.sleep(self.JUMP_RISE_WAIT)
        self.click()
        self.sleep(self.JUMP_LAND_WAIT)

    def _wait_ultimate_unfreeze(self, start, click=True):
        """浔 Q 时停执行器: 等过场结束 -> (可选3跳A) -> 高频一直A至时停结束."""
        if not self._in_diagram_ult:
            return super()._wait_ultimate_unfreeze(start, click=click)

        self.logger.info(f"HotoriDiagram: entering Q time-stop (jump={self.JUMP_COUNT} + 一直A)")
        self.task.in_animation = False
        self.task.wait_until(lambda: not self.has_cd("ultimate"), time_out=2)
        try:
            timer = self.clock.timer(timeout=self.TIMESTOP_MAX_DURATION)
            if self.JUMP_COUNT > 0 and self.Q_UNSHEATHE_DELAY > 0 and self.available("ultimate"):
                self.sleep(self.Q_UNSHEATHE_DELAY)

            for idx in range(1, self.JUMP_COUNT + 1):
                self.check_combat()
                if timer.expired() or not self.available("ultimate"):
                    break
                self._perform_jump_attack(idx)

            self.logger.info("HotoriDiagram: rapid AAAA until time-stop ends")
            while not timer.expired():
                self.check_combat()
                if not self.available("ultimate"):
                    break
                self.click()
                self.sleep(self.TIMESTOP_AAAA_INTERVAL)
        finally:
            duration = self.clock.now() - start - 0.1
            self.add_freeze_duration(start, duration)
        return duration

    def step_e(self) -> bool:
        """步骤 [1]: 浔 E (开 5s 队友技能记录窗)."""
        step_start = self.clock.now()
        self.logger.info("HotoriDiagram: step_e [1] (4E)")
        timer = self.clock.timer(timeout=self.E_WAIT_TIMEOUT)
        cast_ok = False
        while not timer.expired():
            self.check_combat()
            if self.skill_available():
                if self.click_skill(time_out=self.SKILL_TIMEOUT):
                    self.start_records()
                    cast_ok = True
                    self.logger.info(f"HotoriDiagram: 4E cast confirmed in {timer.elapsed():.2f}s")
                    break
            self.sleep(self.LOOP_TICK)
        if not cast_ok:
            self.logger.warning(f"HotoriDiagram: 4E not ready within {self.E_WAIT_TIMEOUT:.1f}s")
        while self.time_elapsed_accounting_for_freeze(step_start) < self.MIN_SWITCH_DWELL:
            self.check_combat()
            self.normal_attack()
            self.sleep(self.LOOP_TICK)
        return True

    def step_q_attack(self) -> bool:
        """步骤 [8]: 浔 Q+一直A (结束后直接交接给零 A 打满环合)."""
        self.logger.info("HotoriDiagram: step_q_attack [8] (4Q+一直A)")
        q_ok = False
        if self.task.combat_session.use_ultimate:
            wait_timer = self.clock.timer(timeout=self.Q_WAIT_TIMEOUT)
            while not wait_timer.expired():
                self.check_combat()
                if self.ultimate_available():
                    self._in_diagram_ult = True
                    try:
                        q_ok = bool(self.click_ultimate(send_click=True))
                    finally:
                        self._in_diagram_ult = False
                    self.clear_records()
                    break
                self.normal_attack()
                self.sleep(self.LOOP_TICK)
        self.logger.info(f"HotoriDiagram: step_q_attack end, q_ok={q_ok}, cycle_full={bool(self.is_cycle_full())}")
        return True

    def reset_state(self):
        super().reset_state()
        self._in_diagram_ult = False

    def on_combat_end(self, chars):
        super().on_combat_end(chars)
        self._in_diagram_ult = False
