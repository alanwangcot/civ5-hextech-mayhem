// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
"use strict";
// The live map of one room, for the site and the administrator's panel. The
// server decides what this viewer may see. This page only draws what arrives.
(function () {
  const english = localStorage.getItem("language") === "en";
  const say = (zh, en) => english ? en : zh;
  const [code, start] = location.hash.slice(1).split("/");
  const names = {full:say("全图", "Full map"), west:say("西队", "West"), east:say("东队", "East"), own:say("我方视野", "My side")};
  const WHERE = {open:say("房间正在等待玩家", "The room is waiting for players"), draft:say("正在选择文明", "Choosing civilizations"),
    ready:say("正在等待比赛服务器", "Waiting for the match server"), aside:say("对局已保存，尚未继续", "The match is saved and not running"),
    over:say("对局已结束", "The match is over"), playing:say("正在准备地图", "Preparing the map")};
  const POLL = 1000, RETRY = 3000, FINISHED = 15000;
  let book = null, cast = null, world = null, units = null, state = null, wanted = start || "full", timer = 0, round = 0;

  const home = () => { location.href = state?.admin ? "/" : "/#/room/" + code; };
  function note(text) {
    const box = document.getElementById("note");
    box.hidden = !text;
    if (box.textContent !== text) box.textContent = text;
  }
  // Terrain and works, in the order live.py sends them. Marks: 1 pillaged, 2 broken road, 4 out of sight.
  function tile([i, terrain, kind, feature, resource, improvement, route, owner, rivers, marks, yields]) {
    return {i, terrain, kind, feature, resource, improvement, route, owner, rivers, yields,
      pillaged:Boolean(marks & 1), routePillaged:Boolean(marks & 2), fog:Boolean(marks & 4)};
  }
  const key = unit => unit.owner + "/" + unit.id;
  const place = c => book.names.cities[c.nameKey] ?? (c.nameKey ? c.name : book.names.cities[c.name] ?? c.name);
  const word = text => book.names.cities[text] ?? book.words[text] ?? text;

  function take(packet) {
    if (packet.world) {
      const {width, height} = packet.world;
      world = {...packet.world, live:true, turns:[], events:[], plots:Array.from({length:width * height}, (_, i) => ({i, hidden:true}))};
      units = new Map();
    }
    Object.assign(world, {turn:packet.turn, ms:packet.ms, hits:packet.hits ?? [],
      news:(packet.news ?? []).map(e => e.city ? {...e, city:word(e.city)} : e)});
    if (packet.plots?.length) {
      world.plots = world.plots.slice();
      for (const row of packet.plots) world.plots[row[0]] = tile(row);
    }
    for (const [owner, id] of packet.gone ?? []) units.delete(owner + "/" + id);
    for (const unit of packet.units ?? []) units.set(key(unit), unit);
    world.units = [...units.values()];
    if (packet.cities) world.cities = packet.cities.map(c => ({...c, name:place(c)}));
    if (packet.shot) world.shot = packet.shot;
    if (packet.players) world.roster = packet.players;
    // The server names the sides. Before that a player only knows their own.
    const side = id => state.sides ? state.sides.findIndex(seats => seats.includes(id)) : state.own.length ? Number(!state.own.includes(id)) : null;
    world.players = world.roster.map(p => p.minor ? {...p, name:p.barbarian ? say("蛮族", "Barbarians") : word(p.name),
      quests:p.quests?.map(q => ({...q, target:q.target && word(q.target)}))} :
      {...p, side:side(p.id), allies:p.allies?.map(word)});
    world.teams = state.sides ? null : [say("我", "You"), say("其他玩家", "Other players")];
    Object.assign(world, {view:state.view, own:state.own, views:state.views.map(id => ({id, name:names[id]}))});
  }

  function show() {
    cast ??= CHMCast({zh:!english, fixed:true, plain:state.mod === "bnw",
      exit:state.admin ? say("管理面板", "Panel") : say("返回房间", "Room"), close:home,
      look:view => { wanted = view; history.replaceState(null, "", `#${code}/${view}`); refresh(); },
      art:(kind, id) => book.art[kind]?.has(String(id)) ? `/live/${kind}/${id}.webp` : "",
      type:(kind, id) => book.types[kind]?.[id] ?? "",
      name:(kind, id) => book.names[kind]?.[id] ?? String(id ?? "")});
    cast.update(world);
  }
  function close() {
    cast?.destroy();
    cast = world = units = null;
  }

  async function refresh() {
    const mark = ++round;
    clearTimeout(timer);
    let wait = POLL;
    try {
      const query = new URLSearchParams({code, view:wanted});
      if (world) { query.set("session", world.session); query.set("after", world.seq); }
      const answer = await fetch("/api/live?" + query);
      const packet = await answer.json();
      if (mark !== round) return;
      if (answer.status === 401) { location.href = "/"; return; }
      if (answer.status === 404) { close(); note(say("没有找到这个房间", "Room not found")); return; }
      if (!answer.ok) throw new Error(packet.error);
      // A remake is a new match with its own map.
      if (state && state.match !== packet.match) close();
      state = packet;
      if (packet.waiting) {
        close();
        note(`${code} · ${WHERE[packet.state] ?? ""}`);
        wait = RETRY;
      } else if (packet.world || world) {
        take(packet);
        Object.assign(world, {session:packet.session, seq:packet.seq});
        show();
        note(packet.state === "playing" ? packet.paused ? say("对局已暂停", "Paused") : "" : WHERE[packet.state]);
        if (packet.state !== "playing") wait = FINISHED;
      }
    } catch (error) {
      if (mark !== round) return;
      if (!(error instanceof TypeError)) console.error(error);
      note(say("连接中断，正在重试", "Connection lost. Retrying"));
      wait = RETRY;
    }
    // A hidden tab catches up when someone looks at it again.
    timer = setTimeout(refresh, document.hidden ? 20000 : wait);
  }
  document.addEventListener("visibilitychange", () => { if (!document.hidden && book) refresh(); });
  window.addEventListener("hashchange", () => location.reload());

  document.documentElement.lang = say("zh-CN", "en");
  document.title = say("文明海斗 · 观战 ", "Hextech Mayhem · Live ") + code;
  async function open() {
    try {
      const file = await fetch(`/live/names-${say("zh", "en")}.json`);
      book = file.ok ? await file.json() : {names:{cities:{}}, types:{}, words:{}, art:{}};
    } catch {
      note(say("连接中断，正在重试", "Connection lost. Retrying"));
      return setTimeout(open, RETRY);
    }
    book.art = Object.fromEntries(Object.entries(book.art).map(([kind, ids]) => [kind, new Set(ids)]));
    refresh();
  }
  open();
})();
