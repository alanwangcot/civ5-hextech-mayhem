"use strict";
// A room's settings card, the two forms behind it and saved presets. The administrator's page uses the forms too.
// The page brings the shared helpers: t, lang, civs, h, button, portrait, civName, explain and signedOut.
let setup = null;  // Everything a room can choose, with the game's own names

Object.assign(TEXT.zh, {
  tournamentRoom:"比赛房间", customRoom:"自定义房间", custom:"自定义", roomKind:"房间类型",
  tournamentHelp:"除了回合计时，设置都是固定的。结果计入积分。人数可以随时调整，直到所有人确认。",
  customHelp:"自己决定地图、规则和选文明的方式。结果不计入积分和统计。",
  fixed:"固定", fixedHelp:"比赛房间的设置是固定的，只有回合计时可以开关。", on:"开", off:"关",
  timerOwner:"切换后，所有人需要重新确认。对局照样计入积分。", timerOthers:"房主可以开关计时。对局照样计入积分。",
  unscored:"自定义对局不计入积分和统计。", lockCustomHelp:"所有人确认后，人数和设置不能再改，然后开始选文明。",
  edit:"修改", loadPreset:"载入方案", savePreset:"存为方案", presetName:"方案名称", noPresets:"还没有保存的方案。",
  presetHelp:"方案只保存在你的账号里。同名的方案会被替换。", presetSaved:"方案已保存。", load:"载入", delete:"删除",
  deleteAsk:n => `删除方案“${n}”？`, close:"关闭", saveHelp:"保存后，所有人需要重新确认。",
  editSettings:"修改对局设置", editDraft:"修改选文明方式", map:"地图", worldSize:"地图大小", rules:"规则", difficulty:"难度", era:"起始时代",
  cityStates:"城邦", barbarians:"蛮族", turnTimer:"回合计时", victories:"胜利方式", turnLimit:"回合上限", more:"其他规则",
  barbarian:{normal:"正常", none:"移除蛮族", raging:"蛮族之怒"}, autoTimer:"自动", noTimer:"不限时", seconds:n => `${n} 秒`,
  noTimerHelp:"不限时的对局里，每个回合都等所有人结束。有人掉线超过两分钟后，由 AI 代打。", fewerStates:"地图放不下时，游戏会减少城邦。", noReligion:"从工业时代或更晚开始的对局没有宗教。", usualStates:n => `默认（${n} 个）`, states_:n => n ? `${n} 个` : "无城邦",
  usualTurns:n => `默认（${n} 回合）`, turns:n => `${n} 回合`, turnHelp:"到回合上限时，分数最高的玩家所在的一方获胜。留空使用默认值。",
  noVictory:"无，只能认输或全部消灭", noTime:"没有上限", none:"无", draftWay:"选文明", dealt:"随机分配", freePick:"自由选择",
  dealtHelp:"系统给每人随机分配几个文明，每人从中选一个。", freeHelp:"每人从所有未禁用的文明里选一个，不能重复，先锁定的先得。",
  each:"每人文明数", banHelp:n => `点击文明来禁用或恢复。已禁用 ${n} 个。`, clearBans:"全部恢复", noBans:"没有禁用文明", modName:{chm:"海克斯", bnw:"原版美丽新世界"},
});
Object.assign(TEXT.zh.errors, {
  settings:"设置无效，请刷新页面后再试。", world_small:"这张地图太小，容纳不下所有玩家。", turns:"回合上限需要在 20 到 1500 之间。", turns_time:"设置回合上限需要开启时间胜利。",
  timer_marathon:"马拉松速度没有自动计时，请选择固定时间。", too_many_bans:"禁用的文明太多，剩下的不够分配。", not_custom:"比赛房间的设置是固定的。",
  civ_taken:"这个文明刚刚被别人锁定了。", preset_name:"方案名称需要 1 到 24 个字。", presets_full:"最多保存 20 个方案，请先删除一些。",
  preset_unknown:"这个方案已经不存在。",
});
Object.assign(TEXT.en, {
  tournamentRoom:"Tournament", customRoom:"Custom", custom:"Custom", roomKind:"Room type",
  tournamentHelp:"Every setting is fixed except the turn timer. The result counts towards the scores. The size can change until everyone locks in.",
  customHelp:"Choose your own map, rules and draft. The result doesn't count towards scores or statistics.",
  fixed:"Fixed", fixedHelp:"Tournament rooms have fixed settings. Only the turn timer can be switched.", on:"On", off:"Off",
  timerOwner:"Everyone has to lock in again after a switch. The match still counts.", timerOthers:"The host can switch the timer. The match still counts.",
  unscored:"Custom matches don't count towards scores or statistics.",
  lockCustomHelp:"Once everyone locks in, the size and settings are final and civilizations are picked.",
  edit:"Edit", loadPreset:"Load preset", savePreset:"Save as preset", presetName:"Preset name", noPresets:"No saved presets yet.",
  presetHelp:"Presets are kept in your account. One with the same name is replaced.", presetSaved:"Preset saved.", load:"Load", delete:"Delete",
  deleteAsk:n => `Delete the preset “${n}”?`, close:"Close", saveHelp:"Everyone has to lock in again after a change.",
  editSettings:"Match settings", editDraft:"Civilization draft", map:"Map", worldSize:"Map size", rules:"Rules", difficulty:"Difficulty", era:"Starting era",
  cityStates:"City-states", barbarians:"Barbarians", turnTimer:"Turn timer", victories:"Victories", turnLimit:"Turn limit", more:"Other rules",
  barbarian:{normal:"Normal", none:"None", raging:"Raging"}, autoTimer:"Automatic", noTimer:"No limit", seconds:n => `${n} s`,
  noTimerHelp:"Without a timer, a turn lasts until everyone has ended it. An AI plays for someone who has been gone for two minutes.", fewerStates:"The game drops city-states that don't fit on the map.", noReligion:"Matches that start in the Industrial Era or later have no religion.", usualStates:n => `Default (${n})`, states_:n => n ? String(n) : "None",
  usualTurns:n => `Default (${n})`, turns:n => String(n), turnHelp:"At the limit, the side with the highest scoring player wins. Leave it empty for the default.",
  noVictory:"None. Concede or eliminate", noTime:"No limit", none:"None", draftWay:"Civilizations", dealt:"Random deal", freePick:"Free pick",
  dealtHelp:"Everyone is dealt a few random civilizations and picks one of them.",
  freeHelp:"Everyone picks any civilization that isn't banned. No repeats. The first to lock it gets it.",
  each:"Options each", banHelp:n => `Select a civilization to ban or allow it. ${n} banned.`, clearBans:"Allow all", noBans:"No banned civilizations",
  modName:{chm:"Hextech Mayhem", bnw:"Brave New World, no mod"},
});
Object.assign(TEXT.en.errors, {
  settings:"Those settings aren't valid. Refresh the page and try again.", world_small:"That map is too small for everyone.", turns:"The turn limit has to be between 20 and 1500.",
  turns_time:"A turn limit needs the time victory.", timer_marathon:"Marathon has no automatic timer. Choose a fixed time.",
  too_many_bans:"Too many bans. There aren't enough civilizations left.", not_custom:"Tournament rooms have fixed settings.",
  civ_taken:"Someone just locked that civilization.", preset_name:"Use 1 to 24 characters.", presets_full:"You can keep 20 presets. Delete some first.",
  preset_unknown:"That preset no longer exists.",
});

