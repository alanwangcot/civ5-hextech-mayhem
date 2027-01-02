"use strict";
let lang = localStorage.getItem("language") === "en" ? "en" : "zh";
let t = TEXT[lang], me = null, civs = {}, view = null, timer = 0, turn = 0;
const $ = id => document.getElementById(id);

// Inside the launcher the page only reports the player's room and asks for the game to open.
const launcher = window.chrome?.webview;
document.documentElement.classList.toggle("embedded", Boolean(launcher));
function tell(state) {
  const now = JSON.stringify({name:me?.name ?? null, room:me?.room ?? null, state:me?.room && state || null});
  if (!launcher || now === tell.last) return;
  tell.last = now;
  launcher.postMessage(now);
}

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
const button = (label, onclick, kind = "", props = {}) => h("button", {type:"button", class:kind, onclick, ...props}, label);

function toast(message, bad) {
  $("toast").replaceChildren(h("p", {class:bad ? "bad" : ""}, message));
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => $("toast").replaceChildren(), 5000);
}
function explain(error) {
  const known = t.errors[error.code] ?? t.errors.other;
  return typeof known === "function" ? known(error.info) : known;
}

async function api(path, body) {
  let answer, value;
  try {
    answer = await fetch("/api/" + path, body === undefined ? {} :
      {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)});
    value = await answer.json();
  } catch {
    throw Object.assign(new Error("offline"), {code:"offline", info:{}});
  }
  if (!answer.ok) throw Object.assign(new Error(value.error), {code:value.error, info:value});
  return value;
}
// Run one action, then refresh the page it belongs to.
async function act(path, body) {
  try {
    const value = await api(path, body);
    await refresh();
    return value;
  } catch (error) {
    if (error.code === "signed_out") return signedOut();
    toast(explain(error), true);
    if (["room_moved_on", "offer_gone", "civ_locked", "civ_taken"].includes(error.code)) await refresh();
  }
}

function ask(question, detail, onyes) {
  const box = h("dialog", {"aria-labelledby":"question"},
    h("h2", {id:"question"}, question), detail && h("p", {}, detail),
    h("div", {class:"row end"}, button(t.cancel, () => box.close()),
      button(t.confirm, () => { box.close(); onyes(); }, "danger")));
  box.addEventListener("close", () => box.remove());
  document.body.append(box);
  box.showModal();
}

function form(fields, submit, send) {
  const error = h("p", {class:"error", role:"alert"});
  const go = h("button", {class:"primary wide"}, submit);
  const el = h("form", {onsubmit:async event => {
    event.preventDefault();
    go.disabled = true;
    error.textContent = "";
    const values = Object.fromEntries(fields.map(f => [f.name, el.elements[f.name].value]));
    try { await send(values); }
    catch (e) { error.textContent = explain(e); }
    go.disabled = false;
  }}, fields.map(f => h("label", {}, h("span", {}, f.label),
    h("input", {name:f.name, type:f.type ?? "text", value:f.value, autocomplete:f.auto ?? "off", required:true, maxlength:f.max ?? 128,
      autocapitalize:"off", spellcheck:"false", "aria-describedby":f.help && f.name + "-help"}),
    f.help && h("small", {id:f.name + "-help"}, f.help))), error, go);
  return el;
}

function speak(next) {
  lang = next;
  t = TEXT[lang];
  localStorage.setItem("language", lang);
  $("toast").replaceChildren();
  route();
}

function bar() {
  document.documentElement.lang = lang === "zh" ? "zh-CN" : "en";
  document.title = `${t.title} · ${t.lobby}`;
  $("bar").replaceChildren(
    h("a", {class:"brand", href:"#/"}, h("strong", {}, t.title), h("span", {}, t.lobby)),
    h("nav", {},
      launcher && me && h("a", {class:"button quiet", href:"#/"}, t.lobby),
      me && h("a", {class:"button quiet", href:"#/scores"}, t.scores),
      me && h("a", {class:"button quiet", href:"#/player/u" + me.id}, t.myRecord),
      me?.stats && h("a", {class:"button quiet", href:"#/stats"}, t.stats),
      me?.room && h("a", {class:"pill", href:"#/room/" + me.room}, t.yourRoom + " " + me.room),
      me && h("details", {class:"menu"}, h("summary", {}, me.name),
        h("div", {}, button(t.changeName, nameDialog), button(t.changeUsername, usernameDialog),
          button(t.changePassword, passwordDialog), button(t.signOut, async () => {
          await api("logout", {}).catch(() => {});
          signedOut();
        }))),
      !launcher && button(t.language, () => speak(t.switchTo), "quiet")));
  if (!me?.room) tell();
}

