// Copyright (c) 2027 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
"use strict";

Object.assign(TEXT.zh, {duration:n => "用时 " + n + " 分钟", militaryShare:"军事产能占比", netProduction:"净战果（产能）", hpRatio:"伤害比"});
Object.assign(TEXT.en, {duration:n => n + " min elapsed", militaryShare:"Military share", netProduction:"Net production destroyed", hpRatio:"HP ratio"});

// Index transactions once in turn order. Production and ruins in a stored frame are already cumulative.
// A concession can follow combat on a turn for which the cities have no closing snapshot yet.
function matchFrames(match) {
  const {players, frames, events} = match.report;
  const totals = Object.fromEntries(Object.values(players).map(id => [id, {
    damage:0, received:0, kills:0, lost:0, destroyed:0, losses:0, deficit:0, deficitLost:0,
    spent:0, faithSpent:0, upgradeGold:0, upgrades:0
  }]));
  let next = 0;
  const last = Math.max(match.turn, events.at(-1)?.turn ?? 0);
  const snapshots = frames.slice();
  if (last > frames.at(-1).turn) snapshots.push({...frames.at(-1), turn:last, open:true});
  return snapshots.map(frame => {
    while (next < events.length && events[next].turn <= frame.turn) {
      const e = events[next++], p = totals[players[e.player]], target = totals[players[e.target]];
      if (!p) continue;
      if (e.event === "damage") {
        p.damage += e.damage;
        if (target) target.received += e.damage;
        if (e.kill) {
          p.kills++;
          p.destroyed += e.fullValue;
          if (target) { target.lost++; target.losses += e.fullValue; }
        }
      } else if (e.event === "deficit") {
        p.deficitLost++;
        p.deficit += e.fullValue;
        p.lost++;
        p.losses += e.fullValue;
      } else if (e.event === "faith") p.faithSpent += e.amount;
      else if (e.event === "gold") {
        p.spent += e.amount;
        if (e.kind === "upgrade" && e.amount > 0) { p.upgradeGold += e.amount; p.upgrades++; }
      }
    }
    const rows = {};
    for (const [seat, p] of Object.entries(frame.seats)) {
      const id = players[seat], sum = totals[id];
      if (!sum) continue;
      const forces = Object.values(p.forces), made = p.military + p.other;
      rows[id] = {...p, ...sum, net:sum.destroyed - sum.losses, share:made ? 100 * p.military / made : null,
        made, production:total(p.cities,"production"), pop:total(p.cities,"population"), cityCount:p.cities.length,
        techCount:p.techs.length, army:total(forces,"value"), units:total(forces,"count"), gpp:total(p.greatPeople || [],"rate")};
    }
    return {turn:frame.turn, open:frame.open || match.numbers.turn === null, rows, events:next};
  });
}

