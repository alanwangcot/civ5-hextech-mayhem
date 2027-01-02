"use strict";
// Player, match and statistics pages. app.js has the shared parts and opens these.
Object.assign(TEXT.zh, {
  stats:"赛事统计", details:"对局数据", ratio:"战损比", destroyed:"摧毁敌方产能", losses:"损失产能", killsLost:"击杀 / 损失单位", hits:"造成 / 承受伤害",
  ratioHelp:"战损比 = 摧毁敌方产能 ÷ 己方损失产能。产能按单位的建造成本计算。因金币赤字解散的单位算己方损失，不算任何人的击杀。",
  sumHelp:"总战损比用各场的产能总和相除，不是各场战损比的平均值。", majorsHelp:"只统计玩家之间的战斗，不含城邦和蛮族，也不含被俘的单位。",
  combat:"战斗", economy:"发展", cities:"城市", population:"人口", techs:"科技", science:"每回合科研", army:"部队（产能）",
  military:"军事产能", other:"其他产能", spentGold:"花费金币", spentFaith:"花费信仰", upgrades:"升级花费", ruins:"遗迹",
  asOf:n => n === null ? "第一回合尚未结束，发展数据为开局时的数值。" : `城市、人口、科技、科研、部队、产能和遗迹截至第 ${n} 回合结束。战斗和花费统计到对局结束。`,
  partial:"这场对局的部分记录缺失，数字可能偏低。", noStats:"这场对局没有详细数据。", oldStats:"旧记分台只记录了胜负，没有详细数据。",
  against:"谁摧毁了谁", againstHelp:"每行玩家摧毁每列玩家的产能，括号内为击杀数。", team:side => side + "合计",
  augments:"海克斯", tiers:["白银", "黄金", "棱彩"], noAugments:"没有记录", pickedMost:"最常选的海克斯", picks:"选取次数", unknownCard:n => `海克斯 ${n}`,
  measured:n => `${n} 场对局有详细数据。旧记分台的对局只计入胜负。`, everyone:"玩家", player:"玩家", matchCount:"对局", averageTurns:"平均结束回合", civsPicked:"文明", noMeasured:"还没有带详细数据的对局。打完一场后会显示在这里。",
});
Object.assign(TEXT.en, {
  stats:"Tournament statistics", details:"Match numbers", ratio:"Loss ratio", destroyed:"Enemy production destroyed", losses:"Production lost", killsLost:"Units killed / lost", hits:"Damage dealt / taken",
  ratioHelp:"Loss ratio = enemy production destroyed ÷ own production lost. A unit counts with its production cost. Units disbanded by a gold deficit are the owner's losses and nobody's kills.",
  sumHelp:"The overall loss ratio divides the sums of all matches. It is not the average of each match's ratio.", majorsHelp:"Only combat between players counts, without city-states, barbarians or captured units.",
  combat:"Combat", economy:"Development", cities:"Cities", population:"Population", techs:"Technologies", science:"Science per turn", army:"Units (production)",
  military:"Military production", other:"Other production", spentGold:"Gold spent", spentFaith:"Faith spent", upgrades:"Upgrade cost", ruins:"Ruins",
  asOf:n => n === null ? "The first turn never ended. Development shows the start of the match." : `Cities, population, technologies, science, units, production and ruins are as turn ${n} ended. Combat and spending run to the end of the match.`,
  partial:"Part of this match's record is missing. The numbers can be too low.", noStats:"This match has no detailed numbers.", oldStats:"The old scorekeeper only recorded who won.",
  against:"Who destroyed whom", againstHelp:"Production of each column's player destroyed by each row's player, with kills in brackets.", team:side => side + " total",
  augments:"Augments", tiers:["Silver", "Gold", "Prismatic"], noAugments:"Not recorded", pickedMost:"Most-picked augments", picks:"Picks", unknownCard:n => `Augment ${n}`,
  measured:n => `${n} ${n === 1 ? "match has" : "matches have"} detailed numbers. Matches from the old scorekeeper only count as won or lost.`, everyone:"Players", player:"Player", matchCount:"Matches", averageTurns:"Average last turn", civsPicked:"Civilizations", noMeasured:"No match with detailed numbers yet. They appear here after the next match.",
});
// What the administrator decided by hand
Object.assign(TEXT.zh, {adjusted:"主办方调整积分", scoreNow:n => `调整后 ${n}`, noResult:"没有胜负，不计分", draw:"平局"});
Object.assign(TEXT.en, {adjusted:"Score changed by the organizer", scoreNow:n => `now ${n}`, noResult:"No result, not scored", draw:"Draw"});
Object.assign(TEXT.zh.reasons, {decided:"主办方判定胜负", stopped:"主办方结束对局", draw:"双方同意平局，不计分"});
Object.assign(TEXT.en.reasons, {decided:"Decided by the organizer", stopped:"Stopped by the organizer", draw:"Agreed draw, not scored"});
TEXT.zh.errors.match_unknown = "没有找到这场对局，可能已被管理员作废。";
TEXT.en.errors.match_unknown = "This match was not found. The administrator may have voided it.";
TEXT.zh.errors.stats_closed = "赛事统计已关闭。";
TEXT.en.errors.stats_closed = "Tournament statistics are closed.";