const nameDialog = () => accountDialog(t.changeName, "name", t.nameChanged,
  [{name:"name", label:t.shownName, value:me.name, max:32, help:t.changeNameHelp + t.gap + t.nameHelp}]);
const usernameDialog = () => accountDialog(t.changeUsername, "username", t.usernameChanged, [
  {name:"username", label:t.name, value:me.username, auto:"username", max:32, help:t.changeUsernameHelp + t.gap + t.nameHelp},
  {name:"password", label:t.oldPassword, type:"password", auto:"current-password"}]);
const passwordDialog = () => accountDialog(t.changePassword, "password", t.passwordChanged, [
  {name:"old", label:t.oldPassword, type:"password", auto:"current-password"},
  {name:"password", label:t.newPassword, type:"password", auto:"new-password", help:t.passwordHelp}]);

function accountDialog(title, path, done, fields) {
  const box = h("dialog", {}, h("h2", {}, title), form(fields, t.save, async values => {
    await api(path, values);
    box.close();
    toast(done);
    me = await api("me");
    bar();
    await refresh();
  }), button(t.cancel, () => box.close(), "wide"));
  box.addEventListener("close", () => box.remove());
  document.body.append(box);
  box.showModal();
}

function signedOut() {
  me = null;
  route();
}
function signIn(mode = "login") {
  const name = {name:"name", label:t.name, auto:"username", max:32};
  const fields = {
    login:[name, {name:"password", label:t.password, type:"password", auto:"current-password"}],
    register:[{name:"invite", label:t.invite, help:t.inviteHelp, max:20}, {...name, help:t.nameHelp},
      {name:"password", label:t.password, type:"password", auto:"new-password", help:t.passwordHelp}],
    reset:[name, {name:"code", label:t.resetCode, help:t.resetHelp, max:20},
      {name:"password", label:t.newPassword, type:"password", auto:"new-password", help:t.passwordHelp}],
  };
  const tabs = {login:t.signIn, register:t.signUp, reset:t.forgot};
  document.body.className = "welcome";
  $("page").replaceChildren(h("section", {class:"card gate"}, h("h1", {}, t.title),
    h("div", {class:"tabs"}, Object.entries(tabs).map(([key, label]) =>
      button(label, () => signIn(key), "", {"aria-pressed":String(key === mode)}))),
    form(fields[mode], mode === "reset" ? t.setPassword : tabs[mode], async values => {
      await api(mode, values);
      await start();
    })));
}

const sizeName = size => `${size / 2}v${size / 2}`;
const civName = civ => civs[civ]?.[lang] ?? civ;
function portrait(civ) {
  const el = h("span", {class:"portrait"}, h("b", {}, civName(civ).slice(0, 1)));
  const img = h("img", {src:`/civ/${civ}.png`, alt:"", width:56, height:56});
  // The site also works without the optional game art.
  img.addEventListener("error", () => img.remove());
  el.append(img);
  return el;
}
function sizes(current, choose, disabled) {
  return h("div", {class:"sizes", role:"group", "aria-label":t.size}, [2, 4, 6, 8].map(size =>
    button(sizeName(size), () => choose(size), "", {"aria-pressed":String(size === current), "data-key":"size" + size,
      disabled:Boolean(disabled?.(size))})));
}

