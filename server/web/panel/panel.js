"use strict";
// custom.js brings the settings forms of the site. This page is always in Chinese.
const lang = "zh", t = TEXT[lang];
let civs = {};
const $ = id => document.getElementById(id);
const STATES = {open:"等待玩家", draft:"选择文明", ready:"等待开局", playing:"对局中", aside:"已保存"};
const ERRORS = {signed_out:"登录已失效。请重新双击桌面上的管理快捷方式。", too_many_bans:"禁用太多，剩下的文明不够分配。",
  drive_missing:"请先挂载数据盘并重新运行磁盘检查。尚未启用录像备份。",
  room_unknown:"房间已经关闭。", not_member:"这名玩家已不在房间里。", invite_unknown:"邀请码已被使用或撤销。",
  bad_file:"这个文件不是记分台的备份，或内容有误。", same_match:"这两个名字在同一场比赛里出现过，不能是同一个人。",
  room_moved_on:"房间状态刚刚变了，请再看一眼。", match_busy:"对局还没准备好，请稍后再试。", too_many_players:"房间里的人数超过了这个规模。",
  no_sides:"这场对局还没分出两方，只能不计胜负地结束。", amount:"分数需要在 0.1 到 10000 之间，最多一位小数。", reason:"请写 1 到 100 个字的原因。",
  minimum:"这名玩家已经是最低的 950 分，不能再扣。", ended:"结束时间不能在将来，也不能早于 2025 年。", teams:"双方人数必须相同，每方 1 到 4 人。",
  no_augments:"这场对局不能修改海克斯。只有海斗的比赛对局可以。", twice:"同一名玩家选了两次。", added_player:"补录的对局里有这份备份没有的玩家，所以没有导入。"};
let state = null, fresh = [], secret = null, note = "", count = 5, backup = null, adjust = {player:"", amount:"", reason:""};

// All text goes in through text nodes, never as markup.
function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props ?? {})) {
    if (value === undefined || value === false || value === null) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "class") el.className = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  el.append(...children.flat().filter(c => c !== null && c !== undefined && c !== false));
  return el;
}
const button = (label, onclick, kind = "", more = {}) => h("button", {type:"button", class:kind, onclick, ...more}, label);
const civName = civ => civs[civ]?.zh ?? civ;
function portrait(civ) {
  const el = h("span", {class:"portrait"}, h("b", {}, civName(civ).slice(0, 1))), img = h("img", {src:`/civ/${civ}.png`, alt:"", width:44, height:44});
  img.addEventListener("error", () => img.remove());
  el.append(img);
  return el;
}
const explain = error => error.message;
const signedOut = () => say(ERRORS.signed_out);
const when = seconds => seconds ? new Date(seconds * 1000).toLocaleString("zh-CN", {dateStyle:"short", timeStyle:"short"}) : "从未";
const pretty = code => code.match(/.{4}/g).join("-");
const table = (heads, rows) => h("table", {}, h("thead", {}, h("tr", {}, heads.map(x => h("th", {}, x)))),
  h("tbody", {}, rows.map(cells => h("tr", {}, cells.map(c => h("td", {}, c))))));

async function api(path, body) {
  const answer = await fetch("/api/" + path, body === undefined ? {} :
    {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)});
  const value = await answer.json();
  if (!answer.ok) throw Object.assign(new Error(ERRORS[value.error] ?? t.errors[value.error] ?? "操作没有完成。"), {code:value.error});
  return value;
}
function say(text) {
  $("toast").textContent = text;
  clearTimeout(say.timer);
  say.timer = setTimeout(() => { $("toast").textContent = ""; }, 6000);
}
async function act(path, body, done) {
  try {
    const value = await api(path, body);
    done?.(value);
    // An action in a room leaves the rest of the page alone.
    await (path.startsWith("rooms/") ? refreshRooms(true) : reload());
  } catch (error) { say(error.message); }
}
function ask(question, detail, onyes) {
  const box = h("dialog", {}, h("h2", {}, question), h("p", {}, detail), h("div", {class:"row"},
    button("取消", () => box.close()), button("确定", () => { box.close(); onyes(); }, "danger")));
  box.addEventListener("close", () => box.remove());
  document.body.append(box);
  box.showModal();
}

function invites() {
  const unused = state.invites.filter(i => !i.player), used = state.invites.filter(i => i.player);
  const number = h("input", {type:"number", min:1, max:50, value:count, "aria-label":"数量", oninput:e => { count = Number(e.target.value); }});
  const label = h("input", {maxlength:60, value:note, placeholder:"备注，例如：周六赛", "aria-label":"备注", oninput:e => { note = e.target.value; }});
  return h("section", {}, h("h2", {}, "邀请码"), h("div", {class:"row"}, number, label,
      button("生成邀请码", () => act("invites", {count, note}, value => { fresh = value.codes; }), "primary")),
    fresh.length > 0 && h("div", {class:"fresh"}, h("p", {}, "新邀请码。每个只能注册一个账号。"),
      fresh.map(code => h("span", {class:"code"}, pretty(code)))),
    h("h3", {}, `未使用 ${unused.length}`), unused.length > 0 && table(["邀请码", "备注", "生成时间", ""], unused.map(i =>
      [h("span", {class:"code"}, pretty(i.code)), i.note, when(i.created), button("撤销", () => act("invites/revoke", {code:i.code}), "danger")])),
    used.length > 0 && h("details", {}, h("summary", {}, `已使用 ${used.length}`),
      table(["玩家", "备注", "注册时间"], used.map(i => [i.player, i.note, when(i.used)]))));
}