const whole = value => Math.round(value).toLocaleString("en-US");
const pairOf = (a, b) => whole(a) + " / " + whole(b);
// The same rule and signs as the broadcast in tools/spectator.
const ratioOf = p => p.losses > 0 ? p.destroyed / p.losses : p.destroyed > 0 ? Infinity : null;
function ratioText(p) {
  const n = p && ratioOf(p);
  return n === null || n === undefined ? "–" : n === Infinity ? "∞" : n > 0 && n < .005 ? "<0.01×" : n.toFixed(2) + "×";
}
const note = (...parts) => h("p", {class:"muted note"}, parts.join(lang === "zh" ? "" : " "));
const total = (rows, key) => rows.reduce((sum, row) => sum + (row?.[key] ?? 0), 0);
const matchLink = (id, ...children) => h("a", {class:"person", href:"#/match/" + encodeURIComponent(id)}, ...children);
const civCell = civ => h("span", {class:"row"}, portrait(civ), civName(civ));
const heading = (back, title, ...more) => h("div", {class:"head"}, h("a", {class:"button quiet", href:"#/" + back[0]}, "← " + back[1]), h("h1", {}, title), more);

// The first column stays in place while a phone scrolls the others.
function sheet(heads, rows) {
  return h("div", {class:"scroll sheet"}, h("table", {}, h("thead", {}, h("tr", {}, heads.map(x => h("th", {scope:"col"}, x)))),
    h("tbody", {}, rows.map(row => h("tr", {class:row.kind}, row.cells.map((c, i) => i ? h("td", {}, c) : h("th", {scope:"row"}, c)))))));
}
const sheetRows = rows => rows.map(cells => ({cells}));

function cardChip(id, cards) {
  const [tier, zh, en] = cards[id] ?? [];
  return h("span", {class:"augment" + (tier === undefined ? "" : " tier" + tier), title:t.tiers[tier]}, (lang === "zh" ? zh : en) ?? t.unknownCard(id));
}
function historicPick(id, order, match) {
  const label = [h("small",{},order+1), cardChip(id,match.cards)];
  const effect = match.effects?.[id]?.[lang === "zh" ? 0 : 1];
  if (!effect) return h("span",{class:"row"},label);
  const tier = t.tiers[match.cards[id][0]];
  return h("details",{class:"historic-pick"}, h("summary",{},label),
    h("small",{},tier, lang === "zh" ? " · 当前版本快速速度参考" : " · Current Quick reference"),
    h("p",{},effect));
}
const picksTable = data => sheet([t.augments, t.picks, t.winRate], sheetRows(data.augments.map(row =>
  [cardChip(row.card, data.cards), row.played, rate(row.wins, row.played)])));

function matchView(id) {
  const root = h("div", {class:"stack"});
  $("page").replaceChildren(root);
  return {every:300000, load:() => api("match?id=" + encodeURIComponent(id)), show:m => {
    const size = m.sides[0].length + m.sides[1].length, numbers = m.numbers?.players;
    document.title = `${sizeName(size)} · ${t.title}`;
    root.replaceChildren(...[
      heading(m.custom ? ["", t.back] : ["scores", t.scores], sizeName(size), m.duration > 0 && h("small", {class:"tag"}, t.duration(Math.round(m.duration / 60))), m.custom && h("small", {class:"tag"}, t.custom)),
      matchList([m]),
      m.custom && h("p", {class:"card muted"}, t.unscored),
      !numbers && h("p", {class:"card muted"}, m.reason ? t.noStats : t.oldStats),
      numbers && !m.numbers.whole && h("p", {class:"card down"}, t.partial),
      numbers && matchHistory(m),
      matchExports(m),
    ].filter(Boolean));
  }};
}