function lobbyView() {
  let size = 2, kind = "tournament";
  const pick = h("div"), list = h("div", {class:"list"});
  const choose = (value, which = kind) => {
    size = value;
    kind = which;
    pick.replaceChildren(kindTabs(kind, next => choose(size, next)), h("p", {class:"muted"}, t[kind + "Help"]), sizes(size, value => choose(value)));
  };
  choose(size);
  const code = h("input", {name:"code", maxlength:12, required:true, placeholder:"ABC234", autocomplete:"off", spellcheck:"false",
    "aria-label":t.roomCode});
  const enter = async (path, body) => { const made = await act(path, body); if (made) location.hash = "#/room/" + (made.code ?? body.code); };
  const saved = h("div");
  $("page").replaceChildren(h("div", {class:"lobby"},
    h("div", {class:"stack"}, saved,
      h("section", {class:"card"}, h("h2", {}, t.create), pick,
        button(t.create, () => enter("rooms", {size, kind}), "primary wide")),
      h("section", {class:"card"}, h("h2", {}, t.joinTitle), h("form", {class:"row", onsubmit:event => {
        event.preventDefault();
        enter("room/join", {code:code.value.trim().toUpperCase()});
      }}, code, h("button", {class:"primary"}, t.join)))),
    h("section", {class:"card"}, h("h2", {}, t.rooms), list)));
  return {every:4000, load:() => api("lobby"), show:data => {
    if (me.room !== data.room) { me.room = data.room; bar(); }
    tell(data.rooms.find(r => r.code === data.room)?.state);
    saved.replaceChildren(...data.unfinished.length ? [h("section", {class:"card"}, h("h2", {}, t.unfinished),
      h("p", {class:"muted"}, t.asideHelp), h("div", {class:"row"}, data.unfinished.map(value =>
        h("a", {class:"button", href:"#/room/" + value, "data-key":"saved" + value}, value))))] : []);
    list.replaceChildren(...data.rooms.length ? data.rooms.map(r => {
      const mine = r.code === data.room, joinable = r.state === "open" && r.players < r.size && !data.room;
      return h("article", {class:"entry"},
        h("strong", {class:"size"}, sizeName(r.size)),
        h("div", {}, h("b", {class:"code"}, r.code), h("small", {}, r.custom ? t.custom + " · " : "", t.hostedBy(r.owner))),
        h("span", {class:"state " + r.state}, t[r.state]), h("span", {}, `${r.players}/${r.size}`),
        joinable ? button(t.join, () => enter("room/join", {code:r.code}), "primary", {"data-key":r.code})
          : h("a", {class:"button", href:"#/room/" + r.code, "data-key":r.code}, mine ? t.enter : t.watch));
    }) : [h("p", {class:"empty"}, t.noRooms)]);
  }};
}

function chatCard(code) {
  const list = h("div", {class:"lines", role:"log", "aria-label":t.chat, tabindex:"0"});
  const box = h("input", {maxlength:200, autocomplete:"off", placeholder:t.chatHint, "aria-label":t.chatHint});
  const row = h("form", {class:"row", onsubmit:async event => {
    event.preventDefault();
    const text = box.value;
    if (!text.trim()) return;
    box.value = "";
    if (!await act("room/say", {code, text})) box.value ||= text;
  }}, box, h("button", {}, t.send));
  return {card:h("section", {class:"card chat"}, h("h2", {}, t.chat), list, row), show(lines, member) {
    // Follow new messages only while the reader is at the end.
    const end = list.scrollHeight - list.scrollTop - list.clientHeight < 30;
    row.hidden = !member;
    list.replaceChildren(...lines.length ? lines.map(line => h("p", {class:line.player === me.id ? "own" : ""}, h("b", {}, line.name), line.text))
      : [h("p", {class:"muted"}, t.noChat)]);
    if (end) list.scrollTop = list.scrollHeight;
  }};
}

// Ask for a new code each time. It works once, for this player's own launcher.
async function openGame(code) {
  const made = await act("room/open", {code});
  if (!made) return;
  if (launcher) return launcher.postMessage(JSON.stringify({join:made.code}));
  location.href = "chm://join/" + made.code;
  toast(t.opening);
}