const named = entry => entry[lang];
const label = key => named(setup.texts[key]);

async function withSetup(room) {
  if (!setup) setup = await api("setup");
  // Every allowed civilization is on offer in a free pick, except those already locked.
  if (room.draft.free) {
    const taken = room.members.map(m => m.civ);
    for (const m of room.members) m.pool = m.civ ? [m.civ] : m.id !== me.id ? [] :
      Object.keys(civs).filter(civ => !room.draft.bans.includes(civ) && !taken.includes(civ));
  }
  return room;
}

function kindTabs(kind, choose) {
  return h("div", {class:"tabs", role:"group", "aria-label":t.roomKind}, ["tournament", "custom"].map(value =>
    button(t[value + "Room"], () => choose(value), "", {"aria-pressed":String(value === kind), "data-key":value})));
}

const timerName = value => value === "auto" ? t.autoTimer : value ? t.seconds(value) : t.noTimer;
function chosenRows(s) {
  const map = setup.maps[s.map], world = setup.worlds[s.world], timed = s.victories.includes("VICTORY_TIME");
  const list = (keys, table) => keys.map(key => named(table[key])).join(t.comma);
  return [[t.map, named(map)], [t.worldSize, named(world)],
    ...Object.entries(map.options).map(([id, option]) => [label(option.name), label(option.values[s.options[id]])]),
    [t.speed, named(setup.speeds[s.speed])], [t.difficulty, named(setup.difficulties[s.difficulty])], [t.era, named(setup.eras[s.era])],
    [t.cityStates, s.cityStates === null ? t.usualStates(world.cityStates) : t.states_(s.cityStates)],
    [t.barbarians, t.barbarian[s.barbarians]], [t.turnTimer, timerName(s.timer)],
    [t.turnLimit, timed ? s.turns ? t.turns(s.turns) : t.usualTurns(setup.speeds[s.speed].turns) : t.noTime],
    [t.victories, s.victories.length ? list(s.victories, setup.victories) : t.noVictory],
    [t.more, s.rules.length ? list(s.rules, setup.rules) : t.none]];
}

