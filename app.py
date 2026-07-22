"""Boss 战斗决策 AI 演示器 —— Streamlit Web 界面 + Canvas 战场动画。

零 Key 可跑：全部决策来自 ai_engine.py 的效用 AI（纯算法），无需联网/模型。
玩法：左侧设定战况 → 点「Boss 行动」看它如何思考并行动；或「连续10回合」看战术演化。
右侧 Canvas 战场实时演出 Boss 走位 / 出招 / 玩家掉血，下方展示决策理由与效用打分。
"""

from __future__ import annotations

import json
import streamlit as st

from ai_engine import default_state, decide_and_act, simulate_battle
from engine import ACTION_LABELS


# --------------------------------------------------------------------------
# 状态 <-> dict 互转
# --------------------------------------------------------------------------

def state_to_dict(s) -> dict:
    return {
        "player_hp": s.player_hp, "boss_hp": s.boss_hp, "boss_resource": s.boss_resource,
        "player_x": s.player_x, "player_y": s.player_y, "boss_x": s.boss_x, "boss_y": s.boss_y,
        "player_broken": s.player_broken, "player_attacking": s.player_attacking, "ult_cd": s.ult_cd,
    }


def turn_to_dict(r) -> dict:
    return {
        "action": r.action, "action_label": r.action_label, "reason": r.reason,
        "scores": {k: round(v, 1) for k, v in r.scores.items()},
        "state_before": state_to_dict(r.state_before),
        "state_after": state_to_dict(r.state_after),
        "events": r.events, "damage": r.damage_to_player,
    }


# --------------------------------------------------------------------------
# Canvas 战场动画 HTML/JS 模板
# --------------------------------------------------------------------------

