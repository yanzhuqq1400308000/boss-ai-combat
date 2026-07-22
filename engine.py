"""Boss AI 引擎 —— 给游戏开发者直接集成的干净接口。

单机游戏（Pygame / 自研引擎）只需 import 这个文件，每帧/每回合调用
`decide_boss_action()` 拿到 Boss 该做什么，再映射到你的游戏动作即可。
网游团队可参考 `ai_engine.py` 的效用打分思路，移植到 C# / C++。

设计原则：
- 输入是纯 dict（不依赖 dataclass），方便跨语言/跨引擎对接。
- 输出是纯 dict，包含 action + 理由 + 各动作效用分，便于调试与可视化。
- 无第三方依赖、可离线运行、决策可解释。
"""

from __future__ import annotations

from typing import Dict, Any

from ai_engine import (
    BattleState, score_actions, ACTION_LABELS, decide_and_act,
)


def decide_boss_action(state: Dict[str, Any]) -> Dict[str, Any]:
    """给定战况 dict，返回 Boss 的决策。

    state 支持的字段（缺省用默认值）：
        player_hp, boss_hp, boss_resource  数值 0~100
        player_x, player_y, boss_x, boss_y  战场坐标 0~100
        player_broken   bool  玩家是否破防
        player_attacking bool 玩家本回合是否攻击
        ult_cd          int   大招剩余冷却

    返回：
        {
          "action": "combo",            # 动作名（见 ACTION_LABELS）
          "action_label": "连招",        # 中文标签
          "reason": "玩家破防且距离近...", # 人类可读理由
          "scores": {"combo": 9.6, ...}, # 各动作效用分
          "new_state": {...},            # 推进后的战况
          "events": [...]                # 动画事件（可选）
        }
    """
    bs = BattleState(
        player_hp=float(state.get("player_hp", 100)),
        boss_hp=float(state.get("boss_hp", 100)),
        boss_resource=float(state.get("boss_resource", 0)),
        player_x=float(state.get("player_x", 75)),
        player_y=float(state.get("player_y", 50)),
        boss_x=float(state.get("boss_x", 25)),
        boss_y=float(state.get("boss_y", 50)),
        player_broken=bool(state.get("player_broken", False)),
        player_attacking=bool(state.get("player_attacking", False)),
        ult_cd=int(state.get("ult_cd", 0)),
    )
    result = decide_and_act(bs)
    ns = result.state_after
    return {
        "action": result.action,
        "action_label": result.action_label,
        "reason": result.reason,
        "scores": result.scores,
        "new_state": {
            "player_hp": ns.player_hp, "boss_hp": ns.boss_hp,
            "boss_resource": ns.boss_resource, "player_x": ns.player_x,
            "player_y": ns.player_y, "boss_x": ns.boss_x, "boss_y": ns.boss_y,
            "player_broken": ns.player_broken,
            "player_attacking": ns.player_attacking, "ult_cd": ns.ult_cd,
        },
        "events": result.events,
        "damage_to_player": result.damage_to_player,
    }


# 动作名 → 中文标签，供 UI / 日志使用
ACTION_LABELS_EXPORT = ACTION_LABELS


if __name__ == "__main__":
    # 最小可运行示例：模拟 Boss 面对一个残血破防玩家
    demo_state = {
        "player_hp": 30, "player_x": 30, "player_y": 50,
        "boss_x": 25, "boss_y": 50, "player_broken": True, "boss_resource": 100,
    }
    decision = decide_boss_action(demo_state)
    print("Boss 选择：", decision["action_label"])
    print("理由：", decision["reason"])
    print("各动作效用：", {k: round(v, 1) for k, v in decision["scores"].items()})