function timerSwitch(room, owner, send) {
  const on = Boolean(room.settings.timer), free = owner && room.state === "open";
  return h("div", {class:"timer"}, h("div", {}, h("b", {}, t.turnTimer), h("span", {class:"state"}, timerName(room.settings.timer)),
      free ? button("", () => send("timer", {on:!on}), "switch", {role:"switch", "aria-checked":String(on), "aria-label":t.turnTimer, "data-key":"timer"})
        : h("span", {class:"tag"}, on ? t.on : t.off)),
    room.state === "open" && h("p", {class:"muted"}, owner ? t.timerOwner : t.timerOthers), !on && h("p", {class:"muted"}, t.noTimerHelp));
}

// Everyone sees every setting. A tournament room greys out what its creator can't change.
function settingsCard(room, owner, send) {
  const open = room.state === "open", d = room.draft, fixed = !room.custom;
  const tools = kind => !fixed && h("div", {class:"tools"},
    owner && open && button(t.edit, () => (kind === "settings" ? settingsForm : draftForm)(room, edit(kind)), "small", {"data-key":"edit-" + kind}),
    owner && open && button(t.loadPreset, () => loadForm(room, kind), "small", {"data-key":"load-" + kind}),
    button(t.savePreset, () => saveForm(room, kind), "small", {"data-key":"save-" + kind}));
  const edit = kind => value => api("room/" + kind, {code:room.code, value}).then(refresh);
  const rows = chosenRows(room.settings).filter(([name]) => !fixed || name !== t.turnTimer);
  return h("section", {class:"card custom" + (fixed ? " fixed" : "")}, h("h2", {}, t.settings, fixed && h("small", {class:"tag"}, t.fixed)),
    fixed ? h("p", {class:"muted"}, t.fixedHelp) : h("p", {class:"notice"}, t.unscored), fixed && timerSwitch(room, owner, send),
    !fixed && owner && open && setup.mods.length > 1 && h("div", {class:"tabs", role:"group"}, setup.mods.map(mod =>
      button(t.modName[mod], () => send("mod", {mod}), "", {"aria-pressed":String(mod === room.mod), "data-key":"mod-" + mod}))),
    h("dl", {class:"chosen"}, [...(setup.mods.length > 1 ? [["Mod", t.modName[room.mod]]] : []), ...rows].map(([name, value]) =>
      h("div", {}, h("dt", {}, name), h("dd", {}, value)))), tools("settings"),
    h("h3", {}, t.draftWay, h("small", {}, d.free ? t.freePick : `${t.dealt} · ${t.options(d.options)}`)),
    h("p", {class:"muted"}, d.free ? t.freeHelp : t.dealtHelp),
    h("h3", {}, t.bans), d.bans.length ? h("div", {class:"bans"}, d.bans.map(civ => h("span", {}, portrait(civ), civName(civ))))
      : h("p", {class:"muted"}, t.noBans), tools("draft"),
    h("p", {class:"muted sides"}, t.sides), room.seed && h("p", {class:"muted seed"}, `${t.seed} ${room.seed}`));
}

