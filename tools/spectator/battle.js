"use strict";
let battleRange=0, battleSort="net", battleAscending=false, opponent=null, battleFilter="all";
const battleColumns=[
  ["civName","Civilization"], ["ratio","Loss ratio"], ["destroyed","Enemy production destroyed","production"],
  ["losses","Own production lost","production"], ["net","Net production"],
  ["kills","Kills / lost","strength"], ["damage","Damage dealt / taken","damage"], ["upgradeGold","Upgrade cost","gold"]
];
function exchange({destroyed,losses}){
  return losses>0?destroyed/losses:destroyed>0?Infinity:null;
}
function ratioText(stats){
  const n=exchange(stats);
  if(n==null)return "—";
  if(n===Infinity)return "∞";
  return n>0&&n<0.005?"<0.01×":n.toFixed(2)+"×";
}
const isBattle = e=>e.event==="damage" || e.event==="deficit";
const isUpgrade = e=>e.event==="gold" && e.kind==="upgrade" && e.amount>0;
const paidCount = p=>tr(p.upgrades===1?"{0} paid upgrade":"{0} paid upgrades",num(p.upgrades));
const goldSummary = p=>paidCount(p)+" · "+num(p.upgradeGold)+" "+ico("gold",16);

function battlePeriod(){
  // The latest log can already contain actions from the next open turn.
  // Use one end turn for everyone. A rewind never includes a future action.
  const end=Math.max(here.turn,visibleEvents[here.events-1]?.turn??0);
  const start=battleRange?Math.max(turns[0].turn,end-battleRange+1):turns[0].turn;
  const events=eventsNow().filter(e=>e.turn>=start && (isBattle(e) || isUpgrade(e)));
  const stats=new Map(rows.map(p=>[p.id,{...p,...tally()}]));
  for(const e of events){
    const player=stats.get(e.player), target=stats.get(e.target);
    if(!player)continue;
    if(e.event==="damage"){
      if(!target)continue;
      credit(target,e,true);
    }
    credit(player,e);
  }
  const players=[...stats.values()];
  for(const p of players){
    p.net=p.destroyed-p.losses;
    p.ratio=exchange(p);
  }
  return {start,end,events,stats,players};
}

function versus(id,events){
  const rivals=new Map();
  for(const e of events){
    if(e.event!=="damage" || (e.player!==id && e.target!==id))continue;
    const incoming=e.target===id, key=incoming?e.player:e.target, enemy=byPlayer.get(key);
    if(!enemy)continue;
    if(!rivals.has(key))rivals.set(key,{...enemy,...tally()});
    credit(rivals.get(key),e,incoming);
  }
  return [...rivals.values()].sort((a,b)=>b.destroyed+b.losses-a.destroyed-a.losses || b.damage-a.damage);
}

function battleTable(players){
  const ordered=players.slice().sort((a,b)=>{
    const x=a[battleSort], y=b[battleSort];
    if(x===y)return b.destroyed-a.destroyed || a.id-b.id;
    if(x==null)return 1;
    if(y==null)return -1;
    return (battleAscending?1:-1)*(typeof x==="string"?x.localeCompare(y,language):x-y);
  });
  const high=Math.max(1,...players.flatMap(p=>[p.destroyed,p.losses]));
  const heads=battleColumns.map(([key,text,symbol])=>{
    const current=key===battleSort;
    return '<th scope="col" aria-sort="'+(current?(battleAscending?"ascending":"descending"):"none")+'">'+
      '<button data-battle-sort="'+key+'" title="'+tr("Sort by {0}",tr(text))+'">'+(symbol?ico(symbol,16):"")+
      tr(text)+(current?'<em>'+(battleAscending?"▲":"▼")+'</em>':"")+'</button></th>';
  }).join("");
  const body=ordered.map((p,i)=>{
    const tag='<button class="who" data-combatant="'+p.id+'" aria-pressed="'+(seat===p.id)+'">'+
      '<span class="rank">'+(i+1)+'</span>'+civIcon(p,36)+'<span><b>'+civ(p)+'</b><small>'+playerName(p)+
      (p.alive?"":" · "+tr("Out"))+'</small></span></button>';
    const progress=(value,color)=>'<b>'+num(value)+'</b>'+line(value,high,color);
    const disbands=p.deficitLost?'<small class="deficit">'+tr("Incl. {0} from deficits",num(p.deficitLosses))+'</small>':"";
    const pair=(a,b)=>'<span>'+num(a)+' <sub>/</sub> '+num(b)+'</span>';
    return '<tr data-combat-row="'+p.id+'" class="'+(seat===p.id?"active":"")+'"><td>'+tag+'</td>'+
      '<td class="ratio '+tone(p.net)+'">'+ratioText(p)+'</td>'+
      '<td>'+progress(p.destroyed,"var(--mint)")+'</td><td>'+progress(p.losses,"var(--red)")+disbands+'</td>'+
      '<td class="'+tone(p.net)+'"><b>'+signed(p.net)+'</b></td>'+
      '<td>'+pair(p.kills,p.lost)+'</td><td>'+pair(p.damage,p.received)+'</td>'+
      '<td><button class="upgrade-link" data-upgrades="'+p.id+'"><b class="gold">'+num(p.upgradeGold)+
      '</b><small>'+paidCount(p)+'</small></button></td></tr>';
  }).join("");
  return '<div class="scroll"><table class="combat-table"><thead><tr>'+heads+'</tr></thead><tbody>'+body+'</tbody></table></div>';
}

