"use strict";
const $ = id => document.getElementById(id);
const catalog = JSON.parse($("catalog").textContent);
const catalogEdition = 27;
const originals = new Map(catalog.map(card => [card.id, card]));
const tiers = ["silver","gold","prismatic"];
const stages = ["T0","T10","T25","T40","T60","T85","T110","T130"];
const legacyStages=["early","mid","late"];
const types = ["comment","modify","buff","nerf","wording"];
const words = {
  manual:["In-game checks","待實機驗證"], manualInfo:["These effects need in-game verification.","請在遊戲中實測這些效果。"], manualLabel:["Manual check (Chinese)","實機驗證步驟"], liveTest:["Playable test","現役可測"], designTest:["After implementation","實作後測"], speed:["Game speed","遊戲速度"],
  expansion:["New in Alpha 25","擴池新卡"], expansioninfo:["New augments in the eight-round draft","本版新增的海克斯，可逐張留下平衡與文案意見。"], onlyCiv:["Exclusive to","限定文明"], designNote:["Design notes (Chinese · Quick baseline)","設計說明（快速基準）"], roundFilter:["Draft availability","發牌回合"], anyRound:["Any draft turn","全部發牌回合"],
  workspace:["Workspace","工作區"],all:["All augments","全部符文"],reviewed:["With changes","已有審閱"],new:["New proposals","新符文提案"],deleted:["Marked for deletion","待刪除"],
  tiers:["Rarity","稀有度"],silver:["Silver","白銀"],gold:["Gold","黃金"],prismatic:["Prismatic","棱彩"],export:["Export review","匯出審閱"],import:["Import review","匯入審閱"],
  design:["Design review","設計審閱"],lib:["Augment library","符文圖鑑"],rules:["Quick speed · Draft turns 0, 10, 25, 40, 60, 85, 110 and 130","快速速度 · 選牌回合為 0、10、25、40、60、85、110、130"],
  add:["New augment","新增符文"],search:["Search by name, effect or card ID","搜尋名稱、效果或編號"],allfamilies:["All families","全部類別"],power:["Effect strength","效果強度"],early:["Early","前期"],mid:["Mid","中期"],late:["Late","後期"],
  augments:["augments","張符文"],clear:["Clear filters","清除篩選"],review:["Review","審閱"],empty:["No matching augments","沒有符合的符文"],emptyhelp:["Try a different filter or search term.","請更換篩選條件或關鍵字。"],
  saved:["Saved locally","已儲存於本機"],saving:["Saving…","儲存中…"],unsaved:["Export to save","請匯出以儲存"],opened:["Browser storage unavailable. Export your review to keep a copy.","瀏覽器儲存空間無法使用，請匯出審閱以保留副本。"],
  close:["Close","關閉"],notes:["Review notes","審閱筆記"],notesempty:["No notes yet.","尚無筆記。"],addnote:["Add note","新增筆記"],savenote:["Save edit","儲存修改"],edit:["Edit","編輯"],remove:["Remove","移除"],cancel:["Cancel","取消"],
  comment:["Comment","留言"],modify:["Modify","調整"],buff:["Buff","增強"],nerf:["Nerf","削弱"],wording:["Wording","改寫文案"],allstages:["All stages","所有階段"],scope:["Note applies to","筆記適用階段"],
  commentHint:["What did you notice in play?","實際遊玩時觀察到什麼？"],modifyHint:["Describe the mechanical change you want.","說明你希望如何調整機制。"],buffHint:["Which value should rise, and by how much?","哪個數值要提高？提高多少？"],nerfHint:["Which value should fall, and by how much?","哪個數值要降低？降低多少？"],wordingHint:["Write the replacement text and its language.","寫下替換文案，並註明語言。"],
  effect:["Game effect","遊戲內效果"],compare:["Compare all eight rounds","比較八個輪次"],turns:["Draft turns","可出現回合"],requires:["Requires","需要"],barbarians:["barbarians","蠻族"],cityStates:["city-states","城邦"],nukes:["nuclear weapons enabled","已啟用核武器"],except:["Excluded civilization","排除文明"],
  changes:["Proposed changes","修改提案"],tier:["Tier","稀有度"],original:["Original","原版"],art:["Icon","圖示"],changeart:["Change icon","更換圖示"],restore:["Restore original","還原原圖"],mark:["Mark for deletion","標記待刪除"],newtag:["Proposal","提案"],retier:["Tier change","變更稀有度"],reicon:["New icon","更換圖示"],
  proposed:["Proposed effect","提案效果"],editprop:["Edit proposal","編輯提案"],create:["Create proposal","建立提案"],saveprop:["Save proposal","儲存提案"],name:["Name","名稱"],description:["Effect","效果"],otherlang:["Other language (optional)","另一種語言（選填）"],enterproposal:["Add a name and an effect in at least one language.","請用至少一種語言填寫完整名稱與效果。"],proposalfamily:["Proposed","新提案"],
  chooseicon:["Choose an icon","選擇圖示"],upload:["Upload image","上傳圖片"],gallerysearch:["Search existing icons","搜尋現有圖示"],iconhelp:["Choose from the current catalog or upload an image.","選擇現有符文圖示，或上傳圖片。"],badimage:["Choose a readable PNG, JPEG or WebP image.","請選擇可讀取的 PNG、JPEG 或 WebP 圖片。"],
  importbad:["This file is not a compatible augment review.","這個檔案不是相容的符文審閱。"],replace:["Replace the review on this device with the imported copy? Export first if you want to keep your current notes.","要以匯入內容取代本機審閱嗎？如需保留現有筆記，請先匯出。"],
  imported:["Review imported.","已匯入審閱。"],exported:["Review exported with notes, proposals and icons.","已匯出筆記、提案與圖示。"],removeconfirm:["Remove this note?","移除這則筆記？"],written:["Note saved.","已儲存筆記。"],pending:["Working…","處理中…"],filters:["Open navigation","開啟導覽"],iconof:["Use icon from","使用圖示"],changesonly:["Review queue","審閱清單"],notescount:["notes","則筆記"],newinfo:["Proposals for the next version","下個版本的符文提案"],deletionsinfo:["Augments flagged for removal","已標記待移除的符文"],reviewinfo:["Comments, balance adjustments and proposed edits","留言、平衡調整與修改提案"],clearall:["Show all augments","顯示全部符文"]
};
const paths = {
  library:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  note:'<path d="M4 4h16v12H9l-5 4z"/><path d="M8 8h8m-8 4h5"/>', plus:'<path d="M12 5v14M5 12h14"/>',new:'<path d="M6 2h9l4 4v15H6zM14 2v5h5M9 13h7m-3.5-3.5v7"/>',
  trash:'<path d="M3 6h18m-15 0 1 15h10l1-15M9 6V3h6v3m-5 3v8m4-8v8"/>',down:'<path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/>',up:'<path d="M12 16V4m-5 5 5-5 5 5M4 16v5h16v-5"/>',
  search:'<circle cx="10" cy="10" r="6.5"/><path d="m15 15 6 6"/>',globe:'<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>',book:'<path d="M3 4h5c2 0 3 1 4 2 1-1 2-2 4-2h5v14h-5c-2 0-3 1-4 2-1-1-2-2-4-2H3zM12 6v14"/>',
  arrow:'<path d="M5 12h13m-5-5 5 5-5 5"/>',x:'<path d="m6 6 12 12M18 6 6 18"/>',menu:'<path d="M3 5h18M3 12h18M3 19h18"/>',image:'<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8" cy="8" r="1.5"/><path d="m3 17 6-6 4 4 3-3 5 5"/>'
};
const ic = key => '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">'+paths[key]+'</svg>';
const esc = val => String(val ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const storageKey="chm-augment-review-alpha13";
let lang="zh";
try { if(localStorage.getItem(storageKey+"-lang")==="en")lang="en"; } catch {}
const speedNames={67:["Quick","快速"],100:["Standard","標準"],150:["Epic","史詩"],300:["Marathon","馬拉松"]};
let speed=67;
try{const saved=Number(localStorage.getItem(storageKey+"-speed"));if(speedNames[saved])speed=saved;}catch{}
const actualTurn=n=>Math.floor((n*speed+33)/67);
const turnLabel=s=>"T"+actualTurn(Number(s.slice(1)));
const cardText=(c,field,i)=>{const local=c.speedText?.[speed]?.[lang];return local?.effect??local?.[field]?.[i]??c[lang][field][i]};
const t = key => stages.includes(key) ? turnLabel(key) : words[key][lang==="zh"?1:0];
const view={section:"all",tier:"",family:"",search:"",stage:0,turn:"",open:null};
let records = new Map(), db=null, fallback=false, storageOK=true, saving=0, toastTimer, editingProposal=null;
const drafts = new Map();
const stamp = () => new Date().toISOString();
const uid = () => crypto.randomUUID();
const emptyRecord = id => ({id,notes:[]});
const changed = r => Boolean(r && (r.proposal || r.deleted || r.tier || r.icon || r.notes.length));
const htmlName = (c,l=lang) => c[l].name || c[l==="en"?"zh":"en"].name;
function cardFor(id){
  if(originals.has(id)) return originals.get(id);
  const p=records.get(id)?.proposal;
  if(!p) return null;
  const card={id,tier:p.tier,family:-1,turns:[],requires:[],native:""};
  for(const l of ["en","zh"]){
    const effect=p[l].effect || p[l==="en"?"zh":"en"].effect;
    card[l]={name:p[l].name,family:words.proposalfamily[l==="zh"?1:0],short:Array(stages.length).fill(effect),full:Array(stages.length).fill(effect)};
  }
  return card;
}
const effectiveTier = c => records.get(c.id)?.tier || c.tier;
const currentArt = c => {
  const ref=records.get(c.id)?.icon;
  return ref?.asset ? originals.get(ref.asset).icon : ref?.data || c.icon || originals.get(c.artFrom)?.icon;
};
function art(c, mini=false){
  const src=currentArt(c), tier=effectiveTier(c);
  const img=src ? '<img alt="" '+(mini?'':'loading="lazy" ')+'class="'+(records.get(c.id)?.icon?.data?'custom':'')+'" src="'+esc(src)+'">' : '<span class="placeholder">◇</span>';
  return mini ? '<div class="miniart '+tier+'">'+img+'</div>' : '<div class="art '+tier+'"><span class="tier"><i class="gem"></i>'+t(tier)+'</span><span class="id">'+esc(shortId(c.id))+'</span>'+img+'</div>';
}
function shortId(id){return originals.has(id) ? id : "N-"+id.slice(2,8).toUpperCase();}
function toast(message){$("toast").textContent=message;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$("toast").textContent="",3800);}
function storageStatus(){
  $("storestatus").classList.toggle("warn",!storageOK);
  $("storestatus").innerHTML='<i class="statusdot"></i>'+esc(t(!storageOK?"unsaved":saving?"saving":"saved"));
}
async function load(){
  try{
    db=await new Promise((resolve,reject)=>{
      const request=indexedDB.open(storageKey,1);
      request.onupgradeneeded=()=>request.result.createObjectStore("cards",{keyPath:"id"});
      request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error);
    });
    const entries=await new Promise((resolve,reject)=>{
      const req=db.transaction("cards").objectStore("cards").getAll();
      req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);
    });
    records=new Map(entries.map(r=>[r.id,r]));
  }catch{
    db=null;fallback=true;
    try { const data=JSON.parse(localStorage.getItem(storageKey)||"[]");records=new Map(data.map(r=>[r.id,r]));localStorage.setItem(storageKey,JSON.stringify(data)); }
    catch {storageOK=false;}
  }
}
// Each edit reads and updates just its card inside one IndexedDB transaction.
let queue=Promise.resolve();
function write(id,update,replace){
  saving++;storageStatus();
  const run=async()=>{
    let next;
    if(db && storageOK){
      try {
        await new Promise((resolve,reject)=>{
          const tx=db.transaction("cards","readwrite"),store=tx.objectStore("cards");
          tx.oncomplete=resolve;tx.onerror=tx.onabort=()=>reject(tx.error);
          if(replace){store.clear();for(const r of replace.values())store.put(r);}
          else{
            const req=store.get(id);
            req.onsuccess=()=>{next=req.result || emptyRecord(id);update(next);next.updatedAt=stamp();if(changed(next))store.put(next);else store.delete(id);};
          }
        });
      }catch{storageOK=false;toast(t("opened"));}
    }
    if(replace){records=replace;}
    else{
      if(!next){next=structuredClone(records.get(id)||emptyRecord(id));update(next);next.updatedAt=stamp();}
      if(changed(next))records.set(id,next);else records.delete(id);
    }
    if(fallback && storageOK){
      try{localStorage.setItem(storageKey,JSON.stringify([...records.values()]));}
      catch{storageOK=false;toast(t("opened"));}
    }
    saving--;storageStatus();render();
  };
  queue=queue.then(run,run);return queue;
}
function allCards(){
  const added=[...records.values()].filter(r=>r.proposal).map(r=>cardFor(r.id));
  const sorted=[...catalog].sort((a,b)=>Number(a.id.slice(1))-Number(b.id.slice(1)) || tiers.indexOf(a.tier)-tiers.indexOf(b.tier));
  return [...added.reverse(),...sorted];
}
function scopeMatches(id,section){
  const r=records.get(id);
  return (section==="all" && !originals.get(id)?.retired) || (section==="expansion" && originals.get(id)?.expansion && !originals.get(id).retired) || (section==="manual" && originals.get(id)?.manual && !originals.get(id).retired) || (section==="reviewed" && changed(r)) || (section==="new" && r?.proposal) || (section==="deleted" && r?.deleted);
}
function normalize(s){return s.normalize("NFKC").toLocaleLowerCase().trim();}
function matches(c,query){
  if(!query) return true;
  const r=records.get(c.id);
  const haystack=[c.id,shortId(c.id),c.en.name,c.zh.name,c.en.family,c.zh.family,c.onlyCiv,exclusiveNames[c.onlyCiv],...c.en.short,...c.zh.short,...(r?.notes||[]).map(n=>n.text)].join(" ");
  return normalize(haystack).includes(query);
}
const stageButtons = i => stages.map((s,j)=>'<button type="button" data-stage="'+j+'" aria-pressed="'+(i===j)+'" title="'+t("turns")+" "+t(s)+'">'+t(s)+'</button>').join("");
function navButton(key,icon,count,selected,tier=false){
  return '<button class="nav '+(tier?key:'')+'" data-'+(tier?'tier':'section')+'="'+key+'" aria-pressed="'+selected+'">'+(tier?'<i class="gem"></i>':ic(icon))+'<span>'+t(key)+'</span><span class="num">'+count+'</span></button>';
}
function nav(cards){
  const sections=[["expansion","book"],["manual","note"],["all","library"],["reviewed","note"],["new","new"],["deleted","trash"]];
  $("nav").innerHTML='<div class="railgroup"><h2>'+t("workspace")+'</h2>'+sections.map(([s,icon])=>navButton(s,icon,cards.filter(c=>scopeMatches(c.id,s)).length,view.section===s)).join("")+'</div><div class="railgroup"><h2>'+t("tiers")+'</h2>'+tiers.map(q=>navButton(q,null,cards.filter(c=>scopeMatches(c.id,view.section)&&effectiveTier(c)===q).length,view.tier===q,true)).join("")+'</div>';
  $("filetools").innerHTML='<hr><button class="nav" data-file="export">'+ic("down")+t("export")+'</button><button class="nav" data-file="import">'+ic("up")+t("import")+'</button>';
}
function flags(c){
  const r=records.get(c.id);
  if(!r && !c.retired && !c.expansion && !c.manual)return "";
  const labels=[c.retired?["del",lang==="zh"?"已退場":"Retired"]:r?.deleted?["del",t("deleted")]:null,r?.proposal?["",t("newtag")]:null,r?.tier && r.tier!==c.tier?["",t(c.tier)+" → "+t(r.tier)]:null,r?.icon?["",t("reicon")]:null];
  if(c.manual)labels.unshift(["",t("manual")]);
  if(c.expansion)labels.unshift(["",c.onlyCiv?exclusiveLabel(c):sourceNames[c.source][lang==="zh"?1:0]]);
  return labels.some(Boolean)?'<div class="flags">'+labels.filter(Boolean).map(([cl,txt])=>'<span class="flag '+cl+'">'+esc(txt)+'</span>').join("")+'</div>':"";
}
function tile(c){
  const n=records.get(c.id)?.notes.length||0;
  return '<button type="button" class="tile" data-card="'+esc(c.id)+'" aria-label="'+esc(t("review")+" · "+shortId(c.id)+" "+htmlName(c))+'">'+art(c)+'<div class="tilebody"><h3>'+esc(htmlName(c))+'</h3><p class="effect">'+esc(cardText(c,"short",view.stage))+'</p>'+flags(c)+'</div><div class="cardfoot"><span>'+esc(c[lang].family)+'</span><span class="row review-action">'+ic(n?"note":"arrow")+(n?n+" "+t("notescount"):t("review"))+'</span></div></button>';
}
function render(){
  const cards=allCards(),q=normalize(view.search);
  nav(cards);document.documentElement.lang=lang==="zh"?"zh-Hant":"en";
  document.title=t("lib")+" · Hextech Mayhem Alpha "+catalogEdition;
  $("crumb").innerHTML='<button class="iconbtn mobile-nav" data-menu aria-label="'+t("filters")+'">'+ic("menu")+'</button><span class="desktopcrumb">Civilization V &nbsp; / &nbsp;</span><b>'+t("design")+' · Alpha '+catalogEdition+'</b>';
  $("lang").innerHTML=ic("globe")+(lang==="zh"?"English":"繁體中文");
  $("title").textContent=t(({expansion:"expansion",manual:"manual",all:"lib",reviewed:"changesonly",new:"new",deleted:"deleted"})[view.section]);
  $("subtitle").textContent=t(({expansion:"expansioninfo",manual:"manualInfo",all:"rules",reviewed:"reviewinfo",new:"newinfo",deleted:"deletionsinfo"})[view.section]);
  if(view.section==="all")$("subtitle").textContent=t("speed")+" · "+speedNames[speed][lang==="zh"?1:0]+" · "+stages.map(turnLabel).join(" / ");
  $("add").innerHTML=ic("plus")+t("add");$("searchicon").innerHTML=ic("search");
  $("search").placeholder=t("search");$("search").setAttribute("aria-label",t("search"));$("search").value=view.search;
  const fams=new Map(cards.map(c=>[String(c.family),c[lang].family]));
  $("family").innerHTML='<option value="">'+t("allfamilies")+'</option>'+[...fams].sort((a,b)=>a[1].localeCompare(b[1])).map(([id,label])=>'<option value="'+esc(id)+'">'+esc(label)+'</option>').join("");
  $("family").value=view.family;$("family").setAttribute("aria-label",t("allfamilies"));
  $("powerlabel").textContent=t("power");$("stages").innerHTML=stageButtons(view.stage);
  $("speed").innerHTML=Object.entries(speedNames).map(([v,n])=>'<option value="'+v+'">'+n[lang==="zh"?1:0]+'</option>').join("");
  $("speed").value=String(speed);$("speed").setAttribute("aria-label",t("speed"));
  $("stages").parentElement.hidden=view.section==="expansion";
  $("turnfilter").hidden=view.section!=="expansion";
  $("turnfilter").innerHTML='<option value="">'+t("anyRound")+'</option>'+stages.map(s=>'<option value="'+s+'">'+turnLabel(s)+'</option>').join("");
  $("turnfilter").value=view.turn;$("turnfilter").setAttribute("aria-label",t("roundFilter"));
  const shown=cards.filter(c=>scopeMatches(c.id,view.section)&&(!view.tier||effectiveTier(c)===view.tier)&&(!view.family||String(c.family)===view.family)&&(!view.turn||c.turns.includes(Number(view.turn.slice(1))))&&matches(c,q));
  $("count").innerHTML='<strong>'+shown.length+'</strong> '+t("augments")+(view.tier?' · '+t(view.tier):'');
  $("clear").textContent=t("clear");$("clear").hidden=!(q||view.tier||view.family||view.turn);
  $("grid").innerHTML=shown.map(tile).join("");$("empty").hidden=shown.length!==0;
  $("empty").innerHTML=ic("library")+'<h3>'+t("empty")+'</h3><p>'+t("emptyhelp")+'</p><button class="button" data-reset>'+t("clearall")+'</button>';
  storageStatus();
}
const civNames={CHINA:["China","中國"],MAYA:["Maya","馬雅"],ENGLAND:["England","英格蘭"],POLAND:["Poland","波蘭"],PERSIA:["Persia","波斯"],INCA:["Inca","印加"],ROME:["Rome","羅馬"]};
const exclusiveNames={"奧地利":["Austria","奥地利"],"亞述":["Assyria","亚述"],"巴西":["Brazil"],"法國":["France","法国"],"德國":["Germany","德国"],"易洛魁":["Iroquois"],"日本":["Japan"],"摩洛哥":["Morocco"],"荷蘭":["Netherlands","荷兰"],"鄂圖曼":["Ottomans","奥斯曼"],"葡萄牙":["Portugal"],"暹羅":["Siam","暹罗"],"桑海":["Songhai"],"瑞典":["Sweden"],"威尼斯":["Venice"]};
const exclusiveLabel=c=>t("onlyCiv")+" · "+(lang==="zh"?c.onlyCiv:exclusiveNames[c.onlyCiv][0]);
const sourceNames={"文明专属":["Civilization exclusive","文明專屬"],"附件通用":["Submitted design","本輪提議"],"原创通用":["Original design","原創設計"]};
const gateNames={"僅限單人":["Single-player only","僅限單人"],"研究類":["Prototype required","需原型驗證"],"需原型验证":["Prototype required","需原型驗證"],"宗教":["Religion enabled","啟用宗教"],"核武":["Nuclear weapons enabled","啟用核武"],"城邦":["Allied city-state with troops","有可借兵的盟友城邦"],"非匈奴":["Except the Huns","匈奴除外"]};
const dialogClose = key => '<button type="button" class="iconbtn" data-close="'+key+'" aria-label="'+t("close")+'">'+ic("x")+'</button>';
function showDialog(id){if(!$(id).open)$(id).showModal();document.body.classList.add("noscroll");}
function tierOptions(chosen){return tiers.map(v=>'<option value="'+v+'" '+(v===chosen?'selected':'')+'>'+t(v)+'</option>').join("");}
function getDraft(id){
  if(!drafts.has(id))drafts.set(id,{type:"comment",scope:"all",text:"",edit:null});
  return drafts.get(id);
}
function noteHTML(n){
  const date=new Date(n.date);
  const display=Number.isNaN(date.getTime())?"":date.toLocaleDateString(lang==="zh"?"zh-HK":"en",{month:"short",day:"numeric",year:"numeric"});
  return '<article class="note"><div class="notehead"><strong class="note-headline">'+t(n.type)+'</strong><span class="caption">'+(n.scope==="all"?t("allstages"):t(n.scope))+' · '+esc(display)+'</span><button class="plain smallbtn" data-edit-note="'+esc(n.id)+'">'+t("edit")+'</button><button class="smallbtn remove" data-remove-note="'+esc(n.id)+'">'+t("remove")+'</button></div><p>'+esc(n.text)+'</p></article>';
}
function detail(id, opening=false){
  const c=cardFor(id);if(!c)return;
  view.open=id;const r=records.get(id)||emptyRecord(id), d=getDraft(id), chosen=effectiveTier(c), stage=view.stage;
  const isProposal=Boolean(r.proposal);
  const tags=isProposal?[]:[t("turns")+" "+c.turns.map(actualTurn).join(" / "),...c.requires.map(k=>t("requires")+" "+t(k))];
  const excluded=c.id==="P56"?[c.native,"ENGLAND"]:[c.native];
  for(const civ of excluded)if(civ)tags.push(t("except")+" · "+(civNames[civ]?.[lang==="zh"?1:0]||civ));
  if(c.onlyCiv)tags.push(exclusiveLabel(c));
  if(gateNames[c.gate])tags.push(gateNames[c.gate][lang==="zh"?1:0]);
  const left='<section class="detailside"><div class="section-title"><h3>'+t(isProposal?"proposed":"effect")+'</h3></div>'+
    (!isProposal&&!c.expansion?'<div class="switch fieldgroup" id="detailstages">'+stageButtons(stage)+'</div>':'')+
    '<p class="detailtext">'+esc(cardText(c,"full",stage))+'</p>'+
    (!isProposal&&!c.expansion?'<details><summary>'+t("compare")+'</summary>'+stages.map((s,i)=>'<div class="compare"><b>'+t(s)+'</b> · '+t("turns")+'<p>'+esc(cardText(c,"full",i))+'</p></div>').join("")+'</details>':'')+
    (c.manual?'<div class="subsection"><h3>'+t("manualLabel")+'</h3><p>'+esc(Array.isArray(c.manual)?c.manual.join(" "):c.manual)+'</p></div>':'')+
    (c.designNote?'<details><summary>'+t("designNote")+'</summary><p>'+esc(c.designNote)+'</p></details>':'')+
    '<div class="meta">'+tags.map(v=>'<span>'+esc(v)+'</span>').join("")+'</div>'+
    '<div class="subsection"><h3>'+t("changes")+'</h3><div class="editline"><label class="label" for="detailtier">'+t("tier")+'</label><select class="field" id="detailtier">'+tierOptions(chosen)+'</select>'+
    (r.tier && r.tier!==c.tier?'<span class="caption">'+t("original")+' · '+t(c.tier)+'</span>':'')+'</div>'+
    '<div class="editline"><span class="label">'+t("art")+'</span><button class="button" id="pickicon">'+ic("image")+t("changeart")+'</button>'+
    (r.icon?'<button class="plain" id="reseticon">'+t("restore")+'</button>':'')+'</div><label class="check"><input id="markdelete" type="checkbox" '+(r.deleted?'checked':'')+'>'+t("mark")+'</label>'+
    (isProposal?'<div class="fieldgroup"><button class="plain" id="editproposal">'+t("editprop")+'</button></div>':'')+'</div></section>';
  const right='<section class="reviewside"><h3>'+t("notes")+'</h3><div class="pills" id="notetypes">'+types.map(v=>'<button class="pill" data-type="'+v+'" aria-pressed="'+(d.type===v)+'">'+t(v)+'</button>').join("")+'</div>'+
    '<form id="noteform"><div class="fieldgroup"><textarea id="notetext" required aria-label="'+t("notes")+'" placeholder="'+esc(t(d.type+"Hint"))+'">'+esc(d.text)+'</textarea></div>'+
    '<div class="actions"><select class="field" id="notescope" aria-label="'+t("scope")+'">'+["all",...stages,...(legacyStages.includes(d.scope)?[d.scope]:[])].map(s=>'<option value="'+s+'" '+(s===d.scope?'selected':'')+'>'+t(s==="all"?"allstages":s)+'</option>').join("")+'</select><div class="stackbuttons">'+(d.edit?'<button type="button" id="cancelnote" class="plain">'+t("cancel")+'</button>':'')+
    '<button class="button primary" type="submit">'+(d.edit?t("savenote"):ic("plus")+t("addnote"))+'</button></div></div></form>'+
    '<div class="subsection">'+(r.notes.length?[...r.notes].reverse().map(noteHTML).join(""):'<p class="caption">'+t("notesempty")+'</p>')+'</div></section>';
  const pos=$("detail").scrollTop;
  const alt=c[lang==="en"?"zh":"en"].name;
  $("detail").innerHTML='<header class="dialoghead"><div class="row detailhero">'+art(c,true)+'<div><div class="caption">'+esc(shortId(id))+' · '+t(chosen)+' · '+esc(c[lang].family)+'</div><h2 id="dtitle">'+esc(htmlName(c))+'</h2>'+(alt&&alt!==htmlName(c)?'<p class="caption">'+esc(alt)+'</p>':'')+'</div></div>'+dialogClose("detail")+'</header><div class="detailbody">'+left+right+'</div>';
  if(opening)showDialog("detail");
  $("detail").scrollTop=opening?0:pos;
}
async function changeCard(id,update){
  await write(id,update);
  if($("detail").open && view.open===id)detail(id);
}
function startProposal(id=null){
  editingProposal=id;const p=id?records.get(id).proposal:{tier:"silver",en:{},zh:{}};
  const fields = l=>'<div class="fieldgroup"><label class="label" for="name-'+l+'">'+t("name")+' · '+(l==="en"?"EN":"繁中")+'</label><input class="textbox" id="name-'+l+'" value="'+esc(p[l].name)+'"></div>'+
    '<div class="fieldgroup"><label class="label" for="effect-'+l+'">'+t("description")+' · '+(l==="en"?"EN":"繁中")+'</label><textarea id="effect-'+l+'">'+esc(p[l].effect)+'</textarea></div>';
  const other=lang==="en"?"zh":"en";
  $("proposal").innerHTML='<header class="dialoghead"><h2 id="ptitle">'+t(id?"editprop":"add")+'</h2>'+dialogClose("proposal")+'</header><form id="propform" class="formbody">'+fields(lang)+
    '<details class="altfields" '+(p[other].name||p[other].effect?'open':'')+'><summary>'+t("otherlang")+'</summary>'+fields(other)+'</details><div class="editline"><label class="label" for="proptier">'+t("tier")+'</label><select id="proptier" class="field">'+tierOptions(id?effectiveTier(cardFor(id)):p.tier)+'</select></div>'+
    '<p id="properror" role="alert" class="caption"></p><div class="actions"><button type="button" class="plain" data-close="proposal">'+t("cancel")+'</button><button class="button primary">'+t(id?"saveprop":"create")+'</button></div></form>';
  showDialog("proposal");
}
function selectIcons(){
  $("icons").innerHTML='<header class="dialoghead"><h2 id="ititle">'+t("chooseicon")+'</h2>'+dialogClose("icons")+'</header><div class="formbody"><p class="caption">'+t("iconhelp")+'</p>'+
    '<div class="actions"><label class="search">'+ic("search")+'<input id="iconsearch" type="search" aria-label="'+t("gallerysearch")+'" placeholder="'+t("gallerysearch")+'"></label><button class="button" id="uploadicon">'+ic("up")+t("upload")+'</button></div>'+
    '<input type="file" id="iconfile" accept="image/png,image/jpeg,image/webp" hidden><div class="gallery" id="gallery"></div><p class="caption" id="iconerror" role="alert"></p></div>';
  renderIcons("");showDialog("icons");
}
function renderIcons(query){
  const q=normalize(query),r=records.get(view.open),selected=r?.icon?.asset||(!r?.icon?view.open:null);
  const found=catalog.filter(c=>c.icon && !c.retired && normalize(c.id+" "+c.en.name+" "+c.zh.name).includes(q));
  $("gallery").innerHTML=found.map(c=>'<button class="iconchoice" data-asset="'+c.id+'" aria-pressed="'+(c.id===selected)+'" aria-label="'+esc(t("iconof")+" "+htmlName(c))+'" title="'+esc(htmlName(c))+'"><img alt="" loading="lazy" src="'+c.icon+'">'+c.id+'</button>').join("");
  $("iconerror").textContent=found.length?"":t("empty");
}
async function uploadIcon(file){
  if(!file)return;
  const id=view.open;
  try{
    if(!["image/png","image/jpeg","image/webp"].includes(file.type))throw Error();
    const img=await createImageBitmap(file);
    const canvas=document.createElement("canvas");canvas.width=canvas.height=192;
    const ratio=192/Math.max(img.width,img.height),w=img.width*ratio,h=img.height*ratio;
    canvas.getContext("2d").drawImage(img,(192-w)/2,(192-h)/2,w,h);img.close();
    const data=canvas.toDataURL("image/webp",.9);
    await changeCard(id,r=>{r.icon={data,name:file.name};});$("icons").close();
  }catch{$("iconerror").textContent=t("badimage");}
}
function exportFile(){
  const entries=[...records.values()].filter(changed).map(r=>{
    const c=cardFor(r.id);
    return {...r,catalogName:{en:c.en.name,zh:c.zh.name},baseTier:c.tier};
  });
  const packet={format:"chm-augment-review",version:1,catalog:"alpha"+catalogEdition,exportedAt:stamp(),entries};
  const a=document.createElement("a"),url=URL.createObjectURL(new Blob([JSON.stringify(packet,null,2)],{type:"application/json"}));
  a.href=url;a.download="hextech-augment-review-"+stamp().slice(0,10)+".json";document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);toast(t("exported"));
}
function importRecords(raw){
  if(raw?.format!=="chm-augment-review"||raw.version!==1||!["alpha13","alpha14","alpha15","alpha16","alpha17","alpha18","alpha21","alpha22","alpha23","alpha24","alpha25","alpha26","alpha"+catalogEdition].includes(raw.catalog)||!Array.isArray(raw.entries))throw Error();
  const incoming=new Map(),str=v=>typeof v==="string";
  for(const src of raw.entries){
    if(!src||!str(src.id)||incoming.has(src.id)||!Array.isArray(src.notes))throw Error();
    const r=emptyRecord(src.id), p=src.proposal;
    if(!originals.has(src.id)){
      if(!/^N-[a-f\d-]{36}$/i.test(src.id)||!p||!tiers.includes(p.tier)||!["en","zh"].every(l=>p[l]&&str(p[l].name)&&str(p[l].effect))||!["en","zh"].some(l=>p[l].name.trim()&&p[l].effect.trim()))throw Error();
      r.proposal={tier:p.tier,en:{name:p.en.name,effect:p.en.effect},zh:{name:p.zh.name,effect:p.zh.effect}};
    }else if(p)throw Error();
    if(src.tier){if(!tiers.includes(src.tier))throw Error();r.tier=src.tier;}
    if(src.deleted!==undefined && typeof src.deleted!=="boolean")throw Error();
    if(src.deleted)r.deleted=true;
    if(src.icon){
      if(originals.has(src.icon.asset))r.icon={asset:src.icon.asset};
      else if(str(src.icon.data)&&/^data:image\/(png|webp|jpeg);base64,[a-z0-9+/]+=*$/i.test(src.icon.data))r.icon={data:src.icon.data,name:str(src.icon.name)?src.icon.name:""};
      else throw Error();
    }
    const ids=new Set();
    for(const n of src.notes){
      if(!n||!str(n.id)||ids.has(n.id)||!types.includes(n.type)||!["all",...stages,...legacyStages].includes(n.scope)||!str(n.text)||!n.text.trim()||!str(n.date)||!Number.isFinite(Date.parse(n.date)))throw Error();
      ids.add(n.id);r.notes.push({id:n.id,type:n.type,scope:n.scope,text:n.text,date:n.date});
    }
    if(str(src.updatedAt))r.updatedAt=src.updatedAt;
    if(changed(r))incoming.set(r.id,r);
  }
  return incoming;
}
async function mergeExpansionComments(rows){
  if(!rows.every(row=>originals.get(row?.code)?.expansion && row.name===originals.get(row.code).zh.name && typeof row.comment==="string" && row.comment.trim()))throw Error();
  for(const row of rows){
    await write(row.code,record=>{
      const id="pool-review-"+row.code;
      const note={id,type:"comment",scope:"all",text:row.comment.trim(),date:stamp()};
      const previous=record.notes.findIndex(entry=>entry.id===id);
      if(previous<0)record.notes.push(note);else record.notes[previous]=note;
    });
  }
}
function resetFilters(){Object.assign(view,{tier:"",family:"",turn:"",search:""});}
function menu(open){$("shell").classList.toggle("nav-open",open);$("veil").hidden=!open;}
function syncDraft(){const d=getDraft(view.open);d.text=$("notetext").value;d.scope=$("notescope").value;}
document.addEventListener("click",async evt=>{
  const b=evt.target.closest("button");if(!b)return;
  const ds=b.dataset;
  if(ds.close){$(ds.close).close();return;}
  if(b.id==="lang"){lang=lang==="en"?"zh":"en";try{localStorage.setItem(storageKey+"-lang",lang);}catch{}render();return;}
  if(b.id==="veil"||ds.menu!==undefined){menu(b.id!=="veil");return;}
  if(ds.section||ds.tier){if(ds.section){view.section=ds.section;resetFilters();}else view.tier=view.tier===ds.tier?"":ds.tier;menu(false);render();window.scrollTo(0,0);return;}
  if(b.id==="clear"||ds.reset!==undefined){resetFilters();if(ds.reset!==undefined)view.section="all";render();return;}
  if(ds.file==="export"){await queue;exportFile();menu(false);return;}
  if(ds.file==="import"){$("importfile").click();menu(false);return;}
  if(b.id==="add"){startProposal();return;}
  if(ds.card){detail(ds.card,true);return;}
  if(ds.stage!==undefined){view.stage=Number(ds.stage);render();if($("detail").open)detail(view.open);return;}
  const id=view.open;
  if(ds.type){const d=getDraft(id);d.type=ds.type;detail(id);$("notetext").focus();return;}
  if(ds.editNote){const n=records.get(id).notes.find(n=>n.id===ds.editNote);drafts.set(id,{edit:n.id,type:n.type,scope:n.scope,text:n.text});detail(id);$("notetext").focus();return;}
  if(ds.removeNote){
    if(!confirm(t("removeconfirm")))return;
    if(getDraft(id).edit===ds.removeNote)drafts.delete(id);
    await changeCard(id,r=>{r.notes=r.notes.filter(n=>n.id!==ds.removeNote);});return;
  }
  if(b.id==="cancelnote"){drafts.delete(id);detail(id);return;}
  if(b.id==="pickicon"){selectIcons();return;}
  if(b.id==="reseticon"){await changeCard(id,r=>delete r.icon);return;}
  if(ds.asset){await changeCard(id,r=>{if(ds.asset===id)delete r.icon;else r.icon={asset:ds.asset};});$("icons").close();return;}
  if(b.id==="uploadicon"){$("iconfile").click();return;}
  if(b.id==="editproposal")startProposal(id);
});
document.addEventListener("input",e=>{
  if(e.target.id==="search"){view.search=e.target.value;render();}
  else if(e.target.id==="notetext")syncDraft();
  else if(e.target.id==="iconsearch")renderIcons(e.target.value);
});
document.addEventListener("change",async e=>{
  const x=e.target,id=view.open;
  if(x.id==="family"){view.family=x.value;render();}
  if(x.id==="speed"){speed=Number(x.value);try{localStorage.setItem(storageKey+"-speed",String(speed))}catch{}render();}
  if(x.id==="turnfilter"){view.turn=x.value;render();}
  if(x.id==="detailtier"){const tier=x.value,base=cardFor(id).tier;await changeCard(id,r=>{if(tier===base)delete r.tier;else r.tier=tier;});}
  if(x.id==="markdelete"){const checked=x.checked;await changeCard(id,r=>{if(checked)r.deleted=true;else delete r.deleted;});}
  if(x.id==="notescope")syncDraft();
  if(x.id==="iconfile")await uploadIcon(x.files[0]);
  if(x.id==="importfile" && x.files[0]){
    try{
      const packet=JSON.parse(await x.files[0].text());
      if(Array.isArray(packet)){
        await mergeExpansionComments(packet);
        resetFilters();view.section="reviewed";render();toast(t("imported"));return;
      }
      const incoming=importRecords(packet);
      if(records.size && !confirm(t("replace")))return;
      await write(null,null,incoming);drafts.clear();resetFilters();view.section=incoming.size?"reviewed":"all";render();toast(t("imported"));
    }catch{toast(t("importbad"));}finally{x.value="";}
  }
});
document.addEventListener("submit",async e=>{
  e.preventDefault();
  if(e.target.id==="noteform"){
    const id=view.open;syncDraft();const d={...getDraft(id)};if(!d.text.trim()){$("notetext").focus();return;}
    const note={id:d.edit||uid(),type:d.type,scope:d.scope,text:d.text.trim(),date:stamp()};
    e.submitter && (e.submitter.disabled=true);
    drafts.delete(id);
    await changeCard(id,r=>{const idx=r.notes.findIndex(n=>n.id===note.id);if(idx===-1)r.notes.push(note);else r.notes[idx]=note;});toast(t("written"));
  }
  if(e.target.id==="propform"){
    const p={tier:$("proptier").value};
    for(const l of ["en","zh"])p[l]={name:$("name-"+l).value.trim(),effect:$("effect-"+l).value.trim()};
    if(!["en","zh"].some(l=>p[l].name&&p[l].effect)){$("properror").textContent=t("enterproposal");return;}
    const id=editingProposal||("N-"+uid());
    e.submitter && (e.submitter.disabled=true);
    await write(id,r=>{r.proposal=p;delete r.tier;});
    $("proposal").close();resetFilters();view.section="new";render();detail(id,true);
  }
});
for(const key of ["detail","proposal","icons"]){
  $(key).addEventListener("close",()=>{
    if(key==="detail")view.open=null;
    if(!document.querySelector("dialog[open]"))document.body.classList.remove("noscroll");
  });
}
load().then(()=>{render();if(!storageOK)toast(t("opened"));});