// A tab change keeps the selected player and turn. The overview and augment list always describe the finished match.
function matchHistory(match) {
  const people = match.sides.flat(), overall = matchOverview(match, match.numbers.players);
  if (!match.report?.frames.length) return h("div", {class:"stack"}, overall);
  const say = (zh,en) => lang === "zh" ? zh : en;
  const labels = {
    overview:say("总览","Overview"), combat:t.combat, production:say("产能","Production"),
    economy:say("经济","Economy"), empire:say("帝国","Empire"), graphs:say("趋势","Graphs"), augments:t.augments
  };
  const fields = {
    science:t.science, techCount:t.techs, production:say("每回合产能","Production per turn"), share:t.militaryShare,
    military:t.military, other:t.other, made:say("累计产能","Total production"), pop:t.population, cityCount:t.cities,
    gold:say("国库","Treasury"), gpt:say("每回合净收入","Net gold per turn"), spent:t.spentGold, upgradeGold:t.upgrades,
    faith:say("信仰","Faith"), fpt:say("每回合信仰","Faith per turn"), faithSpent:t.spentFaith, gpp:say("每回合伟人点","Great Person points per turn"),
    army:say("军队价值","Army value"), units:say("军事单位","Military units"), damage:say("造成伤害","Damage dealt"),
    received:say("承受伤害","Damage received"), destroyed:t.destroyed, losses:t.losses, net:t.netProduction,
    deficit:say("赤字损失产能","Production lost to deficits"), ruins:t.ruins
  };
  const turnLabel = n => say("第 " + n + " 回合","Turn " + n);
  const fmt = v => v == null ? "–" : v.toLocaleString("en-US", {maximumFractionDigits:2});
  const progress = (a,b) => fmt(a) + " / " + fmt(b);
  const percent = (a,b) => b > 0 ? fmt(100 * a / b) + "%" : "–";
  const ratio = (a,b) => ratioText({destroyed:a, losses:b});
  const section = (label, ...body) => h("section",{class:"card report-section"}, h("h2",{},label), ...body);
  const empty = () => note(say("没有相应记录。","No entries in this range."));
  const list = (headers, rows) => rows.length ? sheet(headers, sheetRows(rows)) : empty();
  const unit = say("单位","Unit"), city = say("城市","City");
  const user = p => h("span",{class:"row"}, p.civ && portrait(p.civ), person(p.id,p.name));
  const name = id => people.find(p => p.id === id)?.name;
  const frames = matchFrames(match), seats = match.report.players;
  let tab = "overview", index = frames.length - 1, period = 0, selected = "", metric = "science";
  const last = frames.length - 1, pages = h("div",{class:"stack"}), turnText = h("output");
  const choose = (label, values, current, change) => h("select",{"aria-label":label, onchange:e => {
    change(e.target.value);
    render();
  }}, values.map(([key,text]) => h("option",{value:key,selected:key === current},text)));
  const tabs = h("div",{class:"report-tabs"}, Object.entries(labels).map(([key,label]) =>
    button(label, () => {tab = key; render();}, "quiet small", {"data-report":key})));
  const teams = match.sides.flatMap((side,i) => side.length > 1 && side.length < people.length ? [["side" + i,t.side[i]]] : []);
  const players = choose(t.player, [["",say("所有玩家","All players")], ...teams, ...people.map(p => [p.id,p.name])], "", id => selected = id);
  const modes = h("div",{class:"report-tabs"},
    [[0,say("累计","All turns")],[10,say("最近十回合","Last 10")],[1,say("本回合","This turn")]].map(([n,label]) =>
      button(label, () => {period=n; render();}, "quiet small", {"data-period":n})));
  const range = h("input",{type:"range", min:0, max:last, value:last, "aria-label":say("回合","Turn"),
    oninput:e => { index = Number(e.target.value); render(); }});
  const turns = h("div",{class:"report-turns"},turnText,range,
    button(say("末回合","End"), () => {range.value = index = last; render();}, "quiet small"));
  const toolbar = h("div",{class:"card report-toolbar"},tabs,h("div",{class:"report-filter"},players,modes),turns);
  const root = h("div",{class:"stack match-report"},toolbar,pages);
  let names = {}, requested = false;
  const label = (kind,id) => id == null || id < 0 ? "–" : names[kind]?.[id] ?? kind + " #" + id;
  const cityName = c => names.cities?.[c.nameKey] || c.name;
  function loadNames() {
    if (requested) return;
    requested = true;
    fetch("/live/names-" + lang + ".json").then(r => r.ok ? r.json() : null).then(book => {
      if (book && root.isConnected) { names = book.names; render(); }
    }).catch(() => {}); // Object IDs are still usable without the optional picture and name pack.
  }

  function render() {
    const overview = tab === "overview", fixed = overview || tab === "augments";
    const history = ["combat","production","economy"].includes(tab);
    for (const b of tabs.children) b.setAttribute("aria-pressed",String(b.dataset.report === tab));
    for (const b of modes.children) b.setAttribute("aria-pressed",String(+b.dataset.period === period));
    players.parentNode.hidden = overview;
    modes.hidden = !history;
    turns.hidden = fixed;
    if (overview) { pages.replaceChildren(...overall); return; }
    const frame = frames[index], rows = frame.rows;
    const chosen = selected.startsWith("side") ? match.sides[Number(selected.slice(4))] :
      people.filter(p => !selected || p.id === selected);
    const ids = chosen.filter(p => fixed || rows[p.id]);
    const parts = [];
    turnText.textContent = turnLabel(frame.turn);
    range.setAttribute("aria-valuetext",turnText.textContent);
    const start = period ? frame.turn - period + 1 : frames[0].turn;
    const before = frames.findLast(f => f.turn < start);
    const delta = (id,k) => rows[id][k] - (before?.rows[id]?.[k] ?? 0);
    const events = match.report.events.slice(before?.events || 0,frame.events);
    const mine = e => ids.some(p => seats[e.player] === p.id);
    if (frame.open && !fixed) parts.push(note(t.asOf(match.numbers.turn)));
    if (tab === "combat") {
      const battle = ids.map(p => {
        const d = k => delta(p.id,k);
        return [user(p), ratio(d("destroyed"),d("losses")), fmt(d("destroyed")), fmt(d("losses")), fmt(d("net")),
          progress(d("kills"),d("lost")), progress(d("damage"),d("received")), ratio(d("damage"),d("received")), fmt(d("deficit"))];
      });
      parts.push(section(t.combat,list([t.player,t.ratio,t.destroyed,t.losses,t.netProduction,t.killsLost,t.hits,t.hpRatio,fields.deficit],battle),
        note(t.ratioHelp,t.majorsHelp)));
      const byPair = [];
      for (const a of ids) for (const b of people) {
        if (a.id === b.id) continue;
        const vs = (x,y) => events.filter(e => e.event === "damage" && seats[e.player] === x.id && seats[e.target] === y.id);
        const attack = vs(a,b), defense = vs(b,a);
        if (!attack.length && !defense.length) continue;
        const cost = hits => total(hits.filter(e => e.kill),"fullValue");
        byPair.push([a.name, b.name, progress(total(attack,"damage"),total(defense,"damage")),
          progress(attack.filter(e => e.kill).length,defense.filter(e => e.kill).length),
          fmt(cost(attack)), fmt(cost(defense)),ratio(cost(attack),cost(defense))]);
      }
      parts.push(section(t.against,list([t.player,say("对手","Opponent"),t.hits,t.killsLost,t.destroyed,t.losses,t.ratio],byPair)));
      const deficit = events.filter(e => mine(e) && e.event === "deficit");
      if (deficit.length) {
        loadNames();
        parts.push(section(fields.deficit,list([say("回合","Turn"),t.player,unit,t.losses],deficit.map(e =>
          [e.turn,name(seats[e.player]),label("unit",e.unit),fmt(e.fullValue)]))));
      }
    }
    if (tab === "production") {
      parts.push(section(labels.production, h("div",{class:"report-splits"},ids.map(p => {
        const m = delta(p.id,"military"), o = delta(p.id,"other");
        return h("div",{},h("div",{class:"row"},user(p),h("span",{class:"grow"}),h("strong",{},percent(m,m+o))),
          m+o > 0 ? h("progress",{value:m, max:m+o, "aria-label":t.militaryShare}) :
            h("div",{class:"report-empty-bar"}),
          h("div",{class:"report-amounts"}, h("span",{},t.military + "  " + fmt(m)), h("span",{},t.other + "  " + fmt(o)),
            h("span",{},fields.made + "  " + fmt(m+o))));
      })), note(say("军事产能占比按实际投入军事单位的产能除以全部投入计算。购买和免费获得的单位不计入产能。",
        "Military share divides production applied to military units by all applied production. Purchases and free units are excluded."))));
    }
    if (tab === "economy") {
      loadNames();
      parts.push(section(labels.economy,list([t.player,fields.gold,fields.gpt,t.spentGold,fields.faith,fields.fpt,t.spentFaith,
        say("升级次数","Paid upgrades"),t.upgrades],ids.map(p => {
          const r = rows[p.id], d = k => delta(p.id,k);
          return [user(p),fmt(r.gold),fmt(r.gpt),fmt(d("spent")),fmt(r.faith),fmt(r.fpt),fmt(d("faithSpent")),fmt(d("upgrades")),fmt(d("upgradeGold"))];
        }))));
      const entries = events.filter(e => mine(e) && ["gold","faith"].includes(e.event)).reverse();
      parts.push(section(say("支出明细","Spending ledger"),list([say("回合","Turn"),t.player,say("用途","Purchase"),city,t.spentGold,t.spentFaith],
        entries.map(e => {
          const id = seats[e.player], c = rows[id]?.cities.find(c => c.id === e.city);
          const item = e.item >= 0 ? label(e.kind === "upgrade" ? "unit" : e.kind,e.item) : e.kind;
          return [e.turn,name(id),e.label || (e.kind === "upgrade" ? say("升级 · ","Upgrade · ") : "") + item,
            c ? cityName(c) : "–", e.event === "gold" ? fmt(e.amount) : "–",e.event === "faith" ? fmt(e.amount) : "–"];
        }))));
    }
    if (tab === "empire") {
      loadNames();
      for (const p of ids) {
        const r = rows[p.id], details = [];
        const cityById = id => r.cities.find(c => c.id === id);
        const research = r.research >= 0 ? label("tech",r.research) + " · " + progress(r.researchProgress,r.researchCost) : "–";
        const beliefs = new Set([r.pantheon,...(r.beliefs || [])].filter(x => x >= 0));
        const facts = [
          [t.population,fmt(r.pop)], [fields.production,fmt(r.production)], [t.science,fmt(r.science)],
          [say("在研科技","Research"),research], [fields.ruins,r.ruins], [fields.army,fmt(r.army)],
          [say("宗教","Religion"),r.religionName || label("religion",r.religion)],
          [say("信条","Beliefs"),Array.from(beliefs,id => label("belief",id)).join(" · ") || "–"]
        ];
        details.push(h("div",{class:"report-facts"}, facts.map(([key,val]) => h("div",{},h("small",{},key),h("strong",{},val)))));
        details.push(h("details",{},h("summary",{},t.techs + " · " + r.techCount),
          h("p",{},r.techs.map(n => label("tech",n)).join(" · "))));
        details.push(h("h3",{},t.cities + " · " + r.cities.length),
          list([city,t.population,say("粮食盈余","Food surplus"),fields.production,say("在建","Building"),say("进度","Progress")],
            r.cities.map(c => [(c.capital ? "★ " : "") + cityName(c),c.population,fmt(c.surplus),fmt(c.production),label(c.kind,c.item),
              c.cost > 0 ? progress(c.progress,c.cost) : "–"])));
        details.push(h("h3",{},fields.units + " · " + r.units),list([unit,say("数量","Count"),"HP",say("近战力","Melee strength"),
          say("远程战力","Ranged strength"),fields.army],Object.entries(r.forces).map(([key,f]) =>
          [label("unit",key),f.count,progress(f.hp,f.maxHp),fmt(f.strength),fmt(f.ranged),fmt(f.value)])));
        if (r.greatPeople?.length) details.push(h("h3",{},say("伟人","Great People")),
          list([unit,city,say("进度","Progress"),fields.gpp,say("剩余回合","Turns left")],r.greatPeople.map(g =>
            [label("unit",g.type),cityById(g.city) ? cityName(cityById(g.city)) : "–",progress(g.points,g.threshold),fmt(g.rate),fmt(g.turns)])));
        parts.push(section(user(p),...details));
      }
    }
    if (tab === "graphs") {
      const metricLabel = say("指标","Metric");
      parts.push(section(labels.graphs, choose(metricLabel,Object.entries(fields),metric,m => metric=m),
        historyPlot(frames,ids,metric,fields[metric],index,fmt,n => {range.value = index = n; render();})));
    }
    if (tab === "augments") {
      parts.push(section(t.augments,h("div",{class:"picked"},ids.map(p => {
        const cards = match.numbers.players[p.id]?.augments;
        return h("div",{},user(p),h("div",{class:"chips"},cards?.length ? cards.map((id,i) =>
          h("span",{class:"row"},h("small",{},i+1),cardChip(id,match.cards))) :
          h("small",{},cards ? say("未选择海克斯","No picks") : t.noAugments)));
      }))));
    }
    pages.replaceChildren(...parts);
  }
  render();
  return root;
}