function battleOpponents(p,rivals){
  if(!rivals.length)return '<div class="emptymsg">'+tr("No combat against major civilizations recorded.")+'</div>';
  const duel=q=>'<tr data-rival="'+(q.id===p.id?"all":q.id)+'" class="'+((q.id===p.id?opponent==null:opponent===q.id)?"active":"")+'">'+
    '<td><button data-enemy="'+(q.id===p.id?"all":q.id)+'">'+(q.id===p.id?tr("Total"):civIcon(q,23)+civ(q))+'</button></td>'+
    '<td class="'+tone(q.destroyed-q.losses)+'">'+ratioText(q)+'</td><td>'+num(q.destroyed)+'</td><td>'+num(q.losses)+'</td>'+
    '<td>'+num(q.kills)+' / '+num(q.lost)+'</td><td>'+num(q.damage)+' / '+num(q.received)+'</td></tr>';
  return '<div class="scroll"><table class="compact rivals"><thead><tr>'+
    ["Opponent","Loss ratio","Destroyed","Lost","Kills / lost","Damage dealt / taken"].map(t=>'<th>'+tr(t)+'</th>').join("")+
    '</tr></thead><tbody>'+duel(p)+rivals.map(duel).join("")+'</tbody></table></div>';
}

function battleHistory(p,events){
  const upgrades=battleFilter==="upgrade";
  const feed=events.filter(e=>{
    if(upgrades)return isUpgrade(e)&&e.player===p.id;
    if(e.event==="deficit")return opponent==null && e.player===p.id;
    if(battleFilter==="deficit" || e.event!=="damage" || (battleFilter==="kills"&&!e.kill))return false;
    if(e.player!==p.id && e.target!==p.id)return false;
    return opponent==null || e.player===opponent || e.target===opponent;
  }).reverse();
  if(!feed.length)return '<div class="emptymsg">'+tr("No matching activity in the recorded turns.")+'</div>';
  const history=feed.map(e=>{
    const deficit=e.event==="deficit", incoming=deficit||e.target===p.id;
    const other=byPlayer.get(incoming?e.player:e.target);
    const unit=upgrades?e.item:e.unit;
    const icon=img("unit",unit,33);
    const name=esc(nameOf("unit",unit));
    const verb=deficit?"Disbanded":e.kill?(incoming?"Unit lost":"Enemy killed"):(incoming?"Hit taken":"Hit dealt");
    const title=upgrades?what(e):'<span class="'+(incoming?"loss":"gain")+'">'+tr(verb)+'</span> · '+name;
    const label=deficit?tr("Treasury deficit"):upgrades?tr("Upgrade cost"):(other?civIcon(other,18)+civ(other):"");
    const delta=upgrades?num(e.amount)+" "+ico("gold",16):(deficit||e.kill)?signed((incoming?-1:1)*e.fullValue)+" "+ico("production",16):"";
    return '<div><span class="turntag">'+shortTurn(e.turn)+'</span><span>'+icon+'</span>'+
      '<div><b>'+title+'</b><small class="inline">'+label+'</small></div>'+
      '<span class="hit-value">'+(e.damage?num(e.damage)+" "+damageUnit():"")+'</span>'+
      '<b class="'+(upgrades?"gold":incoming?"loss":"gain")+'">'+delta+'</b></div>';
  }).join("");
  return '<div class="battle-log">'+history+'</div>';
}