function players() {
  return h("section", {}, h("h2", {}, `玩家 ${state.players.length}`),
    secret && h("div", {class:"fresh"}, h("p", {}, `${secret.name} 的重置码，24 小时内有效，只显示这一次。登录用户名：${secret.username}`), h("span", {class:"code"}, pretty(secret.code))),
    state.players.length > 0 && table(["显示名字", "用户名", "注册时间", "最近使用", "身份", ""], state.players.map(p => [
      h("b", {}, p.name), p.username, when(p.created), when(p.seen), p.disabled ? "已停用" : p.host ? "主办方，不参与排名" : "选手",
      h("div", {class:"row"},
        button("重置密码", () => act("players/reset", {player:p.id}, value => { secret = {name:p.name, username:p.username, code:value.code}; })),
        button("改名", () => rename(p)),
        button(p.host ? "改为选手" : "设为主办方", () => act("players/update", {player:p.id, host:!p.host, disabled:Boolean(p.disabled)})),
        button(p.disabled ? "恢复" : "停用", () => {
          const send = () => act("players/update", {player:p.id, host:Boolean(p.host), disabled:!p.disabled});
          p.disabled ? send() : ask(`停用 ${p.name}？`, "这名玩家会立即退出登录，直到你恢复账号。", send);
        }, "danger"))])));
}

function rename(p) {
  const input = value => h("input", {value, maxlength:32, required:true, autocomplete:"off", spellcheck:"false"});
  const name = input(p.name), username = input(p.username), error = h("p", {class:"error", role:"alert"});
  const box = h("dialog", {}, h("h2", {}, `修改 ${p.name} 的名字`), h("form", {class:"names", onsubmit:async event => {
    event.preventDefault();
    try {
      await api("players/names", {player:p.id, name:name.value, username:username.value});
      box.close();
      await reload();
      say("名字已修改。");
    } catch (failure) { error.textContent = failure.message; }
  }}, h("label", {}, "显示名字", name, h("small", {}, "其他玩家看到的名字。正在进行的对局从下一张地图开始显示。")),
  h("label", {}, "用户名", username, h("small", {}, "玩家用它登录。修改后请告诉这名玩家。密码不变。")), error,
  h("div", {class:"row"}, button("取消", () => box.close()), h("button", {class:"primary"}, "保存"))));
  box.addEventListener("close", () => box.remove());
  document.body.append(box);
  box.showModal();
}

// A room and its match. Settings belong to the next map. Orders and the timer reach the running match at once.
const teamName = size => `${size / 2}v${size / 2}`;
const TIMERS = ["auto", 0, 30, 45, 60, 90, 120, 180, 240, 300, 600];
const change = (r, kind, value) => api("rooms/change", {code:r.code, kind, value}).then(() => refreshRooms(true));
const control = (r, kind, seat) => act("rooms/control", {code:r.code, kind, seat}, () => say("已发送给对局。"));
const names = (r, seats) => seats.map(seat => player(r, seat)).join("、");
const player = (r, seat) => r.members.find(m => m.id === r.match.seats[seat])?.name ?? `玩家 ${seat + 1}`;

function timerChoice(r, settings) {
  const now = settings.timer, choices = TIMERS.filter(v => v !== "auto" || settings.speed !== "GAMESPEED_MARATHON");
  return h("label", {class:"row"}, "回合计时 ", h("select", {"data-key":"timer" + r.code, onchange:e => act("rooms/timer",
    {code:r.code, seconds:e.target.value === "auto" ? "auto" : Number(e.target.value)}, () => say("回合计时已修改。"))},
    (choices.includes(now) ? choices : [now, ...choices]).map(v => h("option", {value:v, selected:v === now}, timerName(v)))));
}

function endForm(r) {
  const m = r.match, sides = m.sides, note = r.custom ? "自定义对局不计入积分。" : "判定胜负后照常计入积分，之后可以在积分里改为不计分。";
  const options = sides ? sides.map((side, i) => [side[0], `${t.side[i]}获胜：${names(r, side)}`])
    : r.state === "playing" ? m.seats.map((_, seat) => [seat, `${player(r, seat)} 所在的一方获胜`]) : [];
  let chosen;
  const end = button("结束对局", () => { box.close(); control(r, "end", chosen); }, "danger", {disabled:true});
  const box = h("dialog", {}, h("h2", {}, `判定胜负或结束对局 ${r.code}`), h("p", {}, "对局立即结束，不能撤销。", note),
    h("div", {class:"options"}, [...options, [null, "没有胜负，不计分"]].map(([seat, text]) => h("label", {},
      h("input", {type:"radio", name:"winner", onchange:() => { chosen = seat; end.disabled = false; }}), text))),
    h("div", {class:"row"}, button("取消", () => box.close()), end));
  box.addEventListener("close", () => box.remove());
  document.body.append(box);
  box.showModal();
}

// The turns on which augment rounds open on Quick, and the length of each speed. Quick is 67 percent of Standard.
const ROUNDS = [0, 10, 25, 40, 60, 85, 110, 130], PERCENT = {GAMESPEED_QUICK:67, GAMESPEED_STANDARD:100, GAMESPEED_EPIC:150, GAMESPEED_MARATHON:300};
const TIERS = ["silver", "gold", "prismatic"];
const cardName = id => setup.cards[id] ? `${setup.cards[id][3]} ${setup.cards[id][1]}` : `海克斯 ${id}`;
function roundNow(r) {
  const percent = PERCENT[r.match.terms.settings.speed] ?? 67;
  return Math.max(1, ROUNDS.filter(turn => Math.floor((turn * percent + 33) / 67) <= (r.match.status?.turn ?? 0)).length);
}

