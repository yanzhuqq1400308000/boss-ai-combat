# Boss 战斗决策 AI 演示器（boss-ai-combat）

> 给游戏里的怪物 / Boss 加上"会看情况出招"的智能：不写死脚本，而是用**效用 AI（Utility AI）**实时给每个候选动作打分，选当前战况下最优解。附带一个可演示的 Web 战场，Boss 会走位、连招、开大招，决策过程完全透明可解释。

纯 Python + Streamlit 实现，**零依赖第三方 AI 服务、零 Key 即可完整运行**。核心引擎 `engine.py` 可直接给单机游戏集成，网游团队也可参考算法移植到 C# / C++。

---

## ✨ 亮点（可直接写进简历）

- **效用 AI / 行为决策**：每个回合对 6 个候选动作（连招 / 重击 / 远程弹幕 / 走位拉扯 / 防御架招 / 爆发大招）按战况打分，取最高者——这是商业游戏主流的怪物 AI 思路。
- **决策可解释**：每次行动都返回"为什么选它"的文字理由 + 各动作效用分，前端可视化展示"思考过程"。
- **战场动画**：HTML5 Canvas 注入，Boss 走位 / 出招 / 玩家掉血实时演出，演示直观有冲击力。
- **可插拔引擎**：`engine.decide_boss_action(state)` 输入/输出都是纯 dict，单机游戏（Pygame / 自研引擎）一行调用即可接入。
- **零 Key 可跑**：不依赖任何大模型 API，离线演示稳定。
- 工程完整：Streamlit 界面、单步 / 连续模拟、模块化（决策 `ai_engine.py` 与展示 `app.py` 解耦）。

---

## 🎮 怎么跑

```bash
pip install -r requirements.txt
streamlit run app.py
```

打开后：左侧设定战况（玩家血量、距离、是否破防、Boss 怒气）→ 点 **「🤖 Boss 行动」** 看它思考并行动，或 **「🔁 连续10回合」** 看战术演化。右侧战场实时演出，下方显示决策理由与效用打分。

**试试这几个场景感受"智能"：**
- 玩家血量调低 + 勾选「破防」→ Boss 切「连招」打满伤害
- 距离选「远」→ Boss 用「远程弹幕」或先「走位拉近」
- Boss 怒气拉满 → 直接「爆发大招」收割
- 勾选「玩家正在攻击」→ Boss 转为「防御架招」减伤反打

---

## 🧩 怎么集成到你的游戏

核心只依赖 `engine.py`：

```python
from engine import decide_boss_action

state = {
    "player_hp": 30, "boss_hp": 100, "boss_resource": 100,
    "player_x": 30, "player_y": 50, "boss_x": 25, "boss_y": 50,
    "player_broken": True, "player_attacking": False, "ult_cd": 0,
}
decision = decide_boss_action(state)
print(decision["action_label"], decision["reason"])
# -> 爆发大招 / 怒气已满且无冷却，爆发大招效用最高(10.0)，直接开大收割。
```

把返回的 `action`（如 `"combo"` / `"ultimate"`）映射到你的游戏动作即可。网游团队可参考 `ai_engine.py` 的 `score_actions()` 打分思路移植到 C++ / C#。

---

## 📁 项目结构

```
boss-ai-combat/
├── ai_engine.py     # 效用 AI 核心：状态定义、打分、决策、回合模拟
├── engine.py        # 干净 API：decide_boss_action(state) -> dict（给游戏集成）
├── app.py           # Streamlit 界面 + Canvas 战场动画
├── requirements.txt
├── LICENSE
└── README.md
```

---

## 🛠 技术栈

- Python 3.13
- Streamlit（Web 界面 + `components.html` 注入 Canvas 动画）
- 纯算法效用 AI，无外部模型依赖

---

## 🔮 可扩展方向

- **大模型高级模式**：在 `score_actions` 之外接 LLM，让 Boss 临场编战术 / 嘲讽玩家（需 API Key）。
- **GOAP 目标规划**：让 Boss 自己规划"如何击杀玩家"的动作序列。
- **动态难度 DDA**：根据玩家胜率实时微调 Boss 属性。
- **行为树可视化**：把决策结构画成行为树节点图。

---

MIT License © 2026 yanzhu