// The launcher's own button. It goes to the game, or to whatever is still missing.
async function launch() {
  if (!me) return toast(t.launchSignIn, true);
  try { me.room = (await api("me")).room; }
  catch (error) { return error.code === "signed_out" ? signedOut() : toast(explain(error), true); }
  if (!me.room) {
    if (location.hash.length > 2) location.hash = "#/";
    return toast(t.launchRoom);
  }
  const room = await api("room?code=" + me.room).catch(() => null);
  if (room && ["ready", "playing"].includes(room.state)) return openGame(me.room);
  location.hash = "#/room/" + me.room;
  toast(room?.state === "draft" ? t.launchDraft : t.launchPlayers);
}
launcher?.addEventListener("message", event => {
  if (event.data.language && event.data.language !== lang) speak(event.data.language === "en" ? "en" : "zh");
  if (event.data.launch) launch();
});

function roomView(code) {
  let picked = null, last = null;
  const root = h("div", {class:"room"}), chat = chatCard(code);
  $("page").replaceChildren(h("div", {class:"with-chat"}, root, chat.card));
  const send = (path, body = {}) => act("room/" + path, {code, ...body});

  function seats(room, mine, owner) {
    const missing = room.size - room.members.length;
    const rows = room.members.map(m => h("li", {class:m.locked ? "locked" : ""},
      h("b", {}, m.name), m.id === room.owner && h("small", {class:"tag"}, t.owner), m.id === me.id && h("small", {class:"tag"}, t.you),
      !m.here && h("small", {class:"tag away"}, t.away), h("span", {class:"grow"}),
      h("span", {class:"state"}, m.locked ? t.locked : t.notLocked), owner && m.id !== me.id && removal(room, m)));
    for (let i = 0; i < missing; i++) rows.push(h("li", {class:"vacant"}, t.waitingSeat));
    return h("section", {class:"card"}, h("h2", {}, t.size),
      owner ? sizes(room.size, size => send("size", {size}), size => size < room.members.length)
        : h("p", {class:"big"}, sizeName(room.size)),
      h("ul", {class:"seats"}, rows),
      mine ? h("div", {}, h("p", {class:"muted"}, missing ? t.needPlayers(missing) : room.custom ? t.lockCustomHelp : t.lockHelp),
        button(mine.locked ? t.unlock : t.lockIn, () => send("lock", {locked:!mine.locked, size:room.size, revision:room.revision}),
          mine.locked ? "wide" : "primary wide", {"data-key":"lock"}))
        : missing > 0 && !me.room && button(t.join, () => send("join"), "primary wide", {"data-key":"join"}));
  }
  const removal = (room, m) => button(t.remove, () => ask(t.removeAsk(m.name), room.state !== "open" && t.redraft,
    () => send("remove", {player:m.id})), "danger small", {"data-key":"remove" + m.id});

  function pool(room, m, mine, owner) {
    const own = m.id === me.id, choosing = own && !m.civ;
    if (own && !m.pool.includes(picked)) picked = null;
    const incoming = mine && room.trades.some(([a, b]) => a === m.id && b === me.id);
    const outgoing = mine && room.trades.some(([a, b]) => a === me.id && b === m.id);
    return h("section", {class:"card pool" + (own ? " own" : "") + (m.civ ? " done" : "")},
      h("header", {}, h("h2", {}, own ? t.yourPool : m.name),
        m.id === room.owner && h("small", {class:"tag"}, t.owner), !m.here && h("small", {class:"tag away"}, t.away),
        h("span", {class:"grow"}), h("span", {class:"state"}, m.civ ? `${t.chosen} ${civName(m.civ)}` : t.choosing),
        owner && !own && removal(room, m)),
      choosing && h("p", {class:"muted"}, t.choose),
      h("div", {class:"civs"}, m.pool.map(civ => {
        const props = {class:"civ" + (m.civ === civ ? " taken" : m.civ ? " passed" : ""), "data-key":`${m.id}-${civ}`};
        const inside = [portrait(civ), h("span", {}, civName(civ))];
        return choosing ? h("button", {type:"button", ...props, "aria-pressed":String(civ === picked),
          onclick:() => { picked = civ; draw(last); }}, inside) : h("div", props, inside);
      })),
      choosing && button(picked ? t.lockCiv(civName(picked)) : t.chooseOne, () => send("civ", {civ:picked}), "primary wide",
        {disabled:!picked, "data-key":"civ"}),
      incoming && h("div", {class:"offer"}, h("p", {}, t.tradeAsk(m.name)),
        button(t.accept, () => send("accept", {player:m.id}), "primary", {"data-key":"accept" + m.id}),
        button(t.decline, () => send("withdraw", {giver:m.id, taker:me.id}), "", {"data-key":"decline" + m.id})),
      !own && !incoming && mine && !mine.civ && !m.civ && !room.draft.free && h("div", {class:"row end"}, outgoing && h("small", {}, t.tradeSent),
        outgoing ? button(t.withdraw, () => send("withdraw", {giver:me.id, taker:m.id}), "small", {"data-key":"trade" + m.id})
          : button(t.trade, () => send("offer", {player:m.id}), "small", {"data-key":"trade" + m.id})));
  }

  function matchCard(room, mine) {
    const m = room.match, live = ["ready", "playing"].includes(room.state);
    const playing = room.state === "playing" && m.state === "open", started = playing && m.starts === 0;
    const seat = id => m.seats.indexOf(id);
    const names = side => side.map(i => room.members.find(p => p.id === m.seats[i])?.name).join(t.comma);
    let title, detail;
    if (room.state === "over") {
      const {sides, winner, reason} = m.result, won = winner !== null && sides;
      title = won ? t.won(t.side[winner], names(sides[winner])) : reason === "draw" ? t.draw : t.noWinner;
      detail = t.ended(t.reasons[reason], m.result.turn);
    } else if (room.state === "aside") [title, detail] = [m.failed ? t.failed : t.asideTitle, t.asideHelp];
    else if (room.state === "ready") [title, detail] = [room.ahead ? t.queue(room.ahead) : t.allReady, t.openEarly];
    else if (!playing) [title, detail] = [m.map > 1 ? t.remaking : t.making, t.openEarly];
    else if (started) [title, detail] = [m.status.paused ? t.pausedTurn(m.status.turn) : t.turn(m.status.turn), t.returnHelp];
    else if (m.starts !== null) [title, detail] = [t.countdown(m.starts), t.countdownHelp];
    else [title, detail] = [t.gather, t.gatherHelp];
    const doing = p => started ? m.status.seats.includes(seat(p.id)) ? "inGame" : p.opened ? "loading" : "gone"
      : p.ready && playing ? "isReady" : p.opened ? "inRoom" : "notOpened";
    return h("section", {class:"card match"}, h("h2", {"aria-live":"polite"}, title), h("p", {class:"muted"}, detail),
      live && h("ul", {class:"seats"}, room.members.map(p => h("li", {class:["inGame", "isReady"].includes(doing(p)) ? "locked" : ""},
        portrait(p.civ), h("b", {}, p.name), h("small", {}, civName(p.civ)), h("span", {class:"grow"}),
        h("span", {class:"state"}, t[doing(p)])))),
      mine && live && button(started ? t.returnGame : t.openGame, () => openGame(code), "primary wide", {"data-key":"open"}),
      mine && live && !launcher && h("p", {class:"muted"}, t.noLauncher),
      m && !["making", "dropped"].includes(m.state) && h("a", {class:"button wide", href:"/live.html#" + room.code}, mine ? t.liveMine : t.live),
      mine && room.state === "ready" && m && button(t.shelve, () => send("shelve"), "wide", {"data-key":"shelve"}),
      room.state === "over" && (room.custom ? h("p", {class:"muted"}, t.unscored)
        : h("a", {class:"button wide", href:"#/scores"}, t.scores)),
      room.state === "over" && room.custom && h("a", {class:"button wide", href:"#/match/" + m.id}, t.details),
      mine && room.state === "aside" && button(t.resume, () => send("resume"), "primary wide", {"data-key":"resume"}));
  }

  function draw(room) {
    last = room;
    const mine = room.members.find(m => m.id === me.id), owner = room.owner === me.id;
    const drafted = !["open", "draft"].includes(room.state);
    const inside = mine && ["open", "draft", "ready", "playing"].includes(room.state) ? room.code : null;
    if (inside !== (me.room === room.code ? room.code : null)) { me.room = inside; bar(); }
    if (inside) tell(room.state);
    const alert = room.state === "draft" && mine && !mine.civ;
    const state = room.state === "playing" && room.match.starts !== 0 ? "starting" : room.state;
    document.title = (alert ? "● " : "") + `${t[state]} · ${room.code} · ${t.title}`;
    const members = [...room.members].sort((a, b) => (b.id === me.id) - (a.id === me.id));
    const focus = document.activeElement?.dataset?.key;
    root.replaceChildren(...[
      h("div", {class:"head"}, h("a", {class:"button quiet", href:"#/"}, "← " + t.back),
        h("div", {class:"ticket"}, h("small", {}, t.roomCode), h("strong", {class:"code"}, room.code),
          button(t.copy, () => copy(room.code), "small", {"data-key":"copy"})),
        h("span", {class:"state " + room.state, "aria-live":"polite"}, t[state]), h("span", {class:"grow"}),
        mine && !room.match && button(t.leave, () => ask(t.leaveAsk, room.state !== "open" && t.redraft, () => send("leave")), "danger", {"data-key":"leave"})),
      drafted && matchCard(room, mine),
      room.state === "open" ? h("div", {class:"split"}, seats(room, mine, owner), settingsCard(room, owner, send))
        : h("div", {class:"pools"}, members.map(m => pool(room, m, mine, owner && !room.match)), settingsCard(room, owner, send))].filter(Boolean));
    if (focus) root.querySelector(`[data-key="${CSS.escape(focus)}"]`)?.focus();
  }
  // The page draws the room again after every change. Typing a message must survive that.
  let drawn = "";
  const page = {every:1500, load:() => api("room?code=" + encodeURIComponent(code)).then(withSetup), show:({chat:lines, ...room}) => {
    // Everyone is in Civ V now.
    page.every = room.state === "playing" ? 15000 : 1500;
    chat.show(lines, room.members.some(m => m.id === me.id));
    const text = JSON.stringify(room);
    if (text !== drawn) { drawn = text; draw(room); }
  }};
  return page;
}