// Who holds which augment, as the server's game last reported it. The game decides whether a change is possible.
function augmentForm(code) {
  const current = () => state.rooms.find(r => r.code === code), first = current();
  const held = h("div"), log = h("ul", {class:"orders"}), error = h("p", {class:"error", role:"alert"});
  const seat = h("select", {"aria-label":"玩家"}, first.match.seats.map((_, i) => h("option", {value:i}, player(first, i))));
  const power = h("select", {"aria-label":"效果"}, ROUNDS.map((_, i) => h("option", {value:i + 1, selected:i + 1 === roundNow(first)}, `按第 ${i + 1} 轮的效果`)));
  const list = h("select", {size:8, "aria-label":"海克斯", required:true});
  const search = h("input", {type:"search", placeholder:"编号或名字，例如 S60", "aria-label":"查找海克斯", autocomplete:"off", spellcheck:"false", oninput:find});
  function find() {
    const wanted = search.value.trim().toLowerCase();
    const rows = Object.entries(setup.cards).filter(([, [, zh, en, code]]) => `${code} ${zh} ${en}`.toLowerCase().includes(wanted));
    list.replaceChildren(...rows.sort((a, b) => a[1][0] - b[1][0] || a[1][3].localeCompare(b[1][3], "en", {numeric:true}))
      .map(([id, [, zh, en, code]]) => h("option", {value:id}, `${code} ${zh} · ${en}`)));
    if (rows.length === 1) list.selectedIndex = 0;
  }
  async function send(body) {
    error.textContent = "";
    try {
      await api("rooms/augment", {code, ...body});
      await refreshRooms(true);
      show();
    } catch (failure) { error.textContent = failure.message; }
  }
  let drawn = "";
  async function show() {
    const r = current();
    if (!r?.match?.status?.tools) return box.close();
    log.replaceChildren(...r.match.controls.filter(c => c.kind === "augment").map(c => orderRow(r, c)));
    try {
      const {seats} = await api("augments?code=" + code), text = JSON.stringify([seats, r.match.seats]);
      if (text === drawn) return;
      drawn = text;
      held.replaceChildren(seats ? table(["玩家", "现有海克斯"], seats.map((cards, i) => [player(r, i), h("div", {class:"cards"},
        cards.length ? cards.map(card => h("span", {class:"card " + (TIERS[setup.cards[card]?.[0]] ?? "")}, cardName(card), button("×",
          () => ask(`移除 ${player(r, i)} 的 ${cardName(card)}？`, "所有玩家都会收到通知。", () => send({seat:i, card, power:0})), "",
          {"aria-label":`移除 ${player(r, i)} 的 ${cardName(card)}`}))) : h("small", {}, "还没有"))])) : h("p", {}, "还没有收到对局的数据。"));
    } catch (failure) { error.textContent = failure.message; }
  }
  const box = h("dialog", {class:"wide-dialog"}, h("h2", {}, `修改海克斯 ${code}`), held,
    h("form", {class:"grant", onsubmit:event => { event.preventDefault(); send({seat:Number(seat.value), card:Number(list.value), power:Number(power.value)}); }},
      h("h3", {}, "加入海克斯"), h("div", {class:"row"}, seat, power, search), list, error,
      h("div", {class:"row"}, h("small", {}, "暂停时也能修改。所有玩家都会收到通知。"), button("关闭", () => box.close()), h("button", {class:"primary"}, "加入"))), log);
  const timer = setInterval(show, 2000);
  box.addEventListener("close", () => { clearInterval(timer); box.remove(); });
  find();
  show();
  document.body.append(box);
  box.showModal();
}

function orderText(r, c) {
  const seat = c.seat ?? c.winner;
  if (c.kind === "augment") return c.power ? `给 ${player(r, seat)} 加入 ${cardName(c.card)}，按第 ${c.power} 轮的效果` : `移除 ${player(r, seat)} 的 ${cardName(c.card)}`;
  return {pause:"暂停", unpause:"继续", timer:`回合计时改为 ${timerName(c.seconds)}`, computer:`电脑接管 ${player(r, seat)}`,
    restore:`恢复 ${player(r, seat)} 的席位`, remake:"重开", end:seat === null ? "结束，没有胜负" : `结束，${player(r, seat)} 一方获胜`}[c.kind];
}

const orderRow = (r, c) => h("li", {}, orderText(r, c), h("small", {class:c.refused ? "danger" : ""},
  `${when(c.made)} ${c.refused ? "游戏没有接受" : c.done ? "已执行" : "等待执行"}`));

function matchControls(r) {
  const m = r.match, live = r.state === "playing" && m.state === "open", paused = m.status?.paused;
  return h("div", {class:"controls"},
    h("div", {class:"row"}, live && button(paused ? "继续对局" : "暂停", () => control(r, paused ? "unpause" : "pause")),
      timerChoice(r, m.terms.settings),
      live && m.status?.tools && button("修改海克斯…", () => augmentForm(r.code), "", {"data-key":"augments" + r.code}),
      live && button("重开", () => ask(`重开对局 ${r.code}？`, `当前地图作废，不计分。文明不变，用${m.waits ? "修改后的设置" : "同样的设置"}生成新地图。`,
        () => control(r, "remake")), "danger"),
      (live || r.state === "aside") && button("判定胜负 / 结束对局…", () => endForm(r), "danger")),
    h("p", {class:"hint"}, "回合计时立即生效。对局设置只用于下一张地图，也就是重开之后。", m.waits && h("b", {}, "下一张地图的设置已修改。")),
    m.controls.length > 0 && h("ul", {class:"orders"}, m.controls.map(c => orderRow(r, c))));
}

