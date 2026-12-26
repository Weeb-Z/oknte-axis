"""浔+娜娜莉图解循环轴 - 3号位 九原 (JiuyuanDiagram).

按图解轴执行 3 个节点:
- 步骤 [2]: 3E (进 16s CD)
- 步骤 [4] 记录2: 吃零的满环合入场触发入场技能作为记录2 (不放 E/Q), 完成后即切娜娜莉
- 步骤 [7]: 吃零的满环合入场 -> 3Q+3E
"""

from src.char.BaseChar import BaseChar
from src.char.Jiuyuan import Jiuyuan
from src.combat.planner import Planner, RoleProfile


class JiuyuanDiagram(Jiuyuan):
    en_name = "JiuyuanDiagram"
    cn_name = "九原"
    element = BaseChar.ElementType.GREEN
    _diagram_role = "jiuyuan"

    # ---- 可微调参数区 ----
    E_WAIT_TIMEOUT = 3.5       # 等待 16s E CD 转好上限
    SKILL_TIMEOUT = 3.0        # E 释放超时
    Q_WAIT_TIMEOUT = 1.5       # 等待 Q 图标亮起上限
    INTRO_RECORD_HOLD = 0.65   # 步骤 [4] 环合入场 (记录2) wait_intro 停留时长
    INTRO_POST_SETTLE = 0.50   # 步骤 [4] wait_intro 后补足 0.50s (0.65+0.50=1.15s 稳吃记录2且彻底避开 1.0s 换人CD)
    MIN_SWITCH_DWELL = 1.15    # 非环合入场步骤最短非冻结驻场秒数 (防切人CD假切人)
    INTRO_POLL_INTERVAL = 0.08 # 入场早退轮询间隔
    LOOP_TICK = 0.05           # 通用轮询间隔

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.planner_handles_arc = True

    def describe_role(self):
        return RoleProfile(
            role=Planner.Role.SUB_DPS,
            field_preference=Planner.FieldPreference.SETUP_ONLY,
            max_field_time=0,
            combat_start_priority=0,
        )

    def _is_diagram_team_active(self) -> bool:
        roles = {
            getattr(c, "_diagram_role", None)
            for c in self.task.chars
            if c is not None and not c.is_dead
        }
        return {"zero", "nanally", "jiuyuan", "hotori"}.issubset(roles)

    def combat_plan(self):
        if not self._is_diagram_team_active():
            return super().combat_plan()
        plan = self.plan()
        self.register_ultimate(plan)
        self.register_skill(plan)
        plan.entry = self.perform_diagram_entry
        return plan

    def perform_diagram_entry(self):
        if self.combat_context.has_active_request():
            return
        self.step_e()

    def wait_intro(self, time_out=-1, click=True):
        if not self.has_intro:
            return
        if not self._is_diagram_team_active():
            super().wait_intro(time_out=time_out, click=click)
            return
        # 步骤 [4] 刚放过 E (skill_available=False), 用 INTRO_RECORD_HOLD 稳定吃满入场技能作为记录2;
        # 步骤 [7] E 已就绪 (skill_available=True), 检测到 E 亮起可早退直接接 3QE.
        duration = min(
            self.INTRO_MOTION_FREEZE_DURATION if time_out < 0 else time_out,
            self.INTRO_RECORD_HOLD,
        )
        timer = self.clock.timer(timeout=duration)
        while not timer.expired():
            if self.skill_available():
                break
            if click:
                self.click()
            self.sleep(self.INTRO_POLL_INTERVAL)

    def _try_cast_q(self) -> bool:
        if not self.task.combat_session.use_ultimate:
            return False
        timer = self.clock.timer(timeout=self.Q_WAIT_TIMEOUT)
        while not timer.expired():
            self.check_combat()
            if self.ultimate_available():
                return bool(self.click_ultimate(send_click=True))
            self.sleep(self.LOOP_TICK)
        return False

    def _try_cast_e(self) -> bool:
        timer = self.clock.timer(timeout=self.E_WAIT_TIMEOUT)
        while not timer.expired():
            self.check_combat()
            if self.skill_available():
                if self.click_skill(time_out=self.SKILL_TIMEOUT):
                    self.logger.info(f"JiuyuanDiagram: E cast confirmed in {timer.elapsed():.2f}s")
                    return True
            self.normal_attack()
            self.sleep(self.INTRO_POLL_INTERVAL)
        self.logger.warning(f"JiuyuanDiagram: E not ready within {self.E_WAIT_TIMEOUT:.1f}s")
        return False

    def _ensure_min_dwell(self, step_start: float):
        while self.time_elapsed_accounting_for_freeze(step_start) < self.MIN_SWITCH_DWELL:
            self.check_combat()
            self.normal_attack()
            self.sleep(self.INTRO_POLL_INTERVAL)

    def step_e(self) -> bool:
        """步骤 [2]: 3E."""
        step_start = self.clock.now()
        self.logger.info("JiuyuanDiagram: step_e [2] (3E)")
        self._try_cast_e()
        self._ensure_min_dwell(step_start)
        return True

    def step_intro_record(self) -> bool:
        """步骤 [4] 记录2: 吃零满环合入场技能 (不放 E/Q, wait_intro 0.65s + 0.50s 稳过 1.15s 换人CD)."""
        step_start = self.clock.now()
        self.logger.info(f"JiuyuanDiagram: step_intro_record [4] (记录2 环合入场, has_intro={self.has_intro})")
        if not self.has_intro:
            self._ensure_min_dwell(step_start)
        else:
            timer = self.clock.timer(timeout=self.INTRO_POST_SETTLE)
            while not timer.expired():
                self.check_combat()
                self.normal_attack()
                self.sleep(self.INTRO_POLL_INTERVAL)
        return True

    def step_qe(self) -> bool:
        """步骤 [7]: 3Q+3E."""
        step_start = self.clock.now()
        self.logger.info("JiuyuanDiagram: step_qe [7] (3Q+E)")
        self._try_cast_q()
        self._try_cast_e()
        self._ensure_min_dwell(step_start)
        return True