CANVAS_HTML = r"""
<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<style>
  body{margin:0;background:#0e1117;color:#e6edf3;font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;}
  #wrap{display:flex;gap:14px;padding:10px;box-sizing:border-box;}
  #stage{position:relative;}
  canvas{background:#0e1117;border:1px solid #1f2630;border-radius:8px;}
  #panel{flex:1;min-width:240px;}
  #reason{font-size:13px;line-height:1.5;background:#161b22;border:1px solid #1f2630;border-radius:8px;padding:10px;min-height:64px;}
  #scores{margin-top:10px;}
  .srow{display:flex;align-items:center;gap:6px;font-size:12px;margin:3px 0;}
  .sname{width:64px;color:#9aa7b3;}
  .sbar{height:12px;border-radius:6px;background:#21303f;flex:1;overflow:hidden;}
  .sfill{height:100%;background:#3fb950;border-radius:6px;}
  .sval{width:30px;text-align:right;color:#9aa7b3;}
  .top .sfill{background:#f0883e;}
  #bars{display:flex;gap:10px;margin-bottom:8px;}
  .bar{flex:1;}
  .blab{font-size:11px;color:#9aa7b3;}
  .btrack{height:10px;background:#21303f;border-radius:5px;overflow:hidden;margin-top:2px;}
  .bfill{height:100%;border-radius:5px;}
  .ph{flex:1;} .bh{flex:1;}
  .ph .bfill{background:#42a5f5;} .bh .bfill{background:#ef5350;}
</style>
</head>
<body>
<div id="wrap">
  <div id="stage"><canvas id="cv" width="380" height="300"></canvas></div>
  <div id="panel">
    <div id="bars">
      <div class="bar"><div class="blab">玩家 <span id="php">100</span></div><div class="btrack"><div class="bfill ph" id="ph" style="width:100%"></div></div></div>
      <div class="bar"><div class="blab">Boss <span id="bhp">100</span></div><div class="btrack"><div class="bfill bh" id="bh" style="width:100%"></div></div></div>
    </div>
    <div id="reason">点击「Boss 行动」或「连续10回合」开始演示。</div>
    <div id="scores"></div>
  </div>
</div>
<script>
const DATA = __DATA__;
const cv = document.getElementById('cv');
const ctx = cv.getContext('2d');
const W = 380, H = 300;
const map = (x,y)=>[x/100*W, y/100*H];
let cur = Object.assign({}, DATA.initial_state || {});
const turns = DATA.turns || [];
let turnIdx = 0;

function draw(p, bossFlash, playerFlash, shield){
  ctx.clearRect(0,0,W,H);
  ctx.fillStyle='#0e1117'; ctx.fillRect(0,0,W,H);
  ctx.strokeStyle='#1f2630'; ctx.lineWidth=1;
  for(let i=1;i<10;i++){ctx.beginPath();ctx.moveTo(i*W/10,0);ctx.lineTo(i*W/10,H);ctx.stroke();ctx.beginPath();ctx.moveTo(0,i*H/10);ctx.lineTo(W,i*H/10);ctx.stroke();}
  const [bx,by]=map(p.boss_x,p.boss_y);
  ctx.fillStyle = bossFlash ? '#ff8a80' : '#ef5350';
  ctx.beginPath();ctx.arc(bx,by,14,0,7);ctx.fill();
  ctx.fillStyle='#fff';ctx.font='11px sans-serif';ctx.textAlign='center';ctx.fillText('Boss',bx,by+28);
  const [px,py]=map(p.player_x,p.player_y);
  ctx.fillStyle = playerFlash ? '#ffd54f' : '#42a5f5';
  ctx.beginPath();ctx.arc(px,py,12,0,7);ctx.fill();
  ctx.fillStyle='#fff';ctx.fillText('玩家',px,py+24);
  if(shield){ctx.strokeStyle='#80deea';ctx.lineWidth=3;ctx.beginPath();ctx.arc(bx,by,20,0,7);ctx.stroke();ctx.lineWidth=1;}
}

function updateBars(p){
  document.getElementById('php').textContent = Math.round(p.player_hp);
  document.getElementById('bhp').textContent = Math.round(p.boss_hp);
  document.getElementById('ph').style.width = Math.max(0,p.player_hp) + '%';
  document.getElementById('bh').style.width = Math.max(0,p.boss_hp) + '%';
}

function drawScores(scores, best){
  const box = document.getElementById('scores');
  const entries = Object.entries(scores).sort((a,b)=>b[1]-a[1]);
  box.innerHTML = entries.map(([k,v])=>{
    const top = (k===best) ? ' top' : '';
    const label = {'combo':'连招','heavy_strike':'重击','ranged_barrage':'远程弹幕','reposition':'走位拉扯','guard':'防御架招','ultimate':'爆发大招'}[k]||k;
    return `<div class="srow${top}"><div class="sname">${label}</div><div class="sbar"><div class="sfill" style="width:${Math.min(100,v*10)}%"></div></div><div class="sval">${v.toFixed(1)}</div></div>`;
  }).join('');
}

function animateMove(from, to, done){
  let t=0;
  const [fx,fy]=from, [tx,ty]=to;
  const start={boss_x:cur.boss_x,boss_y:cur.boss_y};
  function frame(){
    t+=0.06; if(t>1)t=1;
    const e=1-Math.pow(1-t,2);
    cur.boss_x = start.boss_x+(tx-start.boss_x)*e;
    cur.boss_y = start.boss_y+(ty-start.boss_y)*e;
    draw(cur,false,false,false);
    if(t<1) requestAnimationFrame(frame); else done();
  }
  frame();
}

function animateAttack(e, done){
  const [fx,fy]=e.from, [tx,ty]=e.to;
  const [sx,sy]=map(fx,fy), [dx,dy]=map(tx,ty);
  let t=0;
  const dmg = e.damage||0;
  function frame(){
    t+=0.05; if(t>1)t=1;
    draw(cur,false,false,false);
    ctx.strokeStyle = e.style==='ultimate' ? '#ffd54f' : (e.style==='ranged' ? '#80deea' : '#ff7043');
    ctx.lineWidth = e.style==='ultimate'?4:2;
    ctx.globalAlpha = 1-t;
    ctx.beginPath();ctx.moveTo(sx,sy);ctx.lineTo(sx+(dx-sx)*Math.min(1,t*1.2), sy+(dy-sy)*Math.min(1,t*1.2));ctx.stroke();
    ctx.globalAlpha=1; ctx.lineWidth=1;
    // 命中闪红
    if(t>0.6){
      const [cx,cy]=map(cur.player_x,cur.player_y);
      ctx.fillStyle='rgba(255,213,79,0.7)';ctx.beginPath();ctx.arc(cx,cy,12,0,7);ctx.fill();
      ctx.fillStyle='#fff';ctx.font='bold 13px sans-serif';ctx.fillText('-'+Math.round(dmg), cx, cy-16);
    }
    if(t<1) requestAnimationFrame(frame); else done();
  }
  frame();
}

function animateGuard(done){
  let t=0;
  function frame(){
    t+=0.05; if(t>1)t=1;
    draw(cur,false,false,t<0.7);
    if(t<1) requestAnimationFrame(frame); else done();
  }
  frame();
}

function playTurn(i){
  const t = turns[i];
  document.getElementById('reason').textContent = (i+1)+'. 【'+t.action_label+'】'+t.reason;
  drawScores(t.scores, t.action);
  const ev = t.events||[];
  let k=0;
  function step(){
    if(k<ev.length){
      const e=ev[k++];
      if(e.type==='move') animateMove(e.from,e.to, step);
      else if(e.type==='attack') animateAttack(e, step);
      else if(e.type==='guard') animateGuard(step);
      else step();
    } else {
      cur = Object.assign({}, t.state_after);
      draw(cur,false,false,false);
      updateBars(cur);
      turnIdx++;
      if(turnIdx<turns.length) setTimeout(()=>playTurn(turnIdx), 650);
    }
  }
  step();
}

draw(cur||{boss_x:25,boss_y:50,player_x:75,player_y:50,player_hp:100,boss_hp:100},false,false,false);
updateBars(cur);
if(turns.length>0) setTimeout(()=>playTurn(0), 300);
</script>
</body>
</html>
"""