// A form over the page. build() draws its fields again after each change. The form closes once save() is done.
function sheetDialog(title, build, save, wide = true) {
  const body = h("div", {class:"body"}), error = h("p", {class:"error", role:"alert"});
  const go = button(t.save, async () => {
    go.disabled = true;
    error.textContent = "";
    try {
      await save();
      box.close();
    } catch (problem) {
      if (problem.code === "signed_out") { box.close(); return signedOut(); }
      error.textContent = explain(problem);
      go.disabled = false;
    }
  }, "primary");
  const box = h("dialog", {class:"sheet-dialog" + (wide ? " wide-dialog" : ""), "aria-label":title}, h("h2", {}, title), body,
    h("div", {class:"foot"}, error, h("div", {class:"row end"}, button(t.cancel, () => box.close()), go)));
  const draw = () => {
    const focus = document.activeElement?.dataset?.key, top = body.scrollTop;
    body.replaceChildren(...build(draw).flat().filter(Boolean));
    body.scrollTop = top;
    if (focus) body.querySelector(`[data-key="${CSS.escape(focus)}"]`)?.focus();
  };
  box.addEventListener("close", () => box.remove());
  document.body.append(box);
  draw();
  box.showModal();
  return box;
}

const choice = (name, key, options, current, onchange) => h("label", {}, h("span", {}, name),
  h("select", {"aria-label":name, "data-key":key, onchange:event => onchange(event.target.value)}, options.map(([value, text]) =>
    h("option", {value, selected:String(value) === String(current)}, text))));
const entries = table => Object.entries(table).map(([key, entry]) => [key, named(entry)]);
const checks = (table, chosen, draw) => h("div", {class:"checks"}, Object.entries(table).map(([key, entry]) => h("label", {},
  h("input", {type:"checkbox", checked:chosen.includes(key), "data-key":key, onchange:event => {
    if (event.target.checked) chosen.push(key); else chosen.splice(chosen.indexOf(key), 1);
    draw();
  }}), h("span", {}, named(entry), entry.help && h("small", {}, named(entry.help))))));

// The source has the settings, the number of players and, if wanted, its own help line. save(value) sends the result.
function settingsForm(source, save) {
  const s = structuredClone(source.settings);
  const set = (name, draw) => value => { s[name] = value; draw(); };
  sheetDialog(t.editSettings, draw => {
    const map = setup.maps[s.map], world = setup.worlds[s.world], marathon = s.speed === "GAMESPEED_MARATHON";
    const timed = s.victories.includes("VICTORY_TIME");
    if (marathon && s.timer === "auto") s.timer = 120;
    if (!timed) s.turns = 0;
    // Diplomatic Victory is a vote in the World Congress.
    const victories = Object.entries(setup.victories).filter(([key]) => key !== "VICTORY_DIPLOMATIC" || !s.rules.includes("GAMEOPTION_NO_LEAGUES"));
    return [h("h3", {}, t.map), h("div", {class:"fields"},
      choice(t.map, "map", entries(setup.maps), s.map, value => {
        s.map = value;
        s.options = Object.fromEntries(Object.entries(setup.maps[value].options).map(([id, option]) => [id, option.usual]));
        draw();
      }),
      choice(t.worldSize, "world", entries(setup.worlds).filter(([key]) => setup.worlds[key].players >= source.size), s.world, set("world", draw)),
      Object.entries(map.options).map(([id, option]) => choice(label(option.name), "option" + id,
        Object.entries(option.values).map(([value, text]) => [value, label(text)]), s.options[id], value => { s.options[id] = Number(value); }))),
    h("p", {class:"muted"}, named(map.help)),
    h("h3", {}, t.rules), h("div", {class:"fields"},
      choice(t.speed, "speed", entries(setup.speeds).reverse(), s.speed, set("speed", draw)),
      choice(t.difficulty, "difficulty", entries(setup.difficulties).reverse(), s.difficulty, set("difficulty", draw)),
      choice(t.era, "era", entries(setup.eras), s.era, set("era", draw)),
      choice(t.barbarians, "barbarians", Object.entries(t.barbarian), s.barbarians, set("barbarians", draw)),
      choice(t.cityStates, "cityStates", [["", t.usualStates(world.cityStates)],
        ...Array.from({length:setup.cityStates + 1}, (_, n) => [n, t.states_(n)])], s.cityStates ?? "",
        value => { s.cityStates = value === "" ? null : Number(value); draw(); }),
      choice(t.turnTimer, "timer", ["auto", 0, 30, 45, 60, 90, 120, 180, 240, 300, 600].filter(v => !marathon || v !== "auto")
        .map(value => [value, timerName(value)]), s.timer, value => { s.timer = value === "auto" ? value : Number(value); draw(); })),
    s.cityStates !== 0 && h("p", {class:"muted"}, t.fewerStates),
    s.timer === 0 && h("p", {class:"muted"}, t.noTimerHelp),
    setup.eras[s.era].noReligion && h("p", {class:"muted"}, t.noReligion),
    h("h3", {}, t.victories), checks(Object.fromEntries(victories), s.victories, draw),
    timed && h("div", {class:"fields"}, h("label", {}, h("span", {}, t.turnLimit), h("input", {type:"number", min:20, max:1500, inputmode:"numeric",
      "data-key":"turns", value:s.turns || null, placeholder:setup.speeds[s.speed].turns, onchange:event => { s.turns = Math.round(Number(event.target.value)); }}))),
    timed && h("p", {class:"muted"}, t.turnHelp),
    h("h3", {}, t.more), checks(setup.rules, s.rules, draw), h("p", {class:"muted"}, source.help ?? t.saveHelp)];
  }, () => save(s));
}