const points = value => value.toFixed(1);
const change = value => h("span", {class:value > 0 ? "up" : value < 0 ? "down" : ""}, (value > 0 ? "+" : value < 0 ? "−" : "") + points(Math.abs(value)));
const person = (id, name) => h("a", {class:"person", href:"#/player/" + encodeURIComponent(id)}, name);
const rate = (wins, played) => played ? Math.round(wins / played * 100) + "%" : "–";
// Times arrive in Beijing time, like the old records.
const stamp = time => time.slice(5).replace("-", "/").replace("T", " ");
function grid(heads, rows) {
  return h("div", {class:"scroll"}, h("table", {}, h("thead", {}, h("tr", {}, heads.map(x => h("th", {scope:"col"}, x)))),
    h("tbody", {}, rows.map(cells => h("tr", {}, cells.map(c => h("td", {}, c)))))));
}
function matchList(matches, player) {
  return h("div", {class:"games"}, matches.map(m => {
    const own = m.sides.findIndex(side => side.some(p => p.id === player));
    return h("article", {class:"game" + (own < 0 || m.winner === null ? "" : own === m.winner ? " won" : " lost")},
      h("header", {}, matchLink(m.id, sizeName(m.sides[0].length + m.sides[1].length)), h("time", {}, stamp(m.time)),
        m.mine && h("small", {}, t.ratio + " " + ratioText(m.mine)), h("span", {class:"grow"}), h("small", {}, m.reason ? t.ended(t.reasons[m.reason], m.turn) : m.added ? t.addedRecord : t.oldRecord),
        location.hash !== "#/match/" + m.id && h("a", {class:"button quiet", href:"#/match/" + encodeURIComponent(m.id)}, t.details)),
      h("div", {class:"teams"}, m.sides.filter(side => side.length).map((side, i) => h("ul", {class:i === m.winner ? "winner" : ""},
        h("li", {class:"result"}, m.winner === null ? m.reason === "draw" ? t.draw : !i && t.noResult : i === m.winner ? t.win : t.loss),
        side.map(p => h("li", {}, p.civ && portrait(p.civ), person(p.id, p.name), p.civ && h("small", {}, civName(p.civ)),
          h("span", {class:"grow"}), p.after !== undefined && change(p.delta), p.after !== undefined && h("small", {class:"after"}, points(p.after))))))));
  }));
}

