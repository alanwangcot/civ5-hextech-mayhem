"use strict";
// custom.js brings the settings forms of the site. This page is always in Chinese.
const lang = "zh", t = TEXT[lang];
let civs = {};
const $ = id => document.getElementById(id);
const STATES = {open:"等待玩家", draft:"选择文明", ready:"等待开局", playing:"对局中", aside:"已保存"};
const ERRORS = {signed_out:"登录已失效。请重新双击桌面上的管理快捷方式。", too_many_bans:"禁用太多，剩下的文明不够分配。",
  room_unknown:"房间已经关闭。", not_member:"这名玩家已不在房间里。", invite_unknown:"邀请码已被使用或撤销。",
  bad_file:"这个文件不是记分台的备份，或内容有误。", same_match:"这两个名字在同一场比赛里出现过，不能是同一个人。",
  room_moved_on:"房间状态刚刚变了，请再看一眼。", match_busy:"对局还没准备好，请稍后再试。", too_many_players:"房间里的人数超过了这个规模。",
  no_sides:"这场对局还没分出两方，只能不计胜负地结束。", amount:"分数需要在 0.1 到 10000 之间，最多一位小数。", reason:"请写 1 到 100 个字的原因。",
  minimum:"这名玩家已经是最低的 950 分，不能再扣。"};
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
  let chosen = null;
  const box = h("dialog", {}, h("h2", {}, `结束对局 ${r.code}`), h("p", {}, "对局立即结束，不能撤销。", note),
    h("div", {class:"options"}, [...options, [null, "没有胜负，不计分"]].map(([seat, text]) => h("label", {},
      h("input", {type:"radio", name:"winner", checked:seat === null, onchange:() => { chosen = seat; }}), text))),
    h("div", {class:"row"}, button("取消", () => box.close()), button("结束对局", () => { box.close(); control(r, "end", chosen); }, "danger")));
  box.addEventListener("close", () => box.remove());
  document.body.append(box);
  box.showModal();
}

function orderText(r, c) {
  const seat = c.seat ?? c.winner;
  return {pause:"暂停", unpause:"继续", timer:`回合计时改为 ${timerName(c.seconds)}`, computer:`电脑接管 ${player(r, seat)}`,
    restore:`恢复 ${player(r, seat)} 的席位`, remake:"重开", end:seat === null ? "结束，没有胜负" : `结束，${player(r, seat)} 一方获胜`}[c.kind];
}

function matchControls(r) {
  const m = r.match, live = r.state === "playing" && m.state === "open", paused = m.status?.paused;
  return h("div", {class:"controls"},
    h("div", {class:"row"}, live && button(paused ? "继续对局" : "暂停", () => control(r, paused ? "unpause" : "pause")),
      timerChoice(r, m.terms.settings),
      live && button("重开", () => ask(`重开对局 ${r.code}？`, `当前地图作废，不计分。文明不变，用${m.waits ? "修改后的设置" : "同样的设置"}生成新地图。`,
        () => control(r, "remake")), "danger"),
      (live || r.state === "aside") && button("结束对局…", () => endForm(r), "danger")),
    h("p", {class:"hint"}, "回合计时立即生效。对局设置只用于下一张地图，也就是重开之后。", m.waits && h("b", {}, "下一张地图的设置已修改。")),
    m.controls.length > 0 && h("ul", {class:"orders"}, m.controls.map(c => h("li", {}, orderText(r, c), h("small", {}, `${when(c.made)} ${c.done ? "已执行" : "等待执行"}`)))));
}

function seatRow(r, m) {
  const match = r.match;
  if (!match) return [m.name, m.civ ? civName(m.civ) : m.locked ? "已确认" : "未确认", when(m.seen),
    button("移出", () => ask(`移出 ${m.name}？`, "其他玩家需要重新确认并重新分配文明。", () => act("rooms/remove", {code:r.code, player:m.id})), "danger")];
  const seat = match.seats.indexOf(m.id), s = match.status ?? {}, live = r.state === "playing" && match.state === "open";
  const barred = s.barred?.includes(seat), voted = s.regents?.[seat] === 2;
  const doing = !live ? "" : barred ? "电脑接管" : voted ? "已被投票移出，电脑接管" : s.seats?.includes(seat) ? "对局中" : s.regents?.[seat] ? "离线，电脑代打" : "未连接";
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
const total = row => `${points(row.score)}　${row.wins} 胜 ${row.losses} 负　${row.rank ? "第 " + row.rank + " 名" : "未排名"}`;
function readBackup(event) {
  const file = event.target.files[0];
  if (!file) return;
  file.text().then(JSON.parse).then(async data => {
    backup = {name:file.name, data, ...await api("scores/check", {data})};
    draw();
  }).catch(error => say(error instanceof SyntaxError ? ERRORS.bad_file : error.message));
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
    matches.length > 0 && h("details", {}, h("summary", {}, `网站对局，最近 ${matches.length} 场`), table(["结束时间", "房间", "胜方", "负方", "", ""], matches.map(m =>
      [when(m.ended), h("span", {class:"code"}, m.room), m.sides[m.winner].join("、"), m.sides[1 - m.winner].join("、"),
        m.void ? "不计分" : `第 ${m.turn} 回合`, button(m.void ? "恢复计分" : "不计分", () => act("scores/count", {match:m.id, counts:Boolean(m.void)}))]))));
}

function draw() {
  // Keep opened sections open while the page is redrawn.
  const open = [...document.querySelectorAll("#page details")].map(d => d.open);
  $("page").replaceChildren(rooms(), scores(), players(), invites(), draftRules());
  const now = document.querySelectorAll("#page details");
  if (now.length === open.length) now.forEach((d, i) => { d.open = open[i]; });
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