function matchOverview(m, numbers) {
  const all = m.sides.flat(), size = all.length;
  // One row for each player, and one for each team of several.
  const rows = cells => m.sides.flatMap((side, i) => {
    const known = side.map(p => numbers[p.id]);
    return [...side.map(p => ({cells:[h("span", {class:"row"}, p.civ && portrait(p.civ), person(p.id, p.name)), ...(numbers[p.id] ? cells([numbers[p.id]]) : [])]})),
      ...(side.length > 1 ? [{kind:"total", cells:[t.team(t.side[i]), ...cells(known)]}] : [])];
  });
  const combat = known => {
    const sum = {destroyed:total(known, "destroyed"), losses:total(known, "losses")};
    return [h("b", {}, ratioText(sum)), whole(sum.destroyed), whole(sum.losses), whole(sum.destroyed - sum.losses), pairOf(total(known, "kills"), total(known, "lost")),
      pairOf(total(known, "damage"), total(known, "received")), ratioText({destroyed:total(known,"damage"), losses:total(known,"received")})];
  };
  const economy = known => [...["cities", "population"].map(k => whole(total(known, k))),
    known.length > 1 ? "" : whole(total(known, "techs")), whole(total(known, "science")), `${whole(total(known, "units"))} (${whole(total(known, "army"))})`,
    rate(total(known, "military"), total(known, "military") + total(known, "other")), ...["military", "other", "gold", "faith", "upgradeGold", "ruins"].map(k => whole(total(known, k)))];
  const hitsOn = (a, b) => numbers[a.id]?.against[b.id];
  return [
    numbers && h("section", {class:"card"}, h("h2", {}, t.combat), sheet([t.player, t.ratio, t.destroyed, t.losses, t.netProduction, t.killsLost, t.hits, t.hpRatio], rows(combat)),
      note(t.ratioHelp, t.majorsHelp)),
    numbers && size > 2 && all.some(p => numbers[p.id]?.kills) && h("section", {class:"card"}, h("h2", {}, t.against), sheet(["", ...all.map(p => p.name)],
      sheetRows(all.map(a => [a.name, ...all.map(b => hitsOn(a, b)?.[1] ? `${whole(hitsOn(a, b)[2])} (${hitsOn(a, b)[1]})` : "–")]))),
      note(t.againstHelp)),
    numbers && h("section", {class:"card"}, h("h2", {}, t.economy),
      sheet([t.player, t.cities, t.population, t.techs, t.science, t.army, t.militaryShare, t.military, t.other, t.spentGold, t.spentFaith, t.upgrades, t.ruins], rows(economy)),
      note(t.asOf(m.numbers.turn))),
    numbers && all.some(p => numbers[p.id]?.augments) && h("section", {class:"card"}, h("h2", {}, t.augments),
      h("div", {class:"picked"}, all.map(p => h("div", {}, h("span", {class:"row"}, p.civ && portrait(p.civ), person(p.id, p.name)),
        h("div", {class:"chips"}, numbers[p.id]?.augments?.length ? numbers[p.id].augments.map((c,i) => historicPick(c,i,m)) : h("small", {}, t.noAugments)))))),
  ].filter(Boolean);
}

// Matches and score changes in one list, newest first.
function historyList(row, id) {
  const adjusted = c => h("article", {class:"game adjusted"}, h("header", {}, h("b", {}, t.adjusted), h("time", {}, stamp(c.time)),
    h("span", {class:"grow"}), change(c.amount), h("small", {}, t.scoreNow(points(c.after)))), h("p", {}, c.reason));
  const rows = [];
  for (let older = row.matches.length; older >= 0; older--) {
    rows.push(...row.changes.filter(c => c.older === older).map(adjusted));
    if (older) rows.push(matchList([row.matches[row.matches.length - older]], id));
  }
  return h("div", {class:"games"}, rows);
}