function scoresView() {
  const root = h("div", {class:"stack"});
  $("page").replaceChildren(root);
  return {every:30000, load:() => api("scores"), show:data => {
    const standing = row => row.rank ?? (row.host ? t.organizer : t.unranked(data.needed - row.teamPlayed));
    if (me.stats !== data.stats) { me.stats = data.stats; bar(); }
    root.replaceChildren(h("section", {class:"card"}, h("h2", {}, t.scores), h("p", {class:"muted"}, t.scoreHelp(data.needed)),
      data.rows.length ? grid([t.rank, t.name, t.score, t.record, t.winRate, t.teamGames, t.duels, t.lastChange, t.prize], data.rows.map(row => [
        h("span", {class:row.rank ? "rank" : "muted unranked"}, standing(row)), person(row.id, row.name), h("b", {}, points(row.score)),
        t.winLoss(row.wins, row.losses), rate(row.wins, row.played), row.teamPlayed, row.duels, change(row.lastDelta),
        row.prize ? t.money(Number(row.prize.toFixed(2))) : "–"])) : h("p", {class:"empty"}, t.noGames)),
      data.matches.length > 0 && h("section", {class:"card"}, h("h2", {}, t.recent), matchList(data.matches)));
  }};
}

async function copy(code) {
  // The clipboard API needs HTTPS. Fall back to a selection.
  const box = h("textarea", {class:"offscreen", readonly:true}, code);
  document.body.append(box);
  box.select();
  const done = document.execCommand("copy");
  box.remove();
  if (done) toast(t.copied);
}