function historyPlot(frames,people,key,title,index,format,select) {
  const colors = ["#7bd8d3","#efb077","#bda5ff","#98d077","#ed879b","#74bcff","#eedb69","#ed9cd7"];
  const svg = (tag,props,...children) => {
    const n = document.createElementNS("http://www.w3.org/2000/svg",tag);
    for (const [k,v] of Object.entries(props)) n.setAttribute(k,v);
    n.append(...children);
    return n;
  };
  const first = frames[0].turn, last = frames.at(-1).turn;
  const compact = matchMedia("(max-width:700px)").matches;
  const series = people.map(p => frames.map(f => f.rows[p.id]?.[key]));
  const points = series.flat().filter(Number.isFinite);
  const lo = Math.min(0,...points), hi = key === "share" ? 100 : Math.max(1,...points);
  const width = compact ? 470 : 910, right = width-23, length = right-75;
  const x = n => 75 + length * (n-first) / (last-first || 1), y = n => 20 + 259 * (hi-n)/(hi-lo);
  const grid = [], lines = [], badges = [];
  for (let i=0;i<=4;i++) {
    const value = lo + (hi-lo) * i/4, turn = Math.round(first + (last-first)*i/4);
    grid.push(svg("line",{x1:75,y1:y(value),x2:right,y2:y(value),stroke:"#344b59"}),
      svg("text",{x:65,y:y(value)+5,"text-anchor":"end"},format(value)));
    if (i===0 || last-first >= 4 || i===4 && first !== last)
      grid.push(svg("text",{x:x(turn),y:304,"text-anchor":"middle"},String(turn)));
  }
  people.forEach((p,i) => {
    const values = series[i], value = values[index], color = colors[i % colors.length];
    let d = "";
    values.forEach((v,j) => {
      if (Number.isFinite(v)) d += (Number.isFinite(values[j-1]) ? "L" : "M") + x(frames[j].turn) + " " + y(v);
    });
    lines.push(svg("path",{d,fill:"none",stroke:color,"stroke-width":3,"stroke-linejoin":"round"}));
    if (Number.isFinite(value)) lines.push(svg("circle",{cx:x(frames[index].turn),cy:y(value),r:5,fill:color}));
    badges.push(h("span",{class:"row"},svg("svg",{width:12,height:12},svg("circle",{cx:6,cy:6,r:5,fill:color})),
      p.name,h("strong",{},format(value)+(key === "share" && value != null ? "%" : ""))));
  });
  const marker = x(frames[index].turn);
  const graph = svg("svg",{viewBox:"0 0 " + width + " 320",role:"img","aria-label":title},...grid,
    svg("line",{x1:marker,x2:marker,y1:20,y2:279,stroke:"#ddd","stroke-dasharray":"4 4"}),...lines);
  graph.addEventListener("click",event => {
    const r = graph.getBoundingClientRect(), target = first + ((event.clientX-r.left)*width/r.width-75)*(last-first)/length;
    select(frames.reduce((best,f,i) => Math.abs(f.turn-target) < Math.abs(frames[best].turn-target) ? i : best,0));
  });
  return h("div",{class:"report-plot"},graph,h("div",{class:"report-legend"},badges));
}