function seatRow(r, m) {
  const match = r.match;
  if (!match) return [m.name, m.civ ? civName(m.civ) : m.locked ? "已确认" : "未确认", when(m.seen),
    button("移出", () => ask(`移出 ${m.name}？`, "其他玩家需要重新确认并重新分配文明。", () => act("rooms/remove", {code:r.code, player:m.id})), "danger")];
  const seat = match.seats.indexOf(m.id), s = match.status ?? {}, live = r.state === "playing" && match.state === "open";
  const barred = s.barred?.includes(seat), voted = s.regents?.[seat] === 2;
  const doing = !live ? "" : barred ? "电脑接管" : voted ? "已被投票移出，电脑接管" : s.seats?.includes(seat) ? "对局中" : s.stuck?.includes(seat) ? "游戏多次与服务器不一致，已停止自动载入" : s.regents?.[seat] ? "离线，电脑代打" : "未连接";
  return [m.name, `${civName(m.civ)}　${doing}`, when(m.seen), live && (barred || voted ? button("恢复席位", () => control(r, "restore", seat))
    : button("电脑接管", () => ask(`让电脑接管 ${m.name}？`, "这名玩家会立即退出对局，由神级电脑代打，直到你恢复席位。",
      () => control(r, "computer", seat)), "danger"))];
}

function room(r) {
  const m = r.match, next = "对局已经开始。这些设置只用于下一张地图，也就是重开之后。";
  const help = m ? next : "保存后，房间里的所有人需要重新确认。";
  return h("article", {class:"room"},
    h("div", {class:"row"}, h("span", {class:"code"}, r.code), h("b", {}, teamName(r.size)), h("span", {class:"tag"}, r.custom ? "自定义" : "比赛"),
      STATES[r.state], h("small", {}, "房主 " + r.owner)),
    m && h("p", {}, `第 ${m.map} 张地图`, m.status && ` · 第 ${m.status.turn} 回合`, m.status?.paused && r.state === "playing" && " · 已暂停", m.error && ` · 出错：${m.error}`),
    h("div", {class:"row"},
      button(m ? "下一张地图的设置" : "对局设置", () => settingsForm({settings:r.terms.settings, size:r.size, help}, value => change(r, "settings", value)), "", {"data-key":"settings" + r.code}),
      !m && button("选文明方式", () => draftForm({draft:r.terms.draft, size:r.size, help}, value => change(r, "draft", value)), "", {"data-key":"draft" + r.code}),
      !m && setup.mods.length > 1 && h("label", {class:"row"}, "Mod ", h("select", {onchange:e => act("rooms/change", {code:r.code, kind:"mod", value:e.target.value})},
        setup.mods.map(mod => h("option", {value:mod, selected:mod === r.terms.mod}, t.modName[mod])))),
      !m && h("label", {class:"row"}, "规模 ", h("select", {"data-key":"size" + r.code, onchange:e => act("rooms/change", {code:r.code, kind:"size", value:Number(e.target.value)})},
        [2, 4, 6, 8].map(n => h("option", {value:n, selected:n === r.size, disabled:n < r.members.length}, teamName(n))))),
      m && h("a", {class:"button", href:"/live.html#" + r.code}, "观看全图"),
      r.state === "playing" && button("进入游戏观战", () => act("rooms/watch", {code:r.code}, made => { location.href = "chm://join/" + made.code; })),
      r.state === "playing" && button("保存并让出服务器", () => ask(`暂存对局 ${r.code}？`, "对局会停止并保存，玩家可以稍后继续。",
        () => act("rooms/aside", {code:r.code}))),
      button("关闭房间", () => ask(`关闭房间 ${r.code}？`, m ? "对局立即停止，不会留下结果。" : "所有玩家会回到大厅。",
        () => act("rooms/close", {code:r.code})), "danger")),
    m && matchControls(r),
    h("details", {}, h("summary", {}, "全部设置"), h("dl", {class:"chosen"}, chosenRows((m ?? r).terms.settings).map(([name, value]) =>
      h("div", {}, h("dt", {}, name), h("dd", {}, value))))),
    table(["玩家", "状态", "最近在线", ""], r.members.map(row => seatRow(r, row))));
}

function rooms() {
  return h("section", {id:"rooms"}, h("h2", {}, "房间"), state.rooms.length ? state.rooms.map(room) : h("p", {}, "目前没有房间。"));
}

// Rooms follow a running match. The rest of the page waits for the administrator, so nothing typed there is lost.
let drawn = "";
function redrawRooms(next, now) {
  const text = JSON.stringify(next), old = $("rooms");
  // An open list would close under the pointer.
  if (text === drawn || !old || !now && old.contains(document.activeElement) && document.activeElement.tagName === "SELECT") return;
  const open = [...old.querySelectorAll("details")].map(d => d.open), focus = document.activeElement?.dataset?.key;
  const codes = state.rooms.map(r => r.code).join();
  state.rooms = next;
  drawn = text;
  const section = rooms();
  old.replaceWith(section);
  if (codes === next.map(r => r.code).join()) section.querySelectorAll("details").forEach((d, i) => { d.open = open[i]; });
  if (focus && !now) section.querySelector(`[data-key="${CSS.escape(focus)}"]`)?.focus();
}
async function refreshRooms(now = false) { redrawRooms(await api("rooms"), now); }