let shown = "";
async function refresh() {
  const current = view, mark = ++turn;
  if (!current) return;
  clearTimeout(timer);
  try {
    const data = await current.load();
    if (mark !== turn) return;  // A newer answer is on its way.
    const text = JSON.stringify(data);
    if (text !== shown) { shown = text; current.show(data); }
    document.body.classList.remove("offline");
  } catch (error) {
    if (mark !== turn) return;
    if (error.code === "signed_out") return signedOut();
    if (["room_unknown", "player_unknown", "match_unknown", "stats_closed"].includes(error.code)) {
      toast(explain(error), true);
      if (error.code === "room_unknown") me.room = null;
      location.hash = error.code === "room_unknown" ? "#/" : "#/scores";
      return;
    }
    if (error.code === "offline" && !document.body.classList.contains("offline")) toast(explain(error), true);
    document.body.classList.toggle("offline", error.code === "offline");
  }
  // Nobody is looking at a hidden page. It catches up as soon as someone does.
  timer = setTimeout(refresh, document.hidden ? Math.max(current.every, 30000) : current.every);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden && view) refresh(); });

function route() {
  clearTimeout(timer);
  turn++;
  view = null;
  shown = "";
  bar();
  if (!me) return signIn();
  document.body.className = "";
  const [, page, value] = location.hash.split("/");
  view = page === "room" && /^[0-9A-Z]{6}$/.test(value ?? "") ? roomView(value) : page === "scores" ? scoresView()
    : page === "player" && value ? playerView(decodeURIComponent(value)) : page === "match" && value ? matchView(decodeURIComponent(value))
    : page === "stats" ? statsView() : lobbyView();
  refresh();
}

async function start() {
  try { me = await api("me"); }
  catch (error) {
    if (error.code === "offline") { toast(explain(error), true); setTimeout(start, 3000); return; }
    me = null;
  }
  route();
}
window.addEventListener("hashchange", route);
document.addEventListener("click", event => {
  for (const menu of document.querySelectorAll("details.menu[open]")) if (!menu.contains(event.target)) menu.open = false;
});
api("civs").then(value => { civs = value; }).catch(() => {}).finally(start);