function playerView(id) {
  const root = h("div", {class:"stack"});
  $("page").replaceChildren(root);
  return {every:30000, load:() => api("player?id=" + encodeURIComponent(id)), show:row => {
    document.title = `${row.name} · ${t.title}`;
    const sum = row.total, tiles = facts => h("div", {class:"tiles"}, facts.map(([label, value]) => h("div", {class:"card"}, h("small", {}, label), h("strong", {}, value))));
    const results = (label, rows, name) => sheet([label, t.record, t.winRate, t.ratio], sheetRows(rows.map(r =>
      [name(r), t.winLoss(r.wins, r.played - r.wins), rate(r.wins, r.played), ratioText(r.measured ? r : null)])));
    root.replaceChildren(...[
      heading(["scores", t.scores], row.name, row.host && h("small", {class:"tag"}, t.organizer)),
      tiles([[t.score, points(row.score)], [t.rank, row.rank ?? "–"], [t.record, t.winLoss(row.wins, row.losses)], [t.winRate, rate(row.wins, row.played)]]),
      !row.host && !row.rank && !row.removed && h("p", {class:"muted"}, t.unranked(row.needed - row.teamPlayed)),
      sum.measured > 0 && tiles([[t.ratio, ratioText(sum)], [t.destroyed + " / " + t.losses, pairOf(sum.destroyed, sum.losses)],
        [t.killsLost, pairOf(sum.kills, sum.lost)], [t.hits, pairOf(sum.damage, sum.received)]]),
      sum.measured > 0 && note(t.ratioHelp, t.sumHelp, t.measured(sum.measured)),
      row.sizes.length > 0 && h("div", {class:"split"}, h("section", {class:"card"}, h("h2", {}, t.bySize), results(t.size, row.sizes, r => sizeName(r.size))),
        h("section", {class:"card"}, h("h2", {}, t.byCiv), row.civs.length ? results(t.civ, row.civs, r => civCell(r.civ)) : h("p", {class:"muted"}, t.noCivs))),
      row.augments.length > 0 && h("section", {class:"card"}, h("h2", {}, t.pickedMost), picksTable(row)),
      h("section", {class:"card"}, h("h2", {}, t.history), row.matches.length + row.changes.length ? historyList(row, id) : h("p", {class:"empty"}, t.noGames)),
    ].filter(Boolean));
  }};
}

function statsView() {
  const root = h("div", {class:"stack"});
  $("page").replaceChildren(root);
  return {every:60000, load:() => api("stats"), show:data => {
    document.title = `${t.stats} · ${t.title}`;
    const order = r => ratioOf(r) ?? -1;
    const players = data.players.sort((a, b) => order(a) === order(b) ? b.destroyed - a.destroyed : order(b) - order(a));
    root.replaceChildren(...[
      heading(["scores", t.scores], t.stats),
      h("section", {class:"card"}, h("h2", {}, t.everyone), players.length ? sheet([t.player, t.ratio, t.destroyed, t.losses, t.killsLost, t.hits, t.matchCount], sheetRows(players.map(r =>
        [person(r.player, r.name), h("b", {}, ratioText(r)), whole(r.destroyed), whole(r.losses), pairOf(r.kills, r.lost), pairOf(r.damage, r.received), r.measured])))
        : h("p", {class:"empty"}, t.noMeasured),
        players.length > 0 && note(t.ratioHelp, t.sumHelp, t.majorsHelp, t.measured(data.measured))),
      data.sizes.length > 0 && h("div", {class:"split"},
        h("section", {class:"card"}, h("h2", {}, t.bySize), sheet([t.size, t.matchCount, t.averageTurns], sheetRows(data.sizes.map(r =>
          [sizeName(r.size), r.played, r.timed ? whole(r.turns / r.timed) : "–"])))),
        h("section", {class:"card"}, h("h2", {}, t.civsPicked), data.civs.length ? sheet([t.civ, t.matchCount, t.winRate, t.ratio], sheetRows(data.civs.map(r =>
          [civCell(r.civ), r.played, rate(r.wins, r.played), ratioText(r.measured ? r : null)]))) : h("p", {class:"muted"}, t.noCivs))),
      data.augments.length > 0 && h("section", {class:"card"}, h("h2", {}, t.pickedMost), picksTable(data)),
    ].filter(Boolean));
  }};
}
