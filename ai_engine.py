"""Boss 战斗决策 AI 引擎（效用 AI / Utility AI）。

核心思想：Boss 不写死"如果 A 就 B"，而是给每个候选动作打分（0~10），
选当前战况下效用最高的动作。战况包括玩家血量、距离、是否破防、
Boss 怒气值、大招冷却等。这样 Boss 显得"灵活、会看情况出招"。

本引擎纯算法、离线可跑、零依赖，专注于"决策可解释"——
每次决策都会返回理由文字 + 各动作效用打分，方便前端可视化"思考过程"。

战场坐标：俯视 2D，x/y 范围 0~100。Boss 与玩家各为一个点。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

# ---------------------------------------------------------------------------
# 状态定义
# ---------------------------------------------------------------------------

FIELD = 100  # 战场边长（坐标 0~100）


@dataclass
class BattleState:
    player_hp: float = 100.0       # 玩家血量 0~100
    boss_hp: float = 100.0         # Boss 血量 0~100
    boss_resource: float = 0.0     # Boss 怒气/能量 0~100，满则放大招
    player_x: float = 75.0         # 玩家坐标
    player_y: float = 50.0
    boss_x: float = 25.0           # Boss 坐标
    boss_y: float = 50.0
    player_broken: bool = False    # 玩家是否处于破防（硬直）状态
    player_attacking: bool = False # 玩家本回合是否正在攻击
    ult_cd: int = 0                # 大招剩余冷却（回合）

    def clone(self) -> "BattleState":
        return BattleState(
            player_hp=self.player_hp, boss_hp=self.boss_hp,
            boss_resource=self.boss_resource, player_x=self.player_x,
            player_y=self.player_y, boss_x=self.boss_x, boss_y=self.boss_y,
            player_broken=self.player_broken, player_attacking=self.player_attacking,
            ult_cd=self.ult_cd,
        )


# 动作名常量
A_COMBO = "combo"                  # 连招（破防时高伤）
A_HEAVY = "heavy_strike"           # 重击
A_RANGED = "ranged_barrage"        # 远程弹幕
A_REPOSITION = "reposition"        # 走位拉扯
A_GUARD = "guard"                  # 防御架招
A_ULTIMATE = "ultimate"            # 爆发大招

ACTION_LABELS: Dict[str, str] = {
    A_COMBO: "连招", A_HEAVY: "重击", A_RANGED: "远程弹幕",
    A_REPOSITION: "走位拉扯", A_GUARD: "防御架招", A_ULTIMATE: "爆发大招",
}


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------

def distance(s: BattleState) -> float:
    return math.hypot(s.player_x - s.boss_x, s.player_y - s.boss_y)


def distance_band(s: BattleState) -> str:
    d = distance(s)
    if d < 28:
        return "近"
    if d < 55:
        return "中"
    return "远"


# ---------------------------------------------------------------------------
# 效用打分（核心 AI）
# ---------------------------------------------------------------------------

def score_actions(s: BattleState) -> Dict[str, float]:
    """返回每个候选动作的效用分（0~10）。数值越高越该做。"""
    d = distance(s)
    band = distance_band(s)
    scores: Dict[str, float] = {}

    # 连招：贴身 + 破防时收益最高
    if band == "近" and s.player_broken:
        scores[A_COMBO] = 9.6
    elif band == "近":
        scores[A_COMBO] = 7.2
    else:
        scores[A_COMBO] = 1.0  # 够不到，几乎不做

    # 重击：近/中距离稳定输出
    if d <= 45:
        scores[A_HEAVY] = 7.6
    elif d <= 62:
        scores[A_HEAVY] = 4.2
    else:
        scores[A_HEAVY] = 1.6

    # 远程弹幕：中/远距离有效，贴脸放很蠢
    if d > 40:
        scores[A_RANGED] = 7.1
    elif d > 25:
        scores[A_RANGED] = 4.4
    else:
        scores[A_RANGED] = 0.5

    # 走位：太远就拉近；玩家贴脸攻击就拉开躲
    if d > 60:
        scores[A_REPOSITION] = 6.6
    elif s.player_attacking and d <= 30:
        scores[A_REPOSITION] = 5.6
    else:
        scores[A_REPOSITION] = 3.0

    # 防御：玩家正在攻击且未破防时减伤很值
    if s.player_attacking and not s.player_broken:
        scores[A_GUARD] = 7.0
    else:
        scores[A_GUARD] = 2.0

    # 爆发大招：怒气满且无冷却时几乎必放
    if s.boss_resource >= 100 and s.ult_cd <= 0:
        scores[A_ULTIMATE] = 10.0
    else:
        scores[A_ULTIMATE] = 0.3

    return scores


def _reason(action: str, s: BattleState, scores: Dict[str, float]) -> str:
    """生成人类可读的决策理由，体现'为什么选它'。"""
    band = distance_band(s)
    top = max(scores.values())
    if action == A_ULTIMATE:
        return f"怒气已满({int(s.boss_resource)}%)且无冷却，爆发大招效用最高({top:.1f})，直接开大收割。"
    if action == A_COMBO:
        if s.player_broken:
            return f"玩家破防且距离{band}，连招效用最高({top:.1f})，抓住硬直打满伤害。"
        return f"距离{band}贴身，连招效用最高({top:.1f})，持续近身压制。"
    if action == A_HEAVY:
        return f"距离{band}，重击是稳定高效选择(效用{top:.1f})，保持输出节奏。"
    if action == A_RANGED:
        return f"距离{band}偏远，远程弹幕效用最高({top:.1f})，避免无意义贴脸。"
    if action == A_REPOSITION:
        if distance(s) > 60:
            return f"距离{band}过远，走位贴近效用最高({top:.1f})，拉进攻击范围。"
        return f"玩家贴脸攻击，走位拉开效用最高({top:.1f})，规避伤害。"
    if action == A_GUARD:
        return f"玩家正在攻击且未破防，防御架招效用最高({top:.1f})，减伤反打。"
    return f"综合评估后选择【{ACTION_LABELS.get(action, action)}】(效用{top:.1f})。"


# ---------------------------------------------------------------------------
# 决策 + 执行
# ---------------------------------------------------------------------------

@dataclass
class TurnResult:
    action: str
    action_label: str
    reason: str
    scores: Dict[str, float]
    state_before: BattleState
    state_after: BattleState
    # 给前端动画用的事件
    events: List[dict] = field(default_factory=list)
    damage_to_player: float = 0.0
    resource_gain: float = 0.0


def decide_and_act(state: BattleState) -> TurnResult:
    """决策并推进一个回合，返回完整结果（含动画事件）。"""
    s = state.clone()
    before = state.clone()
    scores = score_actions(s)
    best = max(scores, key=scores.get)  # 效用最高者胜
    reason = _reason(best, s, scores)

    events: List[dict] = []
    dmg = 0.0
    res_gain = 0.0

    bx0, by0 = s.boss_x, s.boss_y
    px, py = s.player_x, s.player_y

    if best == A_COMBO:
        dmg = 18.0 if s.player_broken else 10.0
        res_gain = 12.0
        events.append({"type": "attack", "style": "melee_combo",
                       "from": (bx0, by0), "to": (px, py), "damage": dmg})
    elif best == A_HEAVY:
        dmg = 12.0
        res_gain = 10.0
        events.append({"type": "attack", "style": "melee_heavy",
                       "from": (bx0, by0), "to": (px, py), "damage": dmg})
    elif best == A_RANGED:
        dmg = 9.0 if distance(s) > 55 else 7.0
        res_gain = 8.0
        events.append({"type": "attack", "style": "ranged",
                       "from": (bx0, by0), "to": (px, py), "damage": dmg})
    elif best == A_REPOSITION:
        # 太远则拉近，否则拉开
        if distance(s) > 60:
            tx = bx0 + (px - bx0) * 0.45
            ty = by0 + (py - by0) * 0.45
        else:
            tx = bx0 - (px - bx0) * 0.35
            ty = by0 - (py - by0) * 0.35
        tx = min(max(tx, 5), 95)
        ty = min(max(ty, 5), 95)
        s.boss_x, s.boss_y = tx, ty
        res_gain = 5.0
        events.append({"type": "move", "from": (bx0, by0), "to": (tx, ty)})
    elif best == A_GUARD:
        res_gain = 6.0
        # 玩家正在攻击则抵消部分伤害（演示用：玩家本回合伤害被减）
        events.append({"type": "guard", "from": (bx0, by0)})
    elif best == A_ULTIMATE:
        dmg = 30.0
        res_gain = -s.boss_resource  # 清空怒气
        s.boss_resource = 0.0
        s.ult_cd = 3
        events.append({"type": "attack", "style": "ultimate",
                       "from": (bx0, by0), "to": (px, py), "damage": dmg})

    # 应用伤害 / 资源
    s.player_hp = max(0.0, s.player_hp - dmg)
    if res_gain > 0:
        s.boss_resource = min(100.0, s.boss_resource + res_gain)
    s.boss_resource = round(s.boss_resource, 1)

    # 冷却递减
    if s.ult_cd > 0:
        s.ult_cd -= 1

    # 玩家侧简单模拟：玩家偶尔攻击 / 移动，制造动态战况
    _simulate_player(s)

    return TurnResult(
        action=best, action_label=ACTION_LABELS[best], reason=reason,
        scores=scores, state_before=before, state_after=s,
        events=events, damage_to_player=dmg, resource_gain=res_gain,
    )


def _simulate_player(s: BattleState) -> None:
    """极简玩家 AI：随机小幅移动 + 偶尔攻击，仅用于让演示有动态。"""
    import random
    # 玩家移动（朝/远离 Boss）
    dx = s.player_x - s.boss_x
    dy = s.player_y - s.boss_y
    m = math.hypot(dx, dy) or 1
    step = random.choice([-8, -4, 0, 4, 8])
    s.player_x = min(max(s.player_x + dx / m * step, 5), 95)
    s.player_y = min(max(s.player_y + dy / m * step, 5), 95)
    # 偶尔攻击 / 破防恢复
    s.player_attacking = random.random() < 0.5
    if s.player_broken and random.random() < 0.6:
        s.player_broken = False  # 破防恢复
    elif random.random() < 0.12:
        s.player_broken = True   # 偶尔被 Boss 打到破防


# ---------------------------------------------------------------------------
# 批量模拟（连续 N 回合，供前端动画逐步播放）
# ---------------------------------------------------------------------------

def simulate_battle(initial: BattleState, turns: int = 10) -> List[TurnResult]:
    """从初始状态连续模拟 turns 回合，返回每回合结果列表。"""
    s = initial.clone()
    results: List[TurnResult] = []
    for _ in range(turns):
        r = decide_and_act(s)
        results.append(r)
        s = r.state_after.clone()
        if s.player_hp <= 0:
            break
    return results


def default_state() -> BattleState:
    return BattleState()


# 方便前端调用的动作清单
ACTION_LIST = list(ACTION_LABELS.keys())