function houseSettings(size) {
  return h("div", {}, h("h3", {}, "对局设置"), h("dl", {class:"chosen"}, chosenRows(state.house[size]).map(([name, value]) =>
    h("div", {}, h("dt", {}, name), h("dd", {}, value)))), button("修改", () => settingsForm({settings:state.house[size], size:Number(size),
      help:"用于之后创建的房间。已有的房间不变。"}, value => api("house", {size:Number(size), value}).then(reload)), "", {"data-key":"house" + size}));
}

function draftRules() {
  return h("section", {}, h("h2", {}, "比赛默认规则"), h("p", {}, "每种规模各有一套。修改只影响之后创建的房间，已有的房间在上面单独改。"), Object.entries(state.rules).map(([size, rule]) => {
    const bans = new Set(rule.bans), left = h("small");
    const options = h("input", {type:"number", min:1, max:10, value:rule.options, "aria-label":"每人文明数", oninput:tally});
    function tally() { left.textContent = `可用 ${Object.keys(state.civs).length - bans.size} 个，需要 ${size * options.value} 个`; }
    tally();
    return h("details", {}, h("summary", {}, `${teamName(size)}　${named(setup.maps[state.house[size].map])}　每人 ${rule.options} 个文明，禁用 ${rule.bans.length} 个`),
      houseSettings(size), h("h3", {}, "文明分配"),
      h("div", {class:"row"}, h("label", {}, "每人文明数 ", options), left),
      h("div", {class:"civs"}, Object.entries(state.civs).map(([civ, name]) => h("label", {}, h("input", {type:"checkbox",
        checked:bans.has(civ), onchange:e => { e.target.checked ? bans.add(civ) : bans.delete(civ); tally(); }}), name.zh))),
      button("保存", () => act("rules", {size:Number(size), options:Number(options.value), bans:[...bans]}, () => say("规则已保存。")), "primary"));
  }), h("p", {}, "勾选的文明不会出现在文明池里。"));
}

const points = value => value.toFixed(1);
const signed = value => (value > 0 ? "+" : "−") + points(Math.abs(value));

