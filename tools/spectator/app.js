"use strict";
const $ = id => document.getElementById(id);
const {names, demo, art} = JSON.parse($("boot").textContent);
$("boot").remove();
const local = location.protocol === "http:";
const fmt = new Intl.NumberFormat("en-US", {maximumFractionDigits:1});
const num = n => Number.isFinite(n) ? fmt.format(n) : "—";
const etaText = n => n===0 ? "Ready" : num(n)+(n===1?" turn":" turns");
const signed = n => (n>0?"+":"")+num(n);
const tone = n => n<0 ? "loss" : n>0 ? "gain" : "";
const esc = value => String(value??"").replace(/[<>&"']/g,c=>({"<":"&lt;",">":"&gt;","&":"&amp;",'"':"&quot;","'":"&#39;"}[c]));
const sum = (list,field) => list.reduce((s,x)=>s+(Number(x[field])||0),0);
const percent = (a,b) => b>0 ? 100*a/b : null;
const pct = (a,b) => b>0 ? num(percent(a,b))+"%" : "—";
const nameOf = (type,key) => key==null || key<0 ? "None" : (names[type]?.[key] || type+" "+key);
const url = (k,n) => art[k+"/"+n] || (local ? "/art/"+k+"/"+encodeURIComponent(n) : "");
const img = (k,n,w=22) => {
  const src = url(k,n);
  return src && n!=null && (k==="yield" || n>=0) ? '<img width="'+w+'" height="'+w+'" src="'+esc(src)+'" alt="">' : "";
};
document.addEventListener("error",e=>{if(e.target.tagName==="IMG")e.target.hidden=true},true);
const ico = (k,w=19)=>img("yield",k,w);
const svg = k => '<svg aria-hidden="true"><use href="#ico-'+k+'"/></svg>';
const civIcon = (p,w=38) => '<span class="sigil" style="--size:'+w+'px">'+img("civ",p.civ,w)+'</span>';
const civ = p => esc(nameOf("civ",p.civ));
const line = (a,b,color="var(--mint)")=>'<span class="track"><i style="background:'+color+';width:'+Math.max(0,Math.min(100,percent(a,b)||0))+'%"></i></span>';
const colors=["#65c9d7","#e5b662","#eb887c","#9d9cff","#84cd94","#ff9ac2","#c6cd7a","#9ac0ff","#f79962","#c496dc","#64d8ae","#c0b6a5"];
const color = p=>colors[p.id] || "hsl("+p.id*137%360+" 66% 72%)";
const slots = [["science","Science","science"],["count","Cities","city"],["gold","Treasury","gold"],["faith","Faith","faith"],["army","Military","strength"],["damage","Damage","damage"],["eta","Great people","greatperson"]];
const fields = {science:"Science per turn",techCount:"Technologies",prod:"Production per turn",pop:"Population",count:"Cities",gold:"Gold reserves",gpt:"Net gold per turn",spent:"Gold spent",faith:"Faith reserves",fpt:"Faith per turn",army:"Army value",soldiers:"Military units",damage:"Damage dealt",received:"Damage received",equivalent:"Damage in production",destroyed:"Production destroyed",losses:"Production lost",share:"Military share (%)",gpp:"Great Person points per turn"};
let data=demo, mode="demo", tab="overview", sort="science", ascending=false, seat=null, cursor=null;
let range=0, chart="science", muted=new Set(), journal="all";
let turns=[],rows=[],here,historyRows=[],byPlayer,visibleEvents=[],handle=null,tag="",lastFile="",watching=false;
const sourceName=()=>({demo:"Example match",server:"Local log",file:"Watching file",upload:"Uploaded log"})[mode];
document.querySelector(".mast").style.setProperty("--painting",'url("'+url("backdrop","notredame")+'")');
function metrics(p,events) {
  const cities=p.cities||[], units=p.units||[], techs=p.techs||[], people=p.greatPeople||[];
  const gp=people.filter(g=>g.turns!=null&&g.turns>=0).sort((a,b)=>a.turns-b.turns||b.rate-a.rate)[0];
  return {...p,civName:nameOf("civ",p.civ),cities,units,techs,people,gp,eta:gp?.turns??null,techCount:techs.length,pop:sum(cities,"population"),
    count:cities.length,prod:sum(cities,"production"),army:sum(units,"value"),soldiers:units.length,gpp:sum(people,"rate"),...events};
}
function tally() {return {damage:0,received:0,spent:0,faithSpent:0,destroyed:0,losses:0,equivalent:0,kills:0,lost:0}}
function credit(t,e,against=false) {
  if(against){t.received+=e.damage;if(e.kill){t.lost++;t.losses+=e.fullValue}}
  else if(e.event==="damage"){t.damage+=e.damage;t.equivalent+=e.value;if(e.kill){t.kills++;t.destroyed+=e.fullValue}}
  else if(e.event==="gold") t.spent+=e.amount;
  else if(e.event==="faith") t.faithSpent+=e.amount;
}
function indexMatch() {
  // Accumulate each transaction once, in turn order. The selected history
  // never includes events from future turns.
  const totals=new Map(), stats=id=>{if(!totals.has(id)) totals.set(id,tally());return totals.get(id)};
  const events=data.events.slice().sort((a,b)=>a.turn-b.turn);
  let pos=0;
  const invested={};
  turns=data.frames.map((f,i)=>{
    const end=i===data.frames.length-1 ? Infinity : f.turn;
    while(pos<events.length && events[pos].turn<=end){
      const e=events[pos++];credit(stats(e.player),e);
      if(e.event==="damage") credit(stats(e.target),e,true);
    }
    const players=f.players.map(p=>{
      const x=metrics(p,stats(p.id)), a=invested[x.id]??={m:0,o:0};
      a.m+=p.militaryProduction||0;a.o+=p.otherProduction||0;
      x.share=percent(a.m,a.m+a.o);return x;
    });
    return {turn:f.turn,players,initial:f.initial,events:pos};
  });
  visibleEvents=events;
}
function apply(payload,kind){
  if(!payload?.frames?.length) return;
  const change=mode!==kind || (data.frames.length && (payload.frames.at(-1).turn < data.frames[0].turn ||
      data.frames[0].players.some(p=>!payload.frames[0].players.some(q=>p.id===q.id&&p.civ===q.civ))));
  const containers=()=>[...document.querySelectorAll("#main .scroll, #main .activity, .roster")];
  const scrolls=change?[]:containers().map(el=>[el.scrollLeft,el.scrollTop]);
  if(change){cursor=null;seat=null;muted.clear()}
  mode=kind;data=payload;indexMatch();draw();
  containers().forEach((el,i)=>{ if(scrolls[i]) el.scrollTo(...scrolls[i]) });
}
function chooseTurn(idx){
  cursor=idx>=turns.length-1?null:turns[Math.max(0,idx)].turn;
  draw();
}
function draw(){
  if(!turns.length)return;
  const idx=cursor==null?turns.length-1:turns.findLastIndex(t=>t.turn<=cursor);
  here=turns[Math.max(idx,0)];
  if(idx<0)cursor=here.turn;
  if(cursor!=null&&cursor>here.turn&&idx===turns.length-1)cursor=null;
  rows=here.players;historyRows=turns.slice(0,Math.max(0,idx)+1);
  byPlayer=new Map(rows.map(p=>[p.id,p]));
  if(!byPlayer.has(seat)) seat=rows[0].id;
  const p=byPlayer.get(seat);
  document.querySelectorAll("nav button").forEach(b=>b.setAttribute("aria-current",b.dataset.tab===tab?"page":"false"));
  $("status").className=mode==="demo"?"demo":"";
  $("status").innerHTML='<i></i>'+({demo:"Demo",upload:"Snapshot",server:"Local log",file:"Watching"})[mode];
  $("turn").textContent="Turn "+here.turn;
  $("slider").max=turns.length-1;$("slider").value=Math.max(idx,0);
  $("slider").style.setProperty("--pct",100*Math.max(idx,0)/Math.max(turns.length-1,1)+"%");
  $("slider").setAttribute("aria-valuetext","Turn "+here.turn);
  $("start").textContent=turns[0].turn;$("finish").textContent=turns.at(-1).turn;
  $("prev").disabled=idx<=0;$("next").disabled=cursor==null;$("latest").disabled=cursor==null;
  const nextEvent=cursor==null?visibleEvents.at(-1)?.turn:null;
  const liveActivity=nextEvent>here.turn?" · T"+nextEvent+" activity":"";
  $("turn").title=here.initial?"Opening state":"Last completed turn";
  const caption='<span>'+rows.length+' civilizations</span><span>'+num(sum(rows,"count"))+' cities</span><span>'+num(sum(rows,"pop"))+' citizens</span>';
  $("identity").innerHTML=tab==="empire"?'<div class="profile">'+civIcon(p,65)+'<div><div class="kicker">'+esc(p.name)+'</div><h1>'+civ(p)+'</h1></div></div>':
   '<div class="kicker">Civilization V &nbsp; · &nbsp; Hextech Mayhem</div><h1>'+(tab==="overview"?"World standings":"Empire trends")+'</h1><div class="meta">'+caption+'</div>';
  const opened=[...document.querySelectorAll("details[open]")].map(el=>el.id);
  const active=document.activeElement?.id;
  $("main").innerHTML=tab==="overview"?overview():tab==="trends"?trends():empire(p);
  for(const id of opened) if(id&&$(id))$(id).open=true;
  if(active&&$(active)&&active!=="slider") $(active).focus({preventScroll:true});
  $("foot").textContent=(mode==="demo"?"Example match · Fictional data":sourceName()+" · "+new Date(data.updated*1000).toLocaleTimeString())+
   "   /   "+turns.length+" snapshots"+liveActivity+(here.initial?" · Opening state":"")+(data.skipped?" · "+data.skipped+" incomplete rows skipped":"");
  if($("graph")) attachChart();
}
const eventsNow=()=>visibleEvents.slice(0,here.events);
function allocations(p,windowSize=range){
  const since=windowSize?here.turn-windowSize+1:-Infinity;
  const values=historyRows.filter(t=>t.turn>=since).map(t=>t.players.find(x=>x.id===p.id)).filter(Boolean);
  return [sum(values,"militaryProduction"),sum(values,"otherProduction")];
}
function splitBar(m,o){
 const width=percent(m,m+o);
 return '<div class="splitbar '+(width===null?"empty":"")+'"><i style="width:'+(width||0)+'%"></i></div>';
}
function windowSwitch(){
 return '<div class="seg" aria-label="Production period">'+[[1,"Turn"],[10,"10 turns"],[0,"All"]].map(([n,s])=>'<button data-range="'+n+'" aria-pressed="'+(range===n)+'">'+s+'</button>').join("")+'</div>';
}
function overview(){
 const maxima=Object.fromEntries(slots.map(([k])=>[k,Math.max(1,...rows.map(p=>p[k]||0))]));
 const order=rows.slice().sort((a,b)=>a[sort]==null&&b[sort]==null?a.id-b.id:a[sort]==null?1:b[sort]==null?-1:
   (ascending?1:-1)*(typeof a[sort]==="string"?a[sort].localeCompare(b[sort]):a[sort]-b[sort])||a.id-b.id);
 const header=[["civName","Civilization",""],...slots].map(([k,title,icon])=>
  '<th scope="col" aria-sort="'+(sort===k?(ascending?"ascending":"descending"):"none")+'"><button data-sort="'+k+'" title="Sort by '+(fields[k]||title)+'">'+
  (icon?ico(icon,19):"")+title+'<em>'+(sort===k?(ascending?"▲":"▼"):"")+'</em></button></th>').join("");
 const table=order.map((p,idx)=>{
   const gp=p.gp;
   const cell=(key,main,detail,ink,bar=true)=>'<td><button data-player="'+p.id+'" data-section="'+key+'" class="metric" style="--ink:'+ink+'"><strong>'+main+
   '</strong><small>'+detail+'</small>'+(bar?line(p[key],maxima[key],"var(--ink)"):"")+'</button></td>';
   const research=p.research>=0?nameOf("tech",p.research):"No research";
   return '<tr class="'+(p.alive===false?"out":"")+'"><td><button class="who" data-player="'+p.id+'"><span class="rank">'+(idx+1)+'</span>'+civIcon(p,43)+
   '<span><b>'+civ(p)+'</b><small>'+esc(p.name)+(p.alive===false?" · Out":"")+'</small></span></button></td>'+
   cell("science",num(p.science)+'<sub> /t</sub>',img("tech",p.research,16)+esc(research),"var(--blue)")+
   cell("count",p.count+'<sub> · '+num(p.pop)+' pop.</sub>',ico("production",15)+num(p.prod)+" /t","var(--amber)")+
   cell("gold",num(p.gold),'<span class="'+tone(p.gpt)+'">'+signed(p.gpt)+' /t</span>',"var(--gold)")+
   cell("faith",num(p.faith),signed(p.fpt)+" /t","var(--lilac)")+
   cell("army",num(p.army)+' '+ico("production",15),p.units.length+" units","var(--mint)")+
   cell("damage",num(p.damage)+'<sub> HP</sub>',num(p.kills)+" "+(p.kills===1?"kill":"kills"),"var(--red)")+
   '<td><button class="gpmini" data-player="'+p.id+'" data-section="eta">'+(gp?img("unit",gp.type,34)+'<span><b>'+esc(nameOf("unit",gp.type).replace(/^Great /,""))+'</b><small>'+etaText(gp.turns)+'</small></span>':'<small>No forecast</small>')+svg("next")+'</button></td></tr>';
 }).join("");
 const blocks=rows.map(p=>[p,...allocations(p)]).sort((a,b)=>(percent(b[1],b[1]+b[2])||0)-(percent(a[1],a[1]+a[2])||0));
 return '<section class="card board"><div class="scroll"><table class="boardtable"><thead><tr>'+header+'</tr></thead><tbody>'+table+'</tbody></table></div></section>'+
 '<div class="pair"><section class="card pad"><div class="sectiontop"><h2>Production split</h2>'+windowSwitch()+'</div>'+
 '<div class="legend"><span>Military units</span><span>Other production</span></div><div class="splits">'+
 blocks.map(([p,m,o])=>'<button class="split" data-player="'+p.id+'" data-section="allocation">'+civIcon(p,24)+'<span>'+civ(p)+'</span>'+splitBar(m,o)+'<b>'+pct(m,m+o)+'</b></button>').join("")+
 '</div></section><section class="card pad"><div class="sectiontop"><h2>Recent activity</h2>'+journalSelect()+'</div>'+activity(eventsNow(),null,6)+'</section></div>';
}
function journalSelect(){
 return '<select id="journal" aria-label="Filter activity">'+[["all","All activity"],["gold","Gold"],["faith","Faith"],["damage","Combat"]].map(([v,t])=>'<option value="'+v+'" '+(journal===v?"selected":"")+'>'+t+'</option>').join("")+'</select>';
}
function what(e){
 if(e.kind==="plot")return "Land purchase";
 if(e.kind==="upgrade")return "Upgrade to "+esc(nameOf("unit",e.item));
 if(e.kind==="other"){
  const recipient=e.label==="Trade payment"?byPlayer.get(e.item):null;
  return esc(e.label||"Payment")+(recipient?" · "+civ(recipient):"");
 }
 return (e.label?esc(e.label)+" · ":"")+esc(nameOf(e.kind,e.item));
}
function activity(events,filter,limit=0){
 const selected=events.filter(e=>(!filter||filter(e))&&(!limit||journal==="all"||e.event===journal)).reverse();
 if(!selected.length)return '<div class="emptymsg">No matching activity in the recorded turns.</div>';
 return '<div class="activity">'+selected.slice(0,limit||undefined).map(e=>{
   const p=byPlayer.get(e.player),enemy=byPlayer.get(e.target),fight=e.event==="damage";
   const item=fight?(e.kill?"Destroyed ":"Hit ")+(enemy?civ(enemy)+" · ":"")+esc(nameOf("unit",e.unit)):what(e);
   const place=!fight&&p?p.cities.find(c=>c.id===e.city)?.name:"";
   return '<div><span class="turntag">T'+e.turn+'</span>'+(p?civIcon(p,25):"")+'<b>'+(p?civ(p):"")+'</b><span class="eventname">'+
   (fight?img("unit",e.unit,24):(["unit","building","project","upgrade"].includes(e.kind)?img(e.kind==="upgrade"?"unit":e.kind,e.item,24):""))+item+(place?" · "+esc(place):"")+
   '</span><strong class="'+(fight?"red":e.event)+'">'+num(fight?e.damage:e.amount)+" "+(fight?"HP":ico(e.event,16))+'</strong></div>';
 }).join("")+'</div>';
}

function empire(p){
 const [m,o]=allocations(p);
 const nav=rows.map(x=>'<button data-player="'+x.id+'" aria-pressed="'+(x.id===p.id)+'">'+civIcon(x,27)+civ(x)+'</button>').join("");
 const card=(id,key,title,value,body)=>'<section class="card pad" id="panel-'+id+'"><div class="sectiontop"><h2>'+ico(key,23)+title+'</h2><b>'+value+'</b></div>'+body+'</section>';
 const stat=(text,value)=>'<div><small>'+text+'</small><b>'+value+'</b></div>';
 const place=g=>esc(p.cities.find(c=>c.id===g.city)?.name||"");
 const r=p.research>=0;
 const gp=p.people.slice().sort((a,b)=>(a.turns??1e9)-(b.turns??1e9));
 const cityList=p.cities.map(c=>{
  const growth=c.surplus<0?"Starving":c.growthTurns>0?etaText(c.growthTurns):c.surplus>0?"Paused":"Stalled";
  const kind=c.kind,item=c.item;
  const remaining=c.cost>0&&c.production>0?Math.max(1,Math.ceil((c.cost-c.progress)/c.production)):null;
  return '<tr><td class="cityname">'+(c.capital?'<span class="gold" title="Capital">★</span> ':"")+esc(c.name)+'</td><td>'+num(c.population)+'</td>'+
   '<td class="'+tone(c.surplus)+'" title="'+num(c.food)+' gross food per turn">'+signed(c.surplus)+'</td><td title="'+num(c.foodStored)+' / '+num(c.foodNeeded)+' food"><span class="'+(c.surplus<0?"loss":"")+'">'+growth+'</span>'+line(c.foodStored,c.foodNeeded,c.surplus<0?"var(--red)":"var(--green)")+'</td>'+
   '<td>'+num(c.production)+'</td><td><div class="inline">'+(kind==="process"||kind==="specialist"?"":img(kind,item,29))+'<span>'+(item>=0?esc(nameOf(kind,item)):"Idle")+(c.cost>0?line(c.progress,c.cost,"var(--amber)"):"")+'</span></div></td>'+
   '<td title="'+num(c.progress)+' / '+num(c.cost)+' production">'+(remaining?remaining+"t":"—")+'</td></tr>';
 }).join("");
 const military=Object.values(p.units.reduce((all,u)=>{
   (all[u.type]??={id:u.type,list:[]}).list.push(u);return all;
 },{})).sort((a,b)=>b.list.length-a.list.length).map(({id,list})=>{
   const label=esc(nameOf("unit",id)), avg=k=>num(sum(list,k)/list.length);
   return '<details class="troop" id="units-'+p.id+'-'+Number(id)+'"><summary>'+img("unit",id,36)+'<span class="grow"><b>'+label+'</b> × '+list.length+
    '<small>Avg. '+ico("strength",14)+avg("strength")+(sum(list,"ranged")>0?" "+ico("ranged",14)+avg("ranged"):"")+' · '+pct(sum(list,"hp"),sum(list,"maxHp"))+' HP</small></span>'+
    '<b>'+num(sum(list,"value"))+' '+ico("production",16)+'</b></summary>'+
    list.map(u=>'<div class="unitrow"><span>#'+num(u.id)+'</span><span>'+num(u.hp)+' / '+num(u.maxHp)+' HP'+line(u.hp,u.maxHp,"var(--green)")+'</span><span>'+ico("strength",14)+num(u.strength)+' '+ico("ranged",14)+num(u.ranged)+'</span><b>'+num(u.value)+' '+ico("production",14)+'</b></div>').join("")+'</details>';
 }).join("");
 const mine=e=>e.player===p.id;
 const events=eventsNow(),wars=events.filter(e=>e.event==="damage"&&(mine(e)||e.target===p.id));
 const opponents=rows.filter(x=>x.id!==p.id).map(q=>{
  const dealt=tally();
  wars.forEach(e=>{if(mine(e)&&e.target===q.id)credit(dealt,e);else if(e.player===q.id)credit(dealt,e,true)});
  return dealt.damage||dealt.received?'<tr><td><div class="inline">'+civIcon(q,22)+civ(q)+'</div></td><td>'+num(dealt.damage)+'</td><td>'+num(dealt.received)+'</td><td>'+num(dealt.equivalent)+'</td><td>'+num(dealt.destroyed)+'</td><td>'+num(dealt.losses)+'</td></tr>':"";
 }).join("");
 const research=r?'<div class="inline current">'+img("tech",p.research,46)+'<span class="grow"><small>Researching</small><b>'+esc(nameOf("tech",p.research))+'</b>'+line(p.researchProgress,p.researchCost,"var(--blue)")+'</span><small>'+num(p.researchProgress)+' / '+num(p.researchCost)+'</small></div>':'<p class="emptymsg">No research selected</p>';
 const list=Object.groupBy?Object.groupBy(p.techs,id=>names.eras[id]||"Technologies"):p.techs.reduce((m,id)=>{(m[names.eras[id]||"Technologies"]??=[]).push(id);return m},{});
 return '<div class="roster">'+nav+'</div><div class="empgrid"><div class="stack">'+
 card("count","city","Cities",p.count+" cities · "+num(p.pop)+" citizens · "+num(p.prod)+" "+ico("production",17)+" /t",
  '<div class="scroll"><table class="compact cities"><thead><tr><th>City</th><th>Pop.</th><th>'+ico("food",15)+' Surplus</th><th>Growth</th><th>'+ico("production",16)+' /t</th><th>In production</th><th>ETA</th></tr></thead><tbody>'+cityList+'</tbody></table></div>')+
 card("allocation","production","Production split",windowSwitch(),
 '<div class="allocation"><span>Military units &nbsp; <b>'+num(m)+'</b></span><b>'+pct(m,m+o)+'</b><span>Other &nbsp; <b>'+num(o)+'</b></span></div>'+splitBar(m,o)+
 '<small>Applied production · '+(range===1?"Selected turn":range===10?"Last 10 turns":"Recorded game")+'</small>')+
 card("damage","damage","Warfare",num(p.damage)+" HP dealt",
 '<div class="stats">'+stat("HP received",num(p.received))+stat("Kills / lost",p.kills+" / "+p.lost)+stat("Damage equiv.",num(p.equivalent))+stat("Destroyed",num(p.destroyed))+stat("Trade ratio",p.losses?num(p.destroyed/p.losses)+"×":"—")+'</div>'+
 (opponents?'<div class="scroll"><table class="compact"><thead><tr><th>Opponent</th><th>Dealt</th><th>Taken</th><th title="Damage converted to production">Equiv.</th><th>Destroyed</th><th>Lost</th></tr></thead><tbody>'+opponents+'</tbody></table></div>':'<div class="emptymsg">No combat against major civilizations recorded.</div>')+
 '<details id="battle-log"><summary>Combat history</summary>'+activity(wars)+'</details>')+
 card("gold","gold","Treasury",num(p.gold)+' &nbsp; <span class="'+tone(p.gpt)+'">'+signed(p.gpt)+'/t</span>',
 '<div class="subhead">Gold spent <b>'+num(p.spent)+' '+ico("gold",16)+'</b></div>'+activity(events,e=>mine(e)&&e.event==="gold"))+
 card("faith","faith","Religion",num(p.faith)+" faith · "+signed(p.fpt)+"/t",
 '<div class="inline current">'+img("religion",p.religion>0?p.religion:0,32)+'<div><b>'+esc(p.religionName|| (p.religion>0?nameOf("religion",p.religion):"No founded religion"))+'</b><small>Pantheon · '+esc(nameOf("pantheon",p.pantheon))+' &nbsp; · &nbsp; '+num(p.prophets)+(p.prophets===1?" prophet":" prophets")+' generated</small></div></div>'+
 '<div class="beliefs">'+(p.beliefs||[]).filter(id=>id!==p.pantheon).map(id=>'<span>'+esc(nameOf("pantheon",id))+'</span>').join("")+'</div><div class="subhead">Faith spent <b>'+num(p.faithSpent)+' '+ico("faith",16)+'</b></div>'+activity(events,e=>mine(e)&&e.event==="faith"))+
 '</div><div class="stack">'+
 card("science","science","Science",num(p.science)+" /t",research+
 '<details id="tech-list"><summary>'+p.techs.length+' technologies owned</summary>'+
 Object.entries(list).map(([era,ids])=>'<h4>'+esc(era)+'</h4><div class="techs">'+ids.map(id=>'<span>'+img("tech",id,25)+esc(nameOf("tech",id))+'</span>').join("")+'</div>').join("")+'</details>')+
 card("eta","greatperson","Great people",num(p.gpp)+" GPP /t",gp.map(g=>'<div class="gprow">'+img("unit",g.type,35)+'<div class="grow"><b>'+esc(nameOf("unit",g.type))+'</b><small>'+place(g)+' · '+num(g.points)+' / '+num(g.threshold)+'</small>'+line(g.points,g.threshold,"var(--lilac)")+'</div><div><b>'+(g.turns==null?"Paused":etaText(g.turns))+'</b><small>'+signed(g.rate)+' /t</small></div></div>').join("")||'<div class="emptymsg">No active specialist progress.</div>')+
 card("army","strength","Military",p.soldiers+" units · "+num(p.army)+" "+ico("production",16),
 '<small>Expand for health, melee, ranged strength and cost.</small>'+(military||'<div class="emptymsg">No combat units</div>'))+
 '</div></div>';
}
function trends(){
 const series=rows.map(p=>({p,points:historyRows.map(t=>t.players.find(q=>q.id===p.id)?.[chart]??null)}));
 const shown=series.filter(s=>!muted.has(s.p.id));
 const vals=shown.flatMap(s=>s.points).filter(Number.isFinite);
 const high=Math.max(1,...vals), low=Math.min(0,...vals);
 const step=Math.max(1,Math.ceil((high-low)/5/Math.pow(10,Math.floor(Math.log10(high-low))-1)))*Math.pow(10,Math.floor(Math.log10(high-low))-1);
 const top=Math.ceil(high/step)*step,bot=Math.floor(low/step)*step;
 const X=i=>46+i*894/Math.max(historyRows.length-1,1), Y=v=>322-(v-bot)*300/(top-bot);
 let drawing="";
 for(let i=bot;i<=top+.001;i+=step)drawing+='<path d="M46 '+Y(i)+'H940" class="gridline"/><text x="39" y="'+(Y(i)+4)+'" text-anchor="end">'+num(i)+'</text>';
 const showEvery=Math.max(1,Math.ceil(historyRows.length/8));
 historyRows.forEach((t,i)=>{if(i%showEvery===0)drawing+='<text x="'+X(i)+'" y="349" text-anchor="middle">T'+t.turn+'</text>'});
 for(const s of shown){
  const d=s.points.map((v,i)=>Number.isFinite(v)?((i&&Number.isFinite(s.points[i-1]))?"L":"M")+X(i)+" "+Y(v):"").join(" ");
  const v=s.points.at(-1);
  drawing+='<path d="'+d+'" fill="none" stroke="'+color(s.p)+'" stroke-width="2.6" stroke-linejoin="round"/>'+(v!=null?'<circle cx="'+X(s.points.length-1)+'" cy="'+Y(v)+'" r="4" fill="'+color(s.p)+'"/>':"");
 }
 return '<section class="card pad charts"><div class="sectiontop"><h2>'+esc(fields[chart])+'</h2><select id="field" aria-label="Metric">'+Object.entries(fields).map(([k,t])=>'<option value="'+k+'" '+(chart===k?"selected":"")+'>'+t+'</option>').join("")+'</select></div>'+
 '<div class="chartgrid"><div><svg id="graph" role="img" aria-label="'+fields[chart]+' over '+historyRows.length+' turns" viewBox="0 0 960 365">'+drawing+'<path id="guide" stroke-dasharray="3 4" stroke="#e6d9bd" d=""/></svg><small>Move across the chart to compare turns. Select a civilization in the legend to toggle its line.</small></div>'+
 '<div class="chartlist"><div class="subhead"><span id="hoverturn">Turn '+here.turn+'</span><button data-showall>Show all</button></div>'+series.map(({p})=>'<button data-toggle="'+p.id+'" aria-pressed="'+!muted.has(p.id)+'"><i style="--key:'+color(p)+'"></i>'+civIcon(p,26)+civ(p)+'<b id="value-'+p.id+'">'+num(p[chart])+'</b></button>').join("")+'</div></div></section>';
}
function attachChart(){
 const graph=$("graph");
 function show(idx){
   const t=historyRows[idx<0?historyRows.length-1:idx],x=46+idx*894/Math.max(historyRows.length-1,1);
   $("guide").setAttribute("d",idx<0?"":"M"+x+" 23v299");$("hoverturn").textContent="Turn "+t.turn;
   for(const p of rows)$("value-"+p.id).textContent=num(t.players.find(q=>q.id===p.id)?.[chart]);
 }
 graph.onpointermove=e=>{
   const pos=new DOMPoint(e.clientX,e.clientY).matrixTransform(graph.getScreenCTM().inverse());
   show(Math.max(0,Math.min(historyRows.length-1, Math.round((pos.x-46)/894*(historyRows.length-1)))));
 };
 graph.onpointerleave=()=>show(-1);
}

function switchView(view,section){
  tab=view;draw();
  const panel=section?$("panel-"+section):null;
  if(panel){
    if(panel.getBoundingClientRect().bottom>innerHeight) panel.scrollIntoView({block:"start"});
    panel.classList.add("focus");
  } else window.scrollTo(0,0);
}
function message(text=""){
  $("notice").hidden=!text;$("notice").textContent=text;
}
function about(){
  $("sourceText").textContent=sourceName()+" · "+turns.length+" recorded turns."+(mode==="demo"?" This preview uses fictional data.":"")+
   (mode==="demo"&&local&&watching?" Waiting for the first local turn.":"");
  $("resume").hidden=!local||mode==="server";$("help").showModal();
}
document.addEventListener("click",e=>{
 const b=e.target.closest("button");if(!b||b.disabled)return;
 const d=b.dataset;
 if(d.tab)switchView(d.tab);
 else if(d.player!=null){seat=Number(d.player);switchView("empire",d.section)}
 else if(d.sort){ascending=sort===d.sort?!ascending:["civName","eta"].includes(d.sort);sort=d.sort;draw()}
 else if(d.range!=null){range=Number(d.range);draw()}
 else if(d.toggle!=null){const id=Number(d.toggle);if(muted.has(id))muted.delete(id);else if(muted.size<rows.length-1)muted.add(id);draw()}
 else if("showall" in d){muted.clear();draw()}
 else if("help" in d)about();
 else if("close" in d)$("help").close();
 else if("open" in d){$("help").close();openLog()}
 else if("example" in d){$("help").close();handle=null;watching=false;message();apply(demo,"demo")}
 else if(b.id==="resume"){$("help").close();handle=null;watching=true;tag="";poll()}
 else if(b.id==="prev")chooseTurn(Number($("slider").value)-1);
 else if(b.id==="next")chooseTurn(Number($("slider").value)+1);
 else if(b.id==="latest")chooseTurn(turns.length-1);
});
$("slider").oninput=e=>chooseTurn(Number(e.target.value));
document.addEventListener("change",e=>{
 if(e.target.id==="field"){chart=e.target.value;draw()}
 if(e.target.id==="journal"){journal=e.target.value;draw()}
});
document.addEventListener("keydown",e=>{
 if($("help").open||e.target.closest("select,input,textarea")||e.ctrlKey||e.altKey||e.metaKey)return;
 if(["ArrowLeft","ArrowRight"].includes(e.key)){
  chooseTurn(Number($("slider").value)+(e.key==="ArrowLeft"?-1:1));e.preventDefault();
 }
});
function readRows(text,state){
 let {frames,events,skipped,last}=state;
 for(const line of text.split("\n")){
  if(!line.trim())continue;
  let r;
  try{r=JSON.parse(line)}catch{skipped++;continue}
  if(!r||!Number.isInteger(r.turn)||r.turn<0){skipped++;continue}
  if(["damage","faith","gold"].includes(r.event)&&Number.isInteger(r.player)){events.push(r);continue}
  if(!Array.isArray(r.players)||!r.players.length||!r.players.every(p=>p&&Number.isInteger(p.id)&&Number.isInteger(p.civ))){skipped++;continue}
  if(last&&(r.initial||r.turn<last.turn)){
   const ids=x=>x.players.map(p=>p.id+"-"+p.civ).sort().join();
   if(!r.turn||ids(r)!==ids(last)){events=[];frames.clear()}
   else{for(const t of frames.keys())if(t>=r.turn)frames.delete(t);events=events.filter(e=>e.turn<r.turn)}
  }
  frames.set(r.turn,r);last=r;
 }
 Object.assign(state,{events,skipped,last});
}
// Tail only complete UTF-8 lines. Verify the previous boundary in case a save
// reload or external log rotation replaced the contents of the selected file.
let tail=null;
async function readFile(file,source){
 const sig=file.size+"-"+file.lastModified;
 if(sig===lastFile)return;
 let state=lastFile&&source&&tail;
 if(state && file.size>=state.offset){
   const previous=new Uint8Array(await file.slice(state.offset-state.check.length,state.offset).arrayBuffer());
   if(!state.check.every((v,i)=>v===previous[i])) state=null;
 } else state=null;
 state ||= {frames:new Map(),events:[],skipped:0,offset:0,check:[]};
 const bytes=new Uint8Array(await file.slice(state.offset).arrayBuffer());
 const length=source?bytes.lastIndexOf(10)+1:bytes.length;
 const end=state.offset+length;
 const check=new Uint8Array(await file.slice(Math.max(0,end-256),end).arrayBuffer());
 if(source&&handle!==source)return;
 readRows(new TextDecoder().decode(bytes.subarray(0,length)),state);
 Object.assign(state,{offset:end,check});
 tail=source?state:null;
 lastFile=sig;
 if(state.frames.size){
   message();apply({frames:[...state.frames.values()],events:state.events,skipped:state.skipped,updated:file.lastModified/1000},source?"file":"upload");
 }else message(source?"Waiting for the first complete CHMSpectator turn. The previous view is still displayed.":"No CHMSpectator turns found. Select a development game’s CHMSpectator.jsonl file.");
}
async function openLog(){
 if(!window.showOpenFilePicker){$("upload").click();return}
 try{
  const [file]=await showOpenFilePicker({id:"chm-observer",startIn:"documents",types:[{description:"CHM spectator log",accept:{"text/plain":[".jsonl",".log",".txt"]}}]});
  handle=file;watching=true;lastFile="";await poll();
 }catch(e){if(e.name!=="AbortError")$("upload").click()}
}
$("upload").onchange=async e=>{
 const file=e.target.files[0];if(!file)return;
 handle=null;watching=false;lastFile="";e.target.value="";
 try{await readFile(file,null)}catch{message("Could not read that file. Choose a CHMSpectator log.")}
};
let polling=false;
async function poll(){
 if(polling||!watching)return;
 polling=true;
 try{
  if(handle){const current=handle;await readFile(await current.getFile(),current);return}
  if(!local)return;
  const r=await fetch("/feed",{headers:tag?{"If-None-Match":tag}:{}});
  if(r.status===304)return;
  if(!r.ok)throw Error("feed");
  const payload=await r.json();if(handle||!watching)return;
  tag=r.headers.get("ETag")||"";
  if(payload.frames?.length){message();apply(payload,"server")}
  else if(mode==="server")message("Waiting for the next game. Showing the last recorded turn.");
  else message("Waiting for the first local CHMSpectator turn. "+(mode==="demo"?"Showing an example match.":"Showing the previous log."));
 }catch(e){tag="";lastFile="";message("Log unavailable. Retrying automatically. Use Open log if the file moved.")}
 finally{polling=false}
}
apply(demo,"demo");
watching=local;
if(local)poll();
setInterval(poll,1500);
