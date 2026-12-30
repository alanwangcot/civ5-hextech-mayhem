// Map and statistics have different clocks. Never step the map back when a
// completed-turn report arrives, and never include later spending in a replay.
(function(){
  const open=$("openWorld");
  open.hidden=!(local||replay);
  let state,units,request,timeout,active=false,historyTurn=null,lastFeed;
  const key=u=>u.owner+"/"+u.id;
  function applyChange(row){
    state.turn=row.turn;
    state.ms=row.ms;
    if(row.shot)state.shot={...row.shot,ms:row.ms};
    if(row.cities)state.cities=row.cities;
    if(row.players)state.players=row.players;
    for(const p of row.plots||[])state.plots[p.i]={...p,x:p.i%state.width,y:Math.floor(p.i/state.width)};
    for(const u of row.unitRemoved||[])units.delete(key(u));
    for(const u of row.unitChanges||[])units.set(key(u),u);
    for(const kind of ["hits","news"])for(const e of row[kind]||[])state[kind].push({ms:row.ms,turn:row.turn,...e});
  }
  function ingest(packet){
    if(packet.initial){
      units=new Map(packet.units.map(u=>[key(u),u]));
      state={...packet,hits:[],news:[],plots:packet.plots.map(p=>({...p,x:p.i%packet.width,y:Math.floor(p.i/packet.width)}))};
    }else{
      state.seq=packet.seq;state.turns=packet.turns;
      for(const change of packet.changes)applyChange(change);
    }
  }
  function combine(){
    const feed=replay?.feed||(mode==="server"?data:null);
    const stats=new Map(),production=new Map();
    const events=[];
    let reportTurn;
    if(feed){
      const frames=feed===data?reports:withRuinHistory(feed.frames);
      for(const row of frames){
        if(row.turn>state.turn)break;
        reportTurn=row.turn;
        for(const p of row.players){
          const spent=production.get(p.id)||{militaryProduction:0,otherProduction:0};
          spent.militaryProduction+=p.militaryProduction||0;
          spent.otherProduction+=p.otherProduction||0;
          production.set(p.id,spent);
          stats.set(p.id,p);
        }
      }
      const matching=state.players.every(p=>p.minor||stats.get(p.id)?.civ===p.civ);
      if(matching)for(const e of feed.events) {if(e.turn<=state.turn)events.push(e)}
      else {stats.clear();production.clear()}
    }
    const translate=(p,labels)=>labels[p.nameKey]||(!p.nameKey&&labels[p.name])||p.name;
    const players=state.players.map(p=>{
      const info=stats.get(p.id);
      const player={...info,...production.get(p.id),...p,name:info?translate(info,names.leaders):p.name};
      // Either stream can record the last pickup first. Both count from load.
      if(Number.isFinite(p.ruins)&&Number.isFinite(info?.ruins))
        player.ruins=Math.max(info.ruins,info.ruinBase+p.ruins);
      return player;
    });
    const cities=state.cities.map(c=>{
      // Earlier map logs may lack growth, production, or both.
      const report=stats.get(c.owner)?.cities?.find(row=>row.id===c.id);
      const city={...c,name:translate(c,names.cities)};
      if(report){
        if(c.foodNeeded==null){
          city.foodStored=report.foodStored;
          city.foodNeeded=report.foodNeeded;
          city.growthTurns=report.growthTurns;
        }
        if(!c.kind){
          Object.assign(city,{kind:report.kind,item:report.item,cost:report.cost,progress:report.progress,
                              productionTurns:report.productionTurns,reported:true});
        }
        if(city.kind===report.kind&&city.item===report.item)city.production=report.production;
      }
      const saved=c.savedProgress;
      if(!c.kind&&c.turnProduction&&(!report||reportTurn===state.turn-1)){
        Object.assign(city,{reported:false,estimated:true,productionTurns:null},c.turnProduction);
      }else if(saved?.foodNeeded){
        Object.assign(city,saved);
      }else if(saved&&city.reported&&reportTurn===state.turn-1&&saved.kind===city.kind&&
               saved.item===city.item&&saved.progress===city.progress){
        city.productionBonus=saved.productionBonus;
      }
      city.productionTurns=productionETA(city);
      return city;
    });
    const news=state.news.map(e=>e.city?{...e,city:names.cities[e.city]||e.city}:e);
    return {...state,events,players,cities,units:[...units.values()],news};
  }
  function close(){
    active=false;clearTimeout(timeout);request?.abort();
    castOverlay?.destroy();castOverlay=null;
    units=null;state=null;lastFeed=null;
    if(location.hash==="#map")history.replaceState(null,"",location.pathname+location.search);
    open.focus({preventScroll:true});
  }
  function seek(turn){
    historyTurn=turn;
    clearTimeout(timeout);request?.abort();
    refresh(true);
  }
  function show(){
    if(!castOverlay){
      castOverlay=window.CHMCast({
        close,seek,art:url,zh:language==="zh-CN",
        type:(kind,id)=>maps.types[kind]?.[id]||"",
        name:(kind,id)=>names[kind==="city"?"cities":kind]?.[id]||maps[language][kind]?.[id]||String(id??"")
      });
    }
    castOverlay.update(combine());
    state.news=[];state.hits=[];
    lastFeed=data;
  }
  async function refresh(full=false){
    const call=request=new AbortController();
    try{
      if(replay){
        ingest(replay.world);show();return;
      }
      const q=new URLSearchParams();
      if(historyTurn!=null)q.set("turn",historyTurn);
      else if(state&&!full){q.set("session",state.session);q.set("after",state.seq)}
      const response=await fetch("/world?"+q,{signal:call.signal});
      if(!response.ok)throw Error("Map connection");
      if(response.status===204){
        if(data!==lastFeed)show();
        return;
      }
      const packet=await response.json();
      if(request!==call||!active)return;
      if(packet.expired){seek(null);return}
      if(packet.waiting){
        if(castOverlay){castOverlay.destroy();castOverlay=null;state=null}
        message("Waiting for a map. Start or load a match with the updated development build.");
        return;
      }
      if(state&&packet.session!==state.session){castOverlay.destroy();castOverlay=null}
      ingest(packet);
      show();
    }catch(error){
      if(error.name==="AbortError")return;
      if(!(error instanceof TypeError && error.message.includes("fetch"))){
        console.error(error);
        close();
      }
      message("Map unavailable. Check the local observer server.");
    }finally{
      if(active&&!replay&&request===call&&historyTurn==null)
        timeout=setTimeout(refresh,state?250:1200);
    }
  }
  function enter(){
    if(active||open.hidden)return;
    if(!replay&&(handle||!watching)){
      message("Broadcast follows the local game. Return to the local log first.");
      return;
    }
    active=true;
    historyTurn=null;
    refresh(true);
  }
  open.addEventListener("click",()=>active?close():enter());
  if(replay||location.hash==="#map")enter();
})();
