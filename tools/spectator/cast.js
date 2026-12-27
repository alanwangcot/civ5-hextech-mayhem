// Local browser camera. All controls act on this view and its local timeline.
// Automatic shots are supplied by the same Lua director as the in-game HUD.
window.CHMCast = function CHMCast(api) {
  const t = (cn,en) => api.zh ? cn : en;
  const esc = value => String(value ?? "").replace(/[<>&"']/g, c =>
    ({"<":"&lt;",">":"&gt;","&":"&amp;",'"':"&quot;","'":"&#39;"}[c]));
  const fmt = new Intl.NumberFormat(api.zh ? "zh-CN" : "en", {maximumFractionDigits:1});
  const num = n => Number.isFinite(n) ? fmt.format(n) : "—";
  const signed = n => (n>0?"+":"")+num(n);
  const short = n => !Number.isFinite(n) ? "—" : Math.abs(n)>=10000 ? num(n/1000)+"k" : num(Math.round(n));
  const turnName = n => t("第 "+num(n)+" 回合","Turn "+num(n));
  const title = (kind,id) => esc(api.name(kind,id));
  const sum = (list,key) => list.reduce((total,p)=>total+(p[key]||0),0);
  const image = (kind,id,cls="") => {
    if (id==null || id<0) return "";
    const src=api.art(kind,id);
    return src ? `<img draggable="false" class="${cls}" alt="" src="${esc(src)}">` : "";
  };
  const icon = kind => image("yield",kind,"cx-icon");
  const portrait = p => p ? image("civ",p.civ,"cx-badge") : "";
  const civName = p => !p ? "—" : p.minor ? esc(p.name) : title("civ",p.civ);
  const team = [t("西队","West"),t("东队","East")];
  const topics = t(["科技","城市","经济","信仰","军力","战损","伟人","海克斯"],
                   ["Science","Cities","Gold","Faith","Army","Combat","People","Augments"]);
  const shotLabels={
    settler:t("移民","Settler"),scout:t("探索","Exploration"),battle:t("交战前线","Front line"),
    siege:t("城市受袭","Siege"),capture:t("城市易主","Capture"),city:t("城市","City"),
    wonder:t("奇观落成","Wonder"),natural:t("自然奇观","Natural wonder"),border:t("发现边境","Border")
  };
  const diplomatic = {
    war:t("宣战","War declared"),peace:t("签订和平条约","Peace treaty"),
    friendship:t("友好宣言","Declaration of friendship"),denounce:t("公开谴责","Denouncement"),
    pact:t("共同防御条约","Defensive pact"),research:t("研究协定","Research agreement")
  };
  const plane = document.createElement("section");
  plane.id="chm-cast";
  plane.lang=t("zh-CN","en");
  const followTitle=t("自动导播","Auto camera");
  const button=(action,label,hint="",extra="")=>
    `<button type="button" data-cx="${action}" ${hint?`title="${esc(hint)}"`:""} ${extra}>${label}</button>`;
  const tools=[
    ["city",t("定位城市","Cities"),"C"],["front",t("前线","Front"),"Space / Shift + Space"],
    ["follow",followTitle,"A"],["yields",t("产出","Yields"),"Y"],
    ["resources",t("资源","Resources"),"U"],["clean",t("清屏","Hide UI"),"Backspace"]
  ];
  plane.innerHTML=`
    <canvas class="cx-map" aria-label="${t("观战地图","Spectator map")}"></canvas>
    <div class="cx-hud">
      <div class="cx-leftbar cx-glass">
        ${button("exit","‹ "+t("返回数据面板","Dashboard"),"Esc")}
        ${button("full",t("全屏","Fullscreen"),"F")}
      </div>
      <div class="cx-score cx-glass"></div>
      <div class="cx-snapshot cx-glass" hidden>${t("回合快照","Turn snapshot")}</div>
      <div class="cx-history cx-glass">
        ${button("prev","‹",t("上一回合","Previous turn")+"  [")}
        <input type="range" min="0" max="0" value="0" aria-label="${t("回看回合","Review turn")}">
        ${button("next","›",t("下一回合","Next turn")+"  ]")}
        ${button("live","",t("回到最新回合","Follow latest turn"))}
      </div>
      <div class="cx-rail cx-west"></div><div class="cx-rail cx-east"></div>
      <div class="cx-teamedit cx-glass" hidden>
        <span>${t("选择文明即可换边","Select a civilization to move it")}</span>
        ${button("reset",t("重置","Reset"))}${button("edit",t("完成","Done"))}
      </div>
      <div class="cx-deck cx-glass">
        <div class="cx-tabs">
          ${topics.map((label,i)=>button("topic",label,label+"  "+(i+1),`data-pos="${i}"`)).join("")}
          ${button("rotate","","R")}
        </div>
        <div class="cx-metrics"></div>
        <div class="cx-tools">
          ${tools.map(([id,label,hint])=>button(id,label,hint)).join("")}
          ${button("minus","−",t("缩小","Zoom out"))}${button("plus","+",t("放大","Zoom in"))}
        </div>
      </div>
      <div class="cx-inset cx-glass"><canvas aria-label="${t("小地图","Minimap")}"></canvas></div>
      <div class="cx-news" aria-live="polite"></div>
      <section class="cx-cities cx-glass" hidden>
        <div class="cx-strip"><strong>${t("定位城市","Find a city")}</strong>
          <select aria-label="${t("按文明筛选","Filter by civilization")}"></select>
          ${button("city","×",t("关闭","Close")+"  Esc")}</div>
        <div class="cx-citylist"></div>
      </section>
    </div>
    ${button("restore",t("恢复界面","Show UI"),"Backspace / Esc","hidden")}
  `;
  document.body.appendChild(plane);
  plane.tabIndex=-1;
  plane.focus({preventScroll:true});
  const el=sel=>plane.querySelector(sel), control=id=>el(`[data-cx="${id}"]`);
  const hud=el(".cx-hud"), mini=el(".cx-inset canvas"), timeline=el(".cx-history input");
  const cityPanel=el(".cx-cities"), cityFilter=el(".cx-cities select"), news=el(".cx-news");
  const rails=[el(".cx-west"),el(".cx-east")];
  function paint(node,html) {
    if (node.cxHTML!==html) { node.innerHTML=html; node.cxHTML=html; }
  }
  function toggle(id,on) {
    control(id).setAttribute("aria-pressed",String(on));
  }
  let world, groups, people, sides, roster="", duplicates, hasStats;
  let auto=true, edit=false, rotate=true, topic=0, deadline=performance.now()+10000;
  let lastShot, fronts=[], frontIndex=0, yields=false, resources=true, empty=false;
  const overrides=new Map();
  const map=window.CHMWorldMap(el(".cx-map"),mini,{...api,manual:()=>setAuto(false)});
  const bind=new AbortController();
  const watch=(target,event,fn,capture=false)=>target.addEventListener(event,fn,{signal:bind.signal,capture});
  const opponent=(a,b)=>a.vs.get(b.id)||0;
  const ratio=(a,b)=>b>0?a/b:a>0?Infinity:null;
  function displayRatio(n) {
    return n===Infinity?"∞":n==null?"—":n>0&&n<.005?"&lt;0.01×":n.toFixed(2)+"×";
  }
  const identify = p => civName(p)+(duplicates.has(p.civ)?" · "+esc(p.name):"");
  function teamTotals(rows) {
    const onMap=rows.filter(p=>p.alive!==false);
    const stats={};
    for(const key of ["science","gold","gpt","faith","fpt","unitsCount","citiesCount","population","production","army"])
      stats[key]=sum(onMap,key);
    for(const key of ["kills","destroyed","losses","upgrade"])
      stats[key]=sum(rows,key);
    stats.trade=ratio(stats.destroyed,stats.losses);
    const spent=sum(rows,"militaryProduction"), total=spent+sum(rows,"otherProduction");
    stats.share=total>0?100*spent/total:null;
    stats.mean=onMap.length?sum(onMap,"known")/onMap.length:null;
    stats.most=onMap.length?Math.max(...onMap.map(p=>p.known)):null;
    if(!hasStats)for(const key of ["kills","trade","destroyed","losses","upgrade","army","production","science","mean","most","gold","gpt","faith","fpt"])stats[key]=null;
    return stats;
  }
  function classify() {
    const majors=world.players.filter(p=>!p.minor);
    const key=majors.map(p=>p.id+"."+p.civ+"."+p.name).sort().join("|");
    if(key!==roster) { overrides.clear(); roster=key; edit=false; cityFilter.value=""; }
    duplicates=new Set(majors.filter((p,i)=>majors.some((q,k)=>k<i&&q.civ===p.civ)).map(p=>p.civ));
    people=new Map(world.players.map(p=>[p.id,p]));
    hasStats=majors.every(p=>Array.isArray(p.techs));
    const missing=majors.filter(p=>!Number.isFinite(p.capitalX)||p.capitalX<0);
    groups=null;
    if (!majors.length || missing.length) return missing;
    const sorted=majors.slice().sort((a,b)=>a.capitalX-b.capitalX||a.id-b.id);
    groups=[[],[]];
    const split=Math.ceil(sorted.length/2);
    for(const [i,p] of sorted.entries()){
      const cities=world.cities.filter(c=>c.owner===p.id);
      const seat={...p,known:p.techs?.length,citiesCount:cities.length,population:sum(cities,"population"),
        production:p.cities&&sum(p.cities,"production"),food:p.cities&&sum(p.cities,"food"),
        army:p.units&&sum(p.units,"value"),unitsCount:world.units.filter(u=>u.owner===p.id&&!u.civilian).length,
        vs:new Map(),kills:0,destroyed:0,losses:0,upgrade:0};
      people.set(p.id,seat);
      groups[overrides.get(p.id)??(i<split?0:1)].push(seat);
    }
    // A wound has no hammer value. Deficit disbands count for the owner
    // but never add to another civilization's destroyed production.
    for(const e of world.events||[]) {
      const a=people.get(e.player);
      if(!a || a.minor) continue;
      if(e.event==="damage"&&e.kill){
        const b=people.get(e.target);
        if(!b||b.minor) continue;
        a.kills++; a.destroyed+=e.fullValue; b.losses+=e.fullValue;
        a.vs.set(b.id, opponent(a,b)+e.fullValue);
      } else if(e.event==="deficit") a.losses+=e.fullValue;
      else if(e.event==="gold"&&e.kind==="upgrade") a.upgrade+=e.amount;
    }
    sides=groups.map(teamTotals);
    return missing;
  }
  const policies={
    TRADITION:t("传统","Trad."),LIBERTY:t("自主","Lib."),HONOR:t("荣誉","Honor"),PIETY:t("虔信","Piety"),
    PATRONAGE:t("赞助","Patr."),AESTHETICS:t("美学","Arts"),COMMERCE:t("商业","Comm."),
    EXPLORATION:t("探索","Expl."),RATIONALISM:t("理性","Rat."),FREEDOM:t("自由","Free."),
    ORDER:t("秩序","Order"),AUTOCRACY:t("独裁","Auto.")
  };
  const ages=[
    ["SCIENTIST",t("科学家","Scientist")],["ENGINEER",t("工程师","Engineer")],
    ["MERCHANT",t("商人","Merchant")],["WRITER",t("作家","Writer")],
    ["ARTIST",t("艺术家","Artist")],["MUSICIAN",t("音乐家","Musician")],
    ["PROPHET",t("先知","Prophet")],["GREAT_GENERAL",t("将军","General")],
    ["GREAT_ADMIRAL",t("海军上将","Admiral")]
  ];
  function meter(label,kind,n,rate,extra=""){
    const v=rate?signed(n):short(n);
    return `<span title="${label}  ${num(n)}" class="${extra}">${kind?icon(kind):""}${v}</span>`;
  }
  function playerCard(p) {
    const policy=(p.policies||[]).slice(0,6).map(item=>{
      const key=api.type("branch",item.id)?.replace(/^POLICY_BRANCH_/,"");
      return `<span title="${title("branch",item.id)}">${policies[key]||title("branch",item.id)} <b>${num(item.count)}</b></span>`;
    }).join("");
    const wonders=(p.wonders||[]).map(id=>title("building",id)).join(" · ");
    const city = `<span title="${t("城市","Cities")}">${icon("city")}${num(p.citiesCount)}</span>`;
    const stats=[
      [meter(t("人口","Population"),"population",p.population),meter(t("每回合总粮食","Food per turn"),"food",p.food,false,"cx-green")],
      [`<span>${t("科技","Tech")} ${num(p.known)}</span>`,meter(t("每回合科技","Science per turn"),"science",p.science,false,"cx-sci")],
      [meter(t("国库","Treasury"),"gold",p.gold),meter(t("每回合净收入","Net gold per turn"),null,p.gpt,true,p.gpt<0?"cx-loss":"cx-gold")],
      [meter(t("每回合产能","Production per turn"),"production",p.production),meter(t("军队产能","Army value"),"strength",p.army)],
      [meter(t("累计文化","Lifetime culture"),"culture",p.culture),meter(t("每回合文化","Culture per turn"),null,p.cpt,true,"cx-culture")],
      [meter(t("信仰","Faith"),"faith",p.faith),meter(t("每回合信仰","Faith per turn"),null,p.fpt,true)]
    ];
    const era=p.goldenTurns>0?t("剩 "+p.goldenTurns+" 回合",p.goldenTurns+" turns left"):
      num(p.goldenProgress)+"/"+num(p.goldenThreshold);
    const allies=(p.allies||[]).map(esc).join(" · ");
    const action=edit?t("换边","Move to other side"):t("定位首都","Find capital");
    return `<button type="button" class="cx-player ${p.alive===false?"cx-dead":""}" data-cx="empire" data-id="${esc(p.id)}" aria-label="${civName(p)} · ${action}">
      <span class="cx-info">
        ${portrait(p)}
        <span class="cx-id" title="${civName(p)} · ${esc(p.name)}"><b>${civName(p)}</b><small>${esc(p.name)}</small></span>
        ${edit?`<strong>${t("换边 ⇄","Move ⇄")}</strong>`:p.alive===false?`<small>${t("已淘汰","Eliminated")}</small>`:`
          ${p.tourism>0?`<span title="${t("基础旅游业绩","Base tourism")}">${t("游","T")} ${num(p.tourism)}</span>`:""}
          ${city}${meter(t("净幸福度","Happiness"),"happiness",p.happiness,true,p.happiness<0?"cx-loss":"cx-green")}`}
      </span>
      ${p.alive===false?"":`<span class="cx-values">${stats.map(pair=>`<span>${pair.join("")}</span>`).join("")}</span>`}
      ${p.goldenAges==null?"":`<span class="cx-policy cx-era">
        <span title="${t("开局或读档后拾取","Collected since start or load")}">${t("遗迹","Ruins")} <b>${num(p.ruins)}</b></span>
        <span>${t("黄金时代","Golden ages")} <b>${num(p.goldenAges)}</b> · ${era}</span>
      </span><span class="cx-built cx-allies" title="${allies}"><b>${t("同盟城邦","Allies")} ${p.allies.length}</b><span>${allies}</span></span>`}
      ${policy?`<span class="cx-policy">${policy}</span>`:""}
      ${wonders?`<span class="cx-built" title="${wonders}"><b>${t("奇观","Built")}</b><span>${wonders}</span></span>`:""}
    </button>`;
  }
  function shotCaption(){
    const shot=world.shot;
    if(!auto)return t("手动镜头","Manual camera");
    if(!shot)return followTitle;
    const owner=civName(people.get(shot.owner));
    if(shot.reason==="natural")return owner+" · "+title("feature",shot.item);
    if(shot.reason==="wonder")return shotLabels.wonder+" · "+title("building",shot.item);
    if(shot.reason==="border")return owner+" · "+t("发现边境","Border");
    return (shotLabels[shot.reason]||followTitle)+" · "+owner;
  }
  function score() {
    const caption=shotCaption();
    const center=`<div class="cx-clock"><b>${turnName(world.turn)}</b><small title="${caption}">${caption}</small></div>`;
    if(!groups){
      const pending=world.players.filter(p=>!p.minor&&(!Number.isFinite(p.capitalX)||p.capitalX<0)).map(civName).join(" · ");
      paint(el(".cx-score"),center+`<div class="cx-waiting">${t("等待建立首都","Awaiting capitals")}<small>${pending}</small></div>`);
      return;
    }
    const points=i=>`<div class="cx-points cx-${i}">
      <strong>${team[i]}</strong>
      ${meter(t("军队产能","Army value"),"strength",sides[i].army)}
      ${meter(t("击杀","Kills"),"damage",sides[i].kills)}
      <span title="${t("战损比","Loss ratio")}">${displayRatio(sides[i].trade)}</span></div>`;
    paint(el(".cx-score"),points(0)+center+points(1));
  }
  function cards(){
    el(".cx-teamedit").hidden=!edit || !groups;
    for(const [i,node] of rails.entries()){
      node.hidden=!groups;
      if(!groups)continue;
      paint(node,`<div class="cx-strip"><strong>${team[i]} <small>${groups[i].length}</small></strong>
        ${button("edit",edit?t("完成","Done"):t("换边 ⇄","Move ⇄"))}</div>`+groups[i].map(playerCard).join(""));
    }
    score();
  }
  const comparisons = {
    0:[["science",t("每回合科技","Science / turn"),"science"],["mean",t("平均科技数","Avg. techs")],["most",t("最高科技数","Most techs")]],
    1:[["citiesCount",t("城市数","Cities"),"city"],["population",t("总人口","Population"),"population"],["production",t("每回合产能","Output / turn"),"production"]],
    2:[["gold",t("国库","Treasury"),"gold"],["gpt",t("每回合净收入","Gold / turn")],["upgrade",t("升级花费","Upgrades")]],
    4:[["army",t("军队产能","Army value"),"strength"],["unitsCount",t("军事单位","Military units")],["share",t("军备占比","Military share")]],
    5:[["destroyed",t("摧毁敌方产能","Destroyed"),"damage"],["losses",t("己方损失产能","Lost"),"production"],["trade",t("战损比","Loss ratio")]]
  };
  function compare(){
    const display=(key,n)=>key==="trade"?displayRatio(n):key==="gpt"?signed(n):num(n)+(key==="share"&&n!=null?"%":"");
    const header=`<div class="cx-compare cx-labels"><span>${t("全队数据","Team statistics")}</span>
      <span>${team[0]}</span><span>${team[1]}</span><span>${t("双方差额","Difference")}</span></div>`;
    return header+comparisons[topic].map(([key,label,glyph])=>{
      const [a,b]=sides.map(s=>s[key]);
      let gap="—";
      if(a!=null&&b!=null){
        const leader=team[Number(key==="losses"?a>b:a<b)], delta=Math.abs(a-b);
        if(a===b)gap=t("持平","Even");
        else if(delta===Infinity)gap=leader+t("无损失"," no losses");
        else if(key==="losses")gap=leader+t("少损失 "+num(delta)," lost "+num(delta)+" less");
        else gap=leader+t("多 "," +")+(key==="trade"?displayRatio(delta):num(delta))+(key==="share"?t(" 个百分点"," pp"):"");
      }
      return `<div class="cx-compare"><span>${glyph?icon(glyph):""}${label}</span><b>${display(key,a)}</b>
        <b>${display(key,b)}</b><span>${gap}</span></div>`;
    }).join("");
  }
  function duels(){
    if(!groups[0].length||!groups[1].length)return "";
    const top=groups[1].map(p=>`<span class="cx-1" title="${esc(p.name)}">${identify(p)}</span>`).join("");
    return `<div class="cx-duels" style="--count:${groups[1].length}">
      <b>${team[0]} / ${team[1]}</b>${top}
      ${groups[0].map(a=>`<span class="cx-0" title="${esc(a.name)}">${identify(a)}</span>`+
        groups[1].map(b=>{
          const l=opponent(a,b),r=opponent(b,a);
          return `<span title="${t("摧毁产能","Destroyed")} · ${identify(a)} ${num(l)} / ${identify(b)} ${num(r)}">${l||r?
            `<b class="cx-0">${displayRatio(ratio(l,r))}</b> / <b class="cx-1">${displayRatio(ratio(r,l))}</b>`:"—"}</span>`;
        }).join("")).join("")}</div>`;
  }
  function rosterRows(draw) {
    return groups.map((list,i)=>list.map(p=>draw(p,i)).join("")).join("");
  }
  function greatPeople(){
    const period=world.peopleStartTurn;
    return `<div class="cx-caption">${t("各类伟人 · 累计获得 / 目前持有","Great people · Acquired / Held")}
      ${period?t("（含加入时现有，自第 "+num(period)+" 回合起统计）"," · Includes units held on joining T"+num(period)):""}</div>
      <div class="cx-person cx-labels"><span>${t("文明","Civilization")}</span>${ages.map(a=>`<span>${a[1]}</span>`).join("")}
      <span>${t("累计","Total")}</span><span>${t("现有","Held")}</span></div>`+rosterRows((p,i)=>{
       const entries=p.people||[];
       const byClass=new Map(entries.map(u=>[api.type("unitclass",u.class),u]));
       const values=ages.map(([id])=>{
         const u=byClass.get("UNITCLASS_"+id);
         return u?.total?`<span>${num(u.total)} / ${num(u.held)}</span>`:'<span class="cx-dash">—</span>';
       });
       return `<div class="cx-person"><span class="cx-${i}">${portrait(p)}${identify(p)}</span>${values.join("")}
         <b class="cx-gold">${num(sum(entries,"total"))}</b><b class="cx-green">${num(sum(entries,"held"))}</b></div>`;
    });
  }
  function religion(){
    return `<div class="cx-faith">`+groups.map((list,i)=>`<div>
      <div class="cx-caption cx-${i}">${team[i]} ${icon("faith")} ${num(sides[i].faith)}　${signed(sides[i].fpt)} ${t("/ 回合","/ turn")}</div>
      ${list.map(p=>{
        const ids=[...new Set([p.pantheon,...(p.beliefs||[])].filter(id=>id!=null&&id>=0))];
        const beliefs=ids.map(id=>title("belief",id)).join(" · ");
        const name=p.religion>0?(esc(p.religionName)||title("religion",p.religion)):ids.length?t("万神殿","Pantheon"):"";
        return `<div class="cx-creed">${portrait(p)}<div><div>
          <b class="cx-${i}">${identify(p)}</b><span class="cx-gold">${name}</span>
          <span>${num(p.faith)} (${signed(p.fpt)})</span></div><small title="${beliefs}">${beliefs||t("尚未建立万神殿","No pantheon yet")}</small></div></div>`;
      }).join("")}</div>`).join("")+"</div>";
  }
  function augmentList(){
    const count=Math.max(1,Math.min(10,...groups.flat().map(p=>p.augments?.length||0)));
    return rosterRows((p,i)=>`<div class="cx-picks" style="--cards:${count}">
      <b class="cx-${i}">${portrait(p)}${identify(p)}</b>
      ${(p.augments||[]).map(id=>{
        const name=title("augment",id);
        const tight=count>=8&&name.length>(api.zh?4:8);
        const size=tight&&name.length>(api.zh?6:11)?' class="cx-long"':"";
        return `<span title="${name}"${size}>${tight?"":image("augment",id)}${name}</span>`;
      }).join("")||`<small>${t("尚未选择","No picks")}</small>`}
    </div>`);
  }
  function deck(){
    const buttons=plane.querySelectorAll('[data-cx="topic"]');
    for(const [i,b] of buttons.entries()) b.setAttribute("aria-current",String(topic===i));
    const html=!groups?"":topic===3?religion():topic===6?greatPeople():topic===7?augmentList():compare()+(topic===5?duels():"");
    paint(el(".cx-metrics"),html);
    rotateLabel();
  }
  function selectTopic(n,manual=true){
    topic=(n+topics.length)%topics.length;
    if(manual)rotate=false;
    deadline=performance.now()+10000;
    deck();
    el(".cx-metrics").scrollTop=0;
  }
  function rotateLabel(){
    const left=Math.max(1,Math.ceil((deadline-performance.now())/1000));
    paint(control("rotate"),rotate?t("轮播 "+left+" 秒","Next "+left+"s"):t("已固定","Pinned"));
    toggle("rotate",rotate);
  }

  function cityPicker(){
    if(cityPanel.hidden)return;
    const players=world.players.filter(p=>!p.barbarian&&world.cities.some(c=>c.owner===p.id));
    const options=`<option value="">${t("全部文明与城邦","All civilizations and city-states")}</option>`+
      players.map(p=>`<option value="${esc(p.id)}">${identify(p)}</option>`).join("");
    const current=cityFilter.value;
    paint(cityFilter,options);
    cityFilter.value=players.some(p=>String(p.id)===current)?current:"";
    const selection=cityFilter.value;
    const sorted=world.cities.filter(c=>!selection||c.owner===Number(selection)).sort((a,b)=>
      Number(b.capital)-Number(a.capital) || a.owner-b.owner || b.population-a.population || a.id-b.id);
    paint(el(".cx-citylist"),sorted.map(c=>{
      const p=people.get(c.owner);
      return button("goto",`${portrait(p)}<span>${c.capital?"★ ":""}${esc(c.name)}</span>
        <small>${identify(p)}</small><b>${icon("population")} ${num(c.population)}</b>`,
        c.name,`data-x="${esc(c.x)}" data-y="${esc(c.y)}"`);
    }).join("")||`<div class="cx-caption">${t("还没有城市","No cities yet")}</div>`);
  }

  // Wonder art lasts eight seconds, independently of the two public notice slots.
  const queues=[[],[]];
  function clearNews(){
    queues[0].length=queues[1].length=0;
    news.replaceChildren();
  }
  function showNotice(event,now){
    const highlight=event.kind==="wonder", actor=people.get(event.owner);
    const node=document.createElement("div");
    node.className="cx-glass "+(highlight?"cx-wonder":"cx-notice");
    node.dataset.kind=event.kind;
    const owner=civName(actor);
    let heading,detail;
    if(highlight) {
      const granted=event.card!=null;
      heading=granted?t("海克斯奇观","Augment wonder"):t("世界奇观落成","World wonder completed");
      const count=event.turns;
      const duration=count?t(` · ${event.partial?"至少":""}${num(count)} 回合`,
        ` · ${event.partial?"at least ":""}${num(count)} ${count===1?"turn":"turns"}`):"";
      detail=granted?owner+t(" · 通过「"," · via ")+title("augment",event.card)+t(event.card===71?"」赶工":"」获得",""):
        owner+" · "+esc(event.city)+duration;
      node.innerHTML=`${image("wonder",event.building,"cx-scene")}
        <div><strong>${heading}</strong><small>${turnName(event.turn)}</small></div>
        <div>${portrait(actor)}<div><b>${title("building",event.building)}</b><small>${detail}</small></div></div>`;
    } else {
      const card=event.card;
      if(card!=null){
        heading=owner+" · "+title("augment",card);
        const pos=event.index>=0?` (${event.index%world.width}, ${Math.floor(event.index/world.width)})`:"";
        const effects={
          664:t(num(event.protected)+" 支部队获得保护",num(event.protected)+" units protected"),
          88:t("第 "+num(event.arrival)+" 回合抵达","Landing T"+num(event.arrival))+pos,
          322:t("建立蛮族营地","Barbarian camp established")+pos,
          670:t("移除对手的一枚海克斯","Removed a rival’s augment"),
          477:t("发起单挑","Challenged a rival to a duel"),268:t("征召城邦军队","Levied a city-state’s army")
        };
        detail=effects[card]||t("发动海克斯","Augment activated");
      } else {
        heading=diplomatic[event.kind];
        const target=civName(people.get(event.target));
        detail=event.kind==="war"?owner+t(" 向 "," against ")+target+t(" 宣战",""):
          event.kind==="denounce"?owner+t(" 谴责 "," denounces ")+target:owner+t(" 与 "," and ")+target;
      }
      node.innerHTML=`${portrait(actor)}<div><strong>${heading}</strong><small>${detail}</small></div>
        ${card!=null?image("augment",card,"cx-badge"):portrait(people.get(event.target))}`;
    }
    node.expires=now+(highlight?8000:5000);
    if(highlight)news.prepend(node);else news.append(node);
  }
  function notices(now){
    for(const node of [...news.children])if(node.expires<=now) node.remove();
    if(queues[0].length&&!el(".cx-wonder"))showNotice(queues[0].shift(),now);
    while(queues[1].length&&news.querySelectorAll(".cx-notice").length<2)showNotice(queues[1].shift(),now);
  }
  function history(){
    if(location.protocol==="file:"&&!world.live){
      el(".cx-history").hidden=true;
      el(".cx-snapshot").hidden=false;
      return;
    }
    const turns=world.turns;
    const index=world.live?turns.length-1:turns.indexOf(world.turn);
    if(document.activeElement!==timeline){
      timeline.max=Math.max(0,turns.length-1);
      timeline.value=Math.max(0,index);
      timeline.title=turnName(world.turn);
    }
    control("prev").disabled=index<=0;
    control("next").disabled=index<0||index===turns.length-1;
    if(document.activeElement!==timeline)paint(control("live"),world.live?t("最新","Latest"):t("回到最新","Go live"));
    toggle("live",world.live);
  }
  function seek(step){
    if(el(".cx-history").hidden)return;
    const i=world.live?world.turns.length-1:world.turns.indexOf(world.turn);
    const turn=world.turns[i+step];
    if(turn!=null)api.seek(turn);
  }
  function setAuto(value) {
    auto=value;
    toggle("follow",value);
    if(!world)return;
    if(value&&world.shot)map.focus(world.shot.x,world.shot.y);
    score();
  }
  function move(x,y) {
    setAuto(false);
    map.focus(x,y);
  }
  function focusCapital(id) {
    const city=world.cities.find(c=>c.owner===id&&c.capital)||world.cities.find(c=>c.owner===id);
    const target=city||world.units.find(u=>u.owner===id);
    if(target)move(target.x,target.y);
  }
  function front(cycle=false){
    const spots=fronts.slice();
    if(!spots.length&&world.shot)spots.push(world.shot);
    if(!spots.length)return;
    frontIndex=cycle?(frontIndex+1)%spots.length:0;
    move(spots[frontIndex].x,spots[frontIndex].y);
  }
  function clean(on){
    hud.hidden=on;
    control("restore").hidden=!on;
    cityPanel.hidden=true;
    clearNews();
    edit=false;
    if(on)plane.classList.add("cx-clean");
    else {
      plane.classList.remove("cx-clean");
      cards();deck();history();map.resize();
    }
    deadline=performance.now()+10000;
  }
  function fullscreen(){
    if(document.fullscreenElement===plane)document.exitFullscreen();
    else if(plane.requestFullscreen)plane.requestFullscreen().catch(()=>{control("full").disabled=true;});
  }
  function action(key,d={}){
    if(key==="exit"){ api.close();return; }
    if(key==="full"){ fullscreen();return; }
    if(!world)return;
    switch(key){
      case "rotate": rotate=!rotate;deadline=performance.now()+10000;rotateLabel();break;
      case "topic": selectTopic(Number(d.pos));break;
      case "edit": edit=!edit;cityPanel.hidden=true;cards();break;
      case "reset": overrides.clear();classify();cards();deck();break;
      case "empire": {
        const id=Number(d.id);
        if(edit){
          overrides.set(id,groups[0].some(p=>p.id===id)?1:0);
          classify();cards();deck();
        } else focusCapital(id);
        break;
      }
      case "city": cityPanel.hidden=!cityPanel.hidden;cityPicker();break;
      case "goto": cityPanel.hidden=true;move(Number(d.x),Number(d.y));break;
      case "clean": clean(!hud.hidden);break;
      case "restore": clean(false);break;
      case "front": front(d.cycle);break;
      case "follow": setAuto(!auto);break;
      case "plus":map.zoom(1.2);break;
      case "minus":map.zoom(1/1.2);break;
      case "yields": yields=map.toggleYields();toggle("yields",yields);break;
      case "resources": resources=map.toggleResources();toggle("resources",resources);break;
      case "prev":seek(-1);break;
      case "next":seek(1);break;
      case "live":api.seek(null);break;
    }
  }
  watch(plane,"click",e=>{
    e.stopPropagation();
    const b=e.target.closest("[data-cx]");
    if(b&&!b.disabled)action(b.dataset.cx,{...b.dataset,cycle:e.shiftKey});
  });
  watch(cityFilter,"change",cityPicker);
  watch(timeline,"input",()=>{
    const label=turnName(world.turns[Number(timeline.value)]);
    timeline.title=label;
    paint(control("live"),label);
  });
  watch(timeline,"change",()=>{
    timeline.blur();
    api.seek(world.turns[Number(timeline.value)]);
  });
  const keys={a:"follow",c:"city",r:"rotate",f:"full",y:"yields",u:"resources"," ":"front",
    backspace:"clean","+":"plus","=":"plus","-":"minus","[":"prev","]":"next"};
  const pans={arrowleft:[-1,0],arrowright:[1,0],arrowup:[0,-1],arrowdown:[0,1]};
  watch(window,"keydown",e=>{
    if(e.metaKey||e.ctrlKey||e.altKey||!world)return;
    const k=e.key.toLowerCase();
    if(k!=="escape"&&k!=="backspace"&&e.target.closest?.("select,textarea"))return;
    if(e.target===timeline&&Object.hasOwn(pans,k))return;
    const digit=/^Digit[1-8]$/.test(e.code)?Number(e.code.slice(-1))-1:-1;
    if(!Object.hasOwn(keys,k)&&!Object.hasOwn(pans,k)&&!["escape","q","e"].includes(k)&&digit<0)return;
    e.stopImmediatePropagation();e.preventDefault();
    if(Object.hasOwn(pans,k)){map.pan(...pans[k]);return}
    if(e.repeat)return;
    if(k==="escape"){
      if(hud.hidden)clean(false);
      else if(!cityPanel.hidden)cityPanel.hidden=true;
      else action(edit?"edit":"exit");
    } else if(digit>=0){
      if(e.shiftKey){
        const p=groups?.flat()[digit];
        if(p)focusCapital(p.id);
      }else selectTopic(digit);
    } else if(k==="q"||k==="e") selectTopic(topic+(k==="q"?-1:1));
    else action(keys[k],{cycle:e.shiftKey});
  },true);
  watch(document,"fullscreenchange",()=>{
    control("full").textContent=document.fullscreenElement===plane?t("退出全屏","Windowed"):t("全屏","Fullscreen");
    map.resize();
  });
  watch(window,"resize",()=>map.resize());
  toggle("follow",auto);toggle("resources",resources);toggle("yields",yields);
  control("full").hidden=!document.fullscreenEnabled;
  const timer=setInterval(()=>{
    if(hud.hidden||!world)return;
    const now=performance.now();
    notices(now);
    if(rotate&&groups&&!edit&&cityPanel.hidden){
      if(now>=deadline)selectTopic(topic+1,false);
      else rotateLabel();
    }
  },200);
  let previousTime,previousTurn,wasLive;
  function update(next){
    const reset=world==null||next.ms<previousTime||next.turn<previousTurn||!next.live||!wasLive;
    world=next;
    if(reset){clearNews();lastShot=null;fronts=[];frontIndex=0;}
    const missing=classify();
    map.update(world);
    const shot=world.shot;
    const key=shot&&[shot.ms,shot.x,shot.y,shot.reason,shot.owner].join(":");
    if(shot&&key!==lastShot&&auto)map.focus(shot.x,shot.y,reset);
    else if(reset&&!shot&&auto){
      const target=world.cities.find(c=>c.capital)||world.units[0];
      if(target)map.focus(target.x,target.y,true);
    }
    lastShot=key;
    for(const hit of [...(world.hits||[]),...(shot&&["siege","battle","capture"].includes(shot.reason)?[shot]:[])]){
      fronts=fronts.filter(old=>Math.abs(old.x-hit.x)>2||Math.abs(old.y-hit.y)>2);
      fronts.unshift(hit);
    }
    fronts=fronts.filter(e=>world.ms-e.ms<20000);
    if(!hud.hidden){
      if(missing.length||empty)deadline=performance.now()+10000;
      empty=!!missing.length;
      cards();deck();history();cityPicker();
      if(world.live)for(const e of world.news||[]){
        if(e.kind==="wonder")queues[0].push(e);
        else if(e.kind==="augment"||Object.hasOwn(diplomatic,e.kind))queues[1].push(e);
      }
      notices(performance.now());
    }
    previousTime=world.ms;previousTurn=world.turn;wasLive=world.live;
  }
  function destroy(){
    clearInterval(timer);
    bind.abort();
    map.destroy();
    plane.remove();
  }
  return {update,destroy};
};