function draftForm(source, save) {
  const d = structuredClone(source.draft);
  sheetDialog(t.editDraft, draw => {
    const flip = civ => { d.bans = d.bans.includes(civ) ? d.bans.filter(c => c !== civ) : [...d.bans, civ]; draw(); };
    return [h("div", {class:"tabs", role:"group", "aria-label":t.draftWay}, [false, true].map(free =>
      button(free ? t.freePick : t.dealt, () => { d.free = free; draw(); }, "", {"aria-pressed":String(free === d.free), "data-key":"free" + free}))),
    h("p", {class:"muted"}, d.free ? t.freeHelp : t.dealtHelp),
    !d.free && h("div", {class:"fields"}, choice(t.each, "options", Array.from({length:10}, (_, n) => [n + 1, n + 1]), d.options,
      value => { d.options = Number(value); })),
    h("h3", {}, t.bans, d.bans.length > 0 && button(t.clearBans, () => { d.bans = []; draw(); }, "small", {"data-key":"clear"})),
    h("p", {class:"muted"}, t.banHelp(d.bans.length)),
    h("div", {class:"civs ban-list"}, Object.keys(civs).map(civ => h("button", {type:"button", class:"civ" + (d.bans.includes(civ) ? " banned" : ""),
      "aria-pressed":String(d.bans.includes(civ)), "data-key":"ban-" + civ, onclick:() => flip(civ)}, portrait(civ), h("span", {}, civName(civ))))),
    h("p", {class:"muted"}, source.help ?? t.saveHelp)];
  }, () => save(d));
}

function saveForm(room, kind) {
  const name = h("input", {maxlength:24, autocomplete:"off", "data-key":"name"});
  const box = sheetDialog(t.savePreset, () => [h("label", {class:"line"}, h("span", {}, t.presetName), name), h("p", {class:"muted"}, t.presetHelp)],
    async () => {
      await api("preset/save", {code:room.code, kind, name:name.value});
      await refresh();
      toast(t.presetSaved);
    }, false);
  name.addEventListener("keydown", event => { if (event.key === "Enter") box.querySelector(".foot .primary").click(); });
  name.focus();
}

async function loadForm(room, kind) {
  const list = h("div", {class:"presets"});
  const box = h("dialog", {"aria-label":t.loadPreset}, h("h2", {}, t.loadPreset), list,
    h("div", {class:"row end"}, button(t.close, () => box.close())));
  const show = async () => {
    const rows = (await api("presets")).filter(p => p.kind === kind);
    list.replaceChildren(...rows.length ? rows.map(p => h("div", {class:"row"}, h("b", {}, p.name), h("span", {class:"grow"}),
      button(t.load, async () => { box.close(); await act("room/preset", {code:room.code, id:p.id}); }, "primary small"),
      button(t.delete, () => ask(t.deleteAsk(p.name), null, async () => { await act("preset/remove", {id:p.id}); await show().catch(() => {}); }),
        "danger small"))) : [h("p", {class:"muted"}, t.noPresets)]);
  };
  try { await show(); }
  catch (error) { return error.code === "signed_out" ? signedOut() : toast(explain(error), true); }
  box.addEventListener("close", () => box.remove());
  document.body.append(box);
  box.showModal();
}