function combat(period){
  const {players,events,start,end,stats}=period;
  const p=stats.get(seat), rivals=versus(seat,events);
  if(!rivals.some(q=>q.id===opponent))opponent=null;
  const focus=rivals.find(q=>q.id===opponent)||p;
  if(battleFilter==="deficit"&&!p.deficitLost)battleFilter="all";
  const formula=tr("Loss ratio = enemy production destroyed ÷ own production lost");
  const caption=start===end?turnText(end):tr("Turns {0}–{1}",start,end);
  const ranges=[[1,"Turn"],[10,"10 turns"],[0,"All"]].map(([value,label])=>
    '<button data-period="'+value+'" aria-pressed="'+(battleRange===value)+'">'+tr(label)+'</button>').join("");
  const filters=[["all","All hits"],["kills","Kills & losses"],["upgrade","Upgrades"]].map(([value,label])=>
    '<button data-battle-filter="'+value+'" aria-pressed="'+(battleFilter===value)+'">'+tr(label)+'</button>').join("");
  return '<section class="card combat-board"><div class="battle-tools"><span>'+ico("damage",21)+formula+'</span>'+
    '<div class="inline"><small>'+caption+'</small><div class="seg">'+ranges+'</div></div></div>'+
    battleTable(players)+'<div class="combat-note">'+tr("Only destroyed units count toward enemy production destroyed. Own losses include forced disbands due to a treasury deficit.")+'</div></section>'+
    '<div class="pair battles" id="matchups"><section class="card pad"><div class="sectiontop"><h2>'+civIcon(p,33)+civ(p)+' · '+tr("Opponents")+
    '</h2><button class="text-link" data-player="'+p.id+'">'+tr("Empire")+svg("next")+'</button></div>'+
    battleOpponents(p,rivals)+'<div class="battle-sums">'+
    '<button class="text-link deficit-link" data-deficit aria-pressed="'+(battleFilter==="deficit")+'" '+(p.deficitLost?"":"disabled")+'>'+
    tr("Disbanded for deficit ({0})",num(p.deficitLost))+' · '+num(p.deficitLosses)+' '+ico("production",16)+'</button>'+
    '<button class="text-link" data-upgrades="'+p.id+'">'+goldSummary(p)+'</button></div></section>'+
    '<section class="card pad"><div class="sectiontop"><h2>'+(battleFilter==="upgrade"?tr("Upgrade history"):tr(battleFilter==="deficit"?"Forced disbands":"Combat history"))+'</h2>'+
    '<div class="seg">'+filters+'</div></div><div class="subhead">'+(battleFilter==="upgrade"?tr("Paid by {0}",civ(p)):
    civ(p)+" · "+(battleFilter==="deficit"?tr("Treasury deficit"):opponent==null?tr("Total"):tr("vs {0}",civ(focus))))+
    '<b>'+(battleFilter==="upgrade"?num(p.upgradeGold)+" "+ico("gold",16):battleFilter==="deficit"?signed(-p.deficitLosses)+" "+ico("production",16):tr("Net production")+" "+signed(focus.destroyed-focus.losses))+'</b></div>'+
    battleHistory(p,events)+'</section></div>';
}

function handleCombatClick(target){
  const button=target.closest("button"), d=button?.dataset||{};
  const row=target.closest("[data-combat-row]"), rival=target.closest("[data-rival]");
  if(d.battleSort!=null){
    battleAscending=battleSort===d.battleSort?!battleAscending:d.battleSort==="civName";
    battleSort=d.battleSort;
  }else if(d.period!=null)battleRange=Number(d.period);
  else if(d.battleFilter!=null){
    battleFilter=d.battleFilter;
    if(battleFilter==="upgrade")opponent=null;
  }else if(row){
    seat=Number(row.dataset.combatRow);opponent=null;
    battleFilter=d.upgrades!=null?"upgrade":"all";
  }else if(rival){
    opponent=rival.dataset.rival==="all"?null:Number(rival.dataset.rival);
    if(battleFilter==="upgrade"||battleFilter==="deficit")battleFilter="all";
  }else if(d.deficit!=null){
    battleFilter=battleFilter==="deficit"?"all":"deficit";opponent=null;
  }else if(d.upgrades!=null){
    battleFilter="upgrade";opponent=null;
  }else return false;
  draw();
  if(row)$("matchups").scrollIntoView({block:"nearest"});
  return true;
}