// Any amount for anyone, with a reason that the player can read.
function scoreChanges() {
  const {people, changes} = state.scores, keep = key => e => { adjust[key] = e.target.value; };
  const send = event => {
    event.preventDefault();
    act("scores/change", {player:adjust.player, amount:Number(adjust.amount), reason:adjust.reason}, () => {
      adjust = {player:"", amount:"", reason:""};
      say("积分已调整。");
    });
  };
  return [h("h3", {}, "手动调整积分"), h("form", {class:"row", onsubmit:send},
      h("select", {"aria-label":"玩家", required:true, onchange:keep("player")}, h("option", {value:""}, "选择玩家"), people.toSorted((a, b) => a.name.localeCompare(b.name, "zh")).map(p =>
        h("option", {value:p.id, selected:p.id === adjust.player}, `${p.name}（${points(p.score)}）`))),
      h("input", {type:"number", step:.1, min:-10000, max:10000, required:true, placeholder:"+/− 分", "aria-label":"加减分数", class:"amount", value:adjust.amount, oninput:keep("amount")}),
      h("input", {maxlength:100, required:true, placeholder:"原因，玩家能看到", "aria-label":"原因", class:"wide-input", value:adjust.reason, oninput:keep("reason")}),
      h("button", {class:"primary"}, "调整")),
    h("p", {}, "负数为扣分，最低扣到 950 分。从现在起生效，之后的对局按新积分计算。玩家能在自己的历史对局里看到分数和原因。"),
    changes.length > 0 && table(["时间", "玩家", "分数", "原因", ""], changes.map(c => [when(c.time), h("b", {}, c.name),
      h("span", {class:c.undone ? "undone" : c.amount < 0 ? "danger" : ""}, signed(c.amount)), c.reason,
      button(c.undone ? "重新计入" : "撤销", () => act("scores/undo", {change:c.id, undone:!c.undone}))]))];
}
// A match that was played elsewhere. Nothing is saved before the administrator has seen every score it changes.
function addMatch() {
  const people = state.scores.people.toSorted((a, b) => a.name.localeCompare(b.name, "zh"));
  const names = Object.entries(state.civs).toSorted((a, b) => a[1].zh.localeCompare(b[1].zh, "zh"));
  const now = new Date(), local = new Date(now - now.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  const ended = h("input", {type:"datetime-local", value:local, max:local, required:true}), size = h("select", {}, [1, 2, 3, 4].map(n => h("option", {value:n}, `${n}v${n}`)));
  const row = side => h("div", {class:"pick"},
    h("select", {"aria-label":side + "玩家", required:true}, h("option", {value:""}, "选择玩家"), people.map(p => h("option", {value:p.id}, p.name + (p.id.startsWith("o-") ? "（旧昵称）" : "")))),
    h("select", {"aria-label":side + "文明"}, h("option", {value:""}, "文明（选填）"), names.map(([civ, name]) => h("option", {value:civ}, name.zh))));
  const sides = ["胜方", "负方"].map(side => ({side, box:h("div", {class:"side"}, h("b", {}, side), row(side))}));
  const result = h("div", {"aria-live":"polite"}), error = h("p", {class:"error", role:"alert"}), send = h("button", {class:"primary"}, "查看变化");
  let seen = false;
  const changed = () => { seen = false; send.textContent = "查看变化"; error.textContent = ""; result.replaceChildren(); };
  size.addEventListener("change", () => sides.forEach(({side, box}) => {
    while (box.children.length - 1 < size.value) box.append(row(side));
    while (box.children.length - 1 > size.value) box.lastChild.remove();
  }));
  const box = h("dialog", {class:"wide-dialog"}, h("h2", {}, "补录对局"), h("form", {class:"names", onchange:changed, onsubmit:async event => {
    event.preventDefault();
    const civs = {}, [winners, losers] = sides.map(({box}) => [...box.querySelectorAll(".pick")].map(pick => {
      const [player, civ] = [...pick.children].map(select => select.value);
      if (civ) civs[player] = civ;
      return player;
    }));
    send.disabled = true;
    try {
      const value = await api(seen ? "scores/add" : "scores/try", {ended:new Date(ended.value).getTime() / 1000, winners, losers, civs});
      if (seen) {
        box.close();
        await reload();
        return say("对局已补录，积分已重新计算。");
      }
      seen = true;
      send.textContent = "确认添加";
      const later = value.players.filter(p => p.delta === null).length;
      result.replaceChildren(h("div", {}, value.again && h("p", {class:"danger"}, "这些玩家在前后一小时内已经有一场对局。请确认没有重复添加。"),
        table(["玩家", "这一场", "积分", "名次"], value.players.map(p => [h("b", {}, p.name), p.delta === null ? "–" : signed(p.delta),
          `${points(p.old.score)} → ${points(p.new.score)}`, `${place(p.old)} → ${place(p.new)}`])),
        later > 0 && h("p", {class:"muted"}, `另有 ${later} 人没有参加这一场，但之后的对局会重新计算。`)));
    } catch (failure) { error.textContent = failure.message; }
    finally { send.disabled = false; }
  }}, h("div", {class:"row"}, h("label", {}, "规模", size), h("label", {}, "结束时间（你电脑的时间）", ended)),
    h("div", {class:"sides"}, sides.map(({box}) => box)), result, error,
    h("div", {class:"row"}, button("取消", () => box.close()), send)));
  box.addEventListener("close", () => box.remove());
  document.body.append(box);
  box.showModal();
}
const place = row => row.rank ? "第 " + row.rank + " 名" : "未排名";
const total = row => `${points(row.score)}　${row.wins} 胜 ${row.losses} 负　${place(row)}`;
function readBackup(event) {
  const file = event.target.files[0];
  if (!file) return;
  file.text().then(JSON.parse).then(async data => {
    backup = {name:file.name, data, ...await api("scores/check", {data})};
    draw();
  }).catch(error => say(error instanceof SyntaxError ? ERRORS.bad_file : error.message));
}
function exportGame(m) {
  const pane = h("div");
  const box = h("dialog", {}, h("h2", {}, `导出存档 · 第 ${m.id} 场`), pane, button("关闭", () => box.close()));
  box.addEventListener("close", () => box.remove());
  document.body.append(box);
  box.showModal();
  window.adminExports(pane, m.id, false);
}

function scores() {
  const {rows, old, oldMatches, matches, stats} = state.scores;
  const changed = backup?.players.filter(p => total(p.old) !== total(p.new)).length;
  const file = h("input", {type:"file", accept:".json,application/json", onchange:readBackup});
  return h("section", {}, h("h2", {}, "积分"),
    h("h3", {}, "赛事统计"), h("div", {class:"row"}, h("span", {}, stats ? "已开放，登录的玩家都能查看。" : "已关闭，网站上没有入口，也无法查看。"),
      button(stats ? "关闭赛事统计" : "重新开放", () => act("scores/stats", {open:!stats}, () => say(stats ? "赛事统计已关闭。" : "赛事统计已开放。")))),
    h("p", {}, "积分榜、玩家页面和对局页面不受影响。所有数据都会保留。"),
    scoreChanges(),
    h("h3", {}, "补录对局"), h("div", {class:"row"}, h("span", {}, "没有在平台上进行的比赛也可以计入积分和数据。按结束时间排入历史，之后的对局会重新计算。"), button("补录一场对局", addMatch)),
    h("h3", {}, "旧记分台"), h("p", {}, oldMatches ? `已导入 ${old.length} 人、${oldMatches} 场比赛。再次导入会替换旧记录，保留账号关联。` : "还没有导入。"),
    h("p", {}, "在旧记分台的「数据备份」导出 JSON，然后在这里选择。网站上的对局会自动计分，不用再录入旧记分台。"),
    h("label", {class:"row"}, "选择备份文件 ", file),
    backup && h("div", {class:"preview"}, h("h3", {}, `${backup.name}：${backup.players.length} 人、${backup.matches} 场`),
      h("p", {}, changed ? `有 ${changed} 人的数字会变化，因为计入了网站对局或合并了账号。` : "导入后，每个人的积分、战绩和排名都与旧记分台相同。"),
      table(["昵称", "旧记分台", "导入后"], backup.players.map(p => [h("b", {}, p.old.name), total(p.old),
        h("span", {class:total(p.old) === total(p.new) ? "" : "danger"}, total(p.new))])),
      h("div", {class:"row"}, button("取消", () => { backup = null; draw(); }),
        button("确认导入", () => act("scores/import", {data:backup.data}, () => { backup = null; say("旧记录已导入。"); }), "primary"))),
    old.length > 0 && h("details", {}, h("summary", {}, `关联旧昵称和账号，已关联 ${old.filter(p => p.user).length}/${old.length}`),
      table(["旧昵称", "网站账号"], old.map(p => [p.name + (p.removed ? "（已删除）" : ""),
        h("select", {"aria-label":`${p.name} 的账号`, onchange:e => act("scores/link", {player:p.id, user:Number(e.target.value)}).then(draw)},
          h("option", {value:0}, "未关联"), state.players.map(u => h("option", {value:u.id, selected:u.id === p.user}, u.name)))]))),
    rows.length > 0 && h("details", {}, h("summary", {}, `积分和重置，${rows.length} 人`), table(["名次", "玩家", "积分", "战绩", ""], rows.map(r =>
      [r.rank ?? "–", h("b", {}, r.name), points(r.score), `${r.wins} 胜 ${r.losses} 负`, button("重置到 1000 分", () =>
        ask(`把 ${r.name} 重置到 1000 分？`, `当前 ${points(r.score)} 分。对局和胜负保留，之后的对局从 1000 分开始计算。`,
          () => act("scores/reset", {player:r.id})), "danger")]))),
    matches.length > 0 && h("details", {}, h("summary", {}, `对局，最近 ${matches.length} 场`), table(["结束时间", "房间", "胜方", "负方", "", "", "存档"], matches.map(m =>
      [when(m.ended), m.added ? h("span", {class:"tag"}, "补录") : h("span", {class:"code"}, m.room), m.sides[m.winner].join("、"), m.sides[1 - m.winner].join("、"),
        m.void ? "不计分" : m.added ? "–" : `第 ${m.turn} 回合`, button(m.void ? "恢复计分" : "不计分", () => act("scores/count", {match:m.id, counts:Boolean(m.void), added:m.added})),
        m.void || m.added ? "–" : button("导出", () => exportGame(m))]))));
}

const SENT = [["game", "对局", "玩家和服务器之间的对局连接"], ["download", "游戏下载", "启动器、Mod 和对局包"],
  ["workflow", "GitHub 工作流", "构建和发布时从服务器取的文件"], ["site", "网站", "对战大厅、网页观战和启动器里的页面"], ["other", "其他", "管理面板、服务器维护和系统"]];
const sum = values => values.reduce((a, b) => a + b, 0);
const yuan = bytes => "¥" + (bytes * state.traffic.price).toFixed(2);
const volume = bytes => bytes >= 1e9 ? `${(bytes / 1e9).toFixed(2)} GB` : `${(bytes / 1e6).toFixed(bytes >= 1e8 ? 0 : 1)} MB`;
const swatch = kind => h("i", {class:"swatch " + kind});

function trafficChart(days) {
  const most = Math.max(...days.map(([, values]) => sum(values))) * state.traffic.price;
  // Round the top of the scale up to 1, 2 or 5 times a power of ten.
  const power = 10 ** Math.floor(Math.log10(most || 1)), top = [1, 2, 5, 10].map(n => n * power).find(n => n >= most);
  const digits = Math.max(0, 1 - Math.floor(Math.log10(top))), short = day => day.slice(5).replace("-", "/");
  const tip = h("div", {class:"tip", hidden:true});
  const show = (column, [day, values]) => {
    tip.replaceChildren(h("b", {}, `${short(day)}　${yuan(sum(values))}　${volume(sum(values))}`),
      ...SENT.map(([kind, name], i) => h("span", {}, swatch(kind), name, h("em", {}, `${yuan(values[i])}　${volume(values[i])}`))));
    tip.hidden = false;
    const middle = column.offsetLeft + column.offsetWidth / 2, room = column.parentNode.offsetWidth - tip.offsetWidth;
    tip.style.left = Math.max(0, Math.min(room, middle - tip.offsetWidth / 2)) + "px";
  };
  const columns = days.map((entry, n) => {
    const [day, values] = entry;
    const parts = SENT.map(([kind], i) => {
      if (!values[i]) return null;
      const part = h("i", {class:kind});
      part.style.height = values[i] * state.traffic.price / top * 100 + "%";
      return part;
    }).reverse();
    const column = h("div", {class:"day", tabindex:0, role:"img", "aria-label":`${short(day)}，${yuan(sum(values))}，${volume(sum(values))}`,
      onpointerenter:() => show(column, entry), onfocus:() => show(column, entry), onblur:() => { tip.hidden = true; }},
      h("div", {class:"stack"}, parts), (days.length - 1 - n) % 7 === 0 && h("small", {}, short(day)));
    return column;
  });
  return h("div", {class:"days"}, h("div", {class:"scale"}, [top, top / 2, 0].map(n => h("span", {}, "¥" + n.toFixed(n ? digits : 0)))),
    h("div", {class:"plot", onpointerleave:() => { tip.hidden = true; }}, columns, tip));
}

function traffic() {
  const data = state.traffic;
  if (!data) return h("section", {}, h("h2", {}, "流量费用"), h("p", {class:"muted"}, "服务器还没有开始统计流量。"));
  const cell = bytes => bytes ? [h("b", {}, yuan(bytes)), h("small", {}, volume(bytes))] : "–";
  const spans = [data.today, data.month, data.before, data.all];
  const counted = data.days.filter(([, values]) => sum(values));
  return h("section", {class:"traffic"}, h("h2", {}, "流量费用"),
    h("p", {class:"cost"}, h("strong", {}, yuan(sum(data.month))), `本月到现在，共 ${volume(sum(data.month))}`),
    data.late && h("p", {class:"danger"}, `统计已停止，最后一次是 ${when(data.updated)}。`),
    table(["用途", "今天", "本月", "上月", "全部"], [
      ...SENT.map(([kind, name, detail], i) => [h("div", {class:"purpose"}, swatch(kind), h("span", {}, name, h("small", {}, detail))), ...spans.map(values => cell(values[i]))]),
      [h("b", {}, "合计"), ...spans.map(values => cell(sum(values)))]]),
    h("h3", {}, "最近 30 天，每天的费用"), trafficChart(data.days),
    h("details", {}, h("summary", {}, "每天的明细"), table(["日期", ...SENT.map(([, name]) => name), "合计"],
      counted.reverse().map(([day, values]) => [day, ...values.map(cell), cell(sum(values))]))),
    h("p", {class:"muted"}, `从 ${when(data.since)} 开始统计，每 5 分钟更新一次，最近更新于 ${when(data.updated)}。只算服务器发到公网的数据，每 GB ¥${(data.price * 1e9).toFixed(2)}，接收免费。和阿里云账单可能相差约 5%，以账单为准。`));
}

function recordings() {
  const {policy, history} = state.recordings, last = history[0];
  const stale = last && Date.now() / 1000 - last.at > 36 * 3600;
  const ready = last?.mounted && !stale;
  const enabled = h("input", {type:"checkbox", checked:policy.enabled, disabled:!ready && !policy.enabled});
  const field = (value, min, max) => h("input", {type:"number", min, max, required:true, value});
  const days = field(policy.days, 0, 36500), limit = field(policy.limitGiB, 0, 100000), reserve = field(policy.reserveMiB, 64, 1048576);
  function save(e) {
    e.preventDefault();
    const next = {enabled:enabled.checked, days:Number(days.value), limitGiB:Number(limit.value), reserveMiB:Number(reserve.value)};
    const submit = () => act("recordings", next, () => say("录像备份设置已保存，下次定时任务生效。"));
    if (next.enabled && next.days && (!policy.enabled || !policy.days || next.days < policy.days))
      ask("缩短录像保留时间？", `下次备份会删除数据盘上结束已超过 ${next.days} 天的对局备份。原始录像不受影响。`, submit);
    else submit();
  }
  const status = run => run.error ? h("span", {class:"danger"}, {
    drive_missing:"数据盘未就绪", low_space:"数据盘空间不足", limit:"达到备份容量上限", archive:"读取或校验失败"
  }[run.error], run.failed.length ? " · 对局 " + run.failed.join("、") : "") : run.enabled ? "完成" : "仅检查磁盘";
  return h("section", {}, h("h2", {}, "对局录像备份 · " + (policy.enabled ? "已启用" : "已关闭")),
    h("p", {}, "每日单独备份地图、回合记录、存档和指令。网站数据库的每日备份独立运行。"),
    !last && h("p", {class:"muted"}, "尚未设置数据盘。请在服务器挂载数据盘并运行磁盘检查，再启用备份。"),
    last && h("div", {class:"fresh"}, h("b", {}, last.drive), when(last.at), status(last),
      last.free != null && h("span", {}, `${last.count} 份，占用 ${volume(last.bytes)}，磁盘剩余 ${volume(last.free)}`)),
    stale && h("p", {class:"danger"}, "已超过 36 小时没有新报告，请检查定时任务。"),
    h("form", {onsubmit:save}, h("div", {class:"row"},
      h("label", {}, enabled, " 每日备份录像"), h("label", {}, "保留天数 ", days),
      h("label", {}, "容量上限 ", limit, " GiB"), h("label", {}, "预留空间 ", reserve, " MiB"),
      h("button", {type:"submit", class:"primary"}, "保存设置"))),
    h("p", {class:"muted"}, "保留天数和容量填 0 表示不限。只清理已结束且过期的备份。空间不足时会停止写入。"),
    history.length > 0 && h("details", {}, h("summary", {}, "备份记录，最近 " + history.length + " 次"),
      table(["时间", "状态", "新增或更新", "清理", "已用", "可用"], history.map(run => [
        when(run.at), status(run), run.written, run.expired, run.bytes == null ? "–" : volume(run.bytes),
        run.free == null ? "–" : volume(run.free)]))));
}

function draw() {
  // Keep opened sections open while the page is redrawn, also when another one comes or goes.
  const sections = () => {
    const seen = {};
    return [...document.querySelectorAll("#page details")].map(d => {
      const title = d.firstElementChild.textContent.split("，")[0];
      return [title + (seen[title] = (seen[title] ?? 0) + 1), d];
    });
  };
  const open = new Set(sections().filter(([, d]) => d.open).map(([title]) => title));
  $("page").replaceChildren(rooms(), traffic(), recordings(), scores(), players(), invites(), draftRules());
  for (const [title, d] of sections()) d.open ||= open.has(title);
}
async function reload() {
  setup ??= await api("setup");
  state = await api("state");
  civs = state.civs;
  drawn = JSON.stringify(state.rooms);
  draw();
}
$("reload").addEventListener("click", () => reload().catch(error => say(error.message)));

(async () => {
  try {
    if (location.hash.length > 1) {
      const ticket = location.hash.slice(1);
      history.replaceState(null, "", "/");
      await api("enter", {ticket});
    }
    await reload();
    setInterval(() => refreshRooms().catch(() => {}), 2000);
  } catch (error) { $("page").replaceChildren(h("section", {}, h("p", {}, error.message))); }
})();