# --------------------------------------------------------------------------
# Streamlit 界面
# --------------------------------------------------------------------------

st.set_page_config(page_title="Boss 战斗决策 AI 演示器", layout="wide")
st.title("🧠 Boss 战斗决策 AI 演示器")
st.caption("效用 AI（Utility AI）：每个候选动作实时打分，Boss 选当前战况下最优解。"
           "纯算法、零 Key 可跑、决策完全可解释。引擎可给单机游戏直接集成。")

# 初始化 session state
if "state" not in st.session_state:
    st.session_state.state = default_state()
if "log" not in st.session_state:
    st.session_state.log = []
if "plan" not in st.session_state:
    st.session_state.plan = None

# 侧栏：战况控制
st.sidebar.title("⚔️ 战况设定")
s = st.session_state.state
player_hp = st.sidebar.slider("玩家血量", 0, 100, int(round(s.player_hp)))
boss_resource = st.sidebar.slider("Boss 怒气", 0, 100, int(round(s.boss_resource)))
band = st.sidebar.selectbox("玩家距离", ["近", "中", "远"], index=0)
player_broken = st.sidebar.checkbox("玩家破防", s.player_broken)
player_attacking = st.sidebar.checkbox("玩家正在攻击", s.player_attacking)

# 距离档 → Boss 坐标（相对玩家）
px, py = 75, 50
bx, by = {"近": (66, 50), "中": (48, 50), "远": (22, 50)}[band]
st.session_state.state.player_hp = player_hp
st.session_state.state.boss_resource = boss_resource
st.session_state.state.player_x = px
st.session_state.state.player_y = py
st.session_state.state.boss_x = bx
st.session_state.state.boss_y = by
st.session_state.state.player_broken = player_broken
st.session_state.state.player_attacking = player_attacking

c1, c2 = st.sidebar.columns(2)
if c1.button("🤖 Boss 行动", use_container_width=True, type="primary"):
    r = decide_and_act(st.session_state.state)
    st.session_state.state = r.state_after
    st.session_state.log.append(turn_to_dict(r))
    st.session_state.plan = {"initial_state": state_to_dict(r.state_before), "turns": [turn_to_dict(r)]}
    st.rerun()
if c2.button("🔁 连续10回合", use_container_width=True):
    results = simulate_battle(st.session_state.state, 10)
    if results:
        st.session_state.state = results[-1].state_after
        st.session_state.log.extend([turn_to_dict(x) for x in results])
        st.session_state.plan = {
            "initial_state": state_to_dict(results[0].state_before),
            "turns": [turn_to_dict(x) for x in results],
        }
    st.rerun()
if st.sidebar.button("♻️ 重置战况", use_container_width=True):
    st.session_state.state = default_state()
    st.session_state.log = []
    st.session_state.plan = None
    st.rerun()

st.sidebar.divider()
st.sidebar.caption("提示：把玩家血量调低 + 勾选破防，看 Boss 是否切连招；"
                   "怒气拉满看它是否开大招。这就是“决策自适应”。")

# 注入战场动画
payload = json.dumps(st.session_state.plan or
                     {"initial_state": state_to_dict(st.session_state.state), "turns": []},
                     ensure_ascii=False)
st.html(CANVAS_HTML.replace("__DATA__", payload), height=430)

# 决策日志
with st.expander("📜 决策日志（最近在前）", expanded=True):
    if not st.session_state.log:
        st.info("还没有行动，点左侧按钮开始。")
    for e in reversed(st.session_state.log[-12:]):
        txt = f"**【{e['action_label']}】** {e['reason']}"
        st.markdown(txt)
        if e["damage"]:
            st.caption(f"↳ 造成玩家伤害 {e['damage']:.0f}")
