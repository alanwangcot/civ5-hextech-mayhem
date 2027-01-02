"use strict";
// The launcher's own pages. They run only inside the launcher window. Data comes from
// /api/ addresses that the launcher answers itself, and buttons send it named commands.
const bridge = window.chrome.webview;
const $ = id => document.getElementById(id);
const all = (selector, use) => document.querySelectorAll(selector).forEach(use);
let words = {}, letters = null, language = "", now = null, site = {}, tab = "match";

const send = (name, value = "", on = false) => bridge.postMessage(JSON.stringify({name, value, on}));

// The page is written in Simplified Chinese. The launcher supplies the English and Traditional wording.
function T(text, ...values) {
  if (words[text] !== undefined) text = words[text];
  else if (letters) text = Array.from(text, letter => letters[letter] ?? letter).join("");
  return text.replace(/\{(\d)\}/g, (_, place) => values[place] ?? "");
}

// Text goes in through text nodes, never as markup.
function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props ?? {})) {
    if (value === undefined || value === false || value === null) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "class") el.className = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  el.append(...children.flat(Infinity).filter(child => child !== null && child !== undefined && child !== false && child !== ""));
  return el;
}

async function get(path, query = {}) {
  const answer = await fetch(path + "?" + new URLSearchParams(query));
  const value = await answer.json();
  if (!answer.ok) throw new Error(value.error);
  return value;
}

function choices(select, names, value) {
  select.replaceChildren(...names.map((name, i) => h("option", {value:name.id ?? i}, name.name ?? name)));
  select.value = value;
}

// ---- Window ----

// The website is a second view over the middle of the window. Dialogs need that space for themselves.
function place() {
  const area = $("stage").getBoundingClientRect(), scale = window.devicePixelRatio;
  const on = tab === "match" && !document.querySelector("dialog[open]");
  bridge.postMessage(JSON.stringify({name:"place", on,
    top:Math.round(area.top * scale), bottom:Math.round((window.innerHeight - area.bottom) * scale)}));
}

function openTab(name) {
  if (name === tab && name === "match") send("home");
  tab = name;
  all("#tabs button", button => {
    const open = button.id === "tab-" + name;
    button.setAttribute("aria-selected", open);
    button.tabIndex = open ? 0 : -1;
    $(button.getAttribute("aria-controls")).hidden = !open;
  });
  place();
  renderLaunch();
  if (name === "cards") cards.open();
  if (name === "notes") notes.open();
}

function show(id) {
  if (!$(id).open) $(id).showModal();
  place();
}

async function translate() {
  const page = await get("/api/words");
  words = page.words ?? {};
  letters = page.letters;
  document.documentElement.lang = page.language;
  document.title = T("文明海斗");
  // Every fixed text keeps its Simplified Chinese original as the key.
  all("[data-t]", el => el.textContent = T(el.dataset.t ||= el.textContent));
  all("[data-name]", el => el.setAttribute("aria-label", T(el.dataset.name)));
  all("[data-hint]", el => { el.placeholder = T(el.dataset.hint); el.setAttribute("aria-label", T(el.dataset.hint)); });
  choices($("language"), page.languages.map((id, i) => ({id, name:page.names[i]})), page.language);
  $("language").setAttribute("aria-label", T("语言"));
  cards.forget();
  notes.forget();
}

const stages = {open:"等待所有人确认", draft:"正在选择文明", ready:"可以进入游戏", playing:"对局进行中", aside:"对局已暂存", over:"对局已结束"};
// The settings page can open an installed game while the website is still loading.
function localPlay() {
  return !now.edition && tab === "mod" && !now.running && (!site.room || site.alone);
}

function roomLine() {
  if (now.waiting) return T("正在等待服务器准备对局…");
  if (!now.edition && (site.alone || localPlay())) {
    if (site.link === "offline" && now.installedId) return T("离线游玩");
    return now.installed || now.latest || T("文明海斗");
  }
  if (site.alone === "multi") return T("联机模组");
  if (site.alone) return T("不进入房间");
  if (!site.room) return T("正在连接对战网站…");
  return T("房间 {0}", site.room) + (stages[site.state] ? " · " + T(stages[site.state]) : "");
}

// Civ V can stay open between matches. Only another version of the mod needs a new start.
function launchText() {
  if (!now.edition && !now.running && !now.installedId && (site.alone || localPlay())) return T("安装并启动");
  if (!now.running) return T("启动游戏");
  return now.restart && site.link === "open" && ["ready", "playing"].includes(site.state) ? T("重启并进入") : T("回到游戏");
}

function renderLaunch() {
  const action = localPlay() ? "play" : site.alone;
  $("launch").disabled = !now.can.includes("launch") || Boolean(action) && !now.running && !now.can.includes(action);
  $("launch-text").textContent = launchText();
  $("room").textContent = roomLine();
}

function render() {
  all("[data-do]", el => el.disabled = !now.can.includes(el.dataset.do));
  const dev = !!now.edition;
  $("edition").textContent = T(now.edition);
  $("status").className = now.problem ? "problem" : now.busy ? "busy" : "";
  $("status").lastElementChild.textContent = now.status;
  $("status").title = now.status;
  renderLaunch();
  $("restart").hidden = !now.update;
  $("restart").textContent = T("重启更新 {0}", now.update);

  const offline = site.link === "offline";
  $("connection-title").textContent = offline ? T("无法连接对战网站") : T("正在连接对战网站…");
  $("connection-text").textContent = offline ? T(now.installedId ? "已安装的模组仍可离线游玩。进入对战房间需要网络连接。" : "请检查网络连接，然后重试。") : "";
  $("connection-actions").hidden = !offline;

  $("installed").textContent = now.installed ?? T("未安装");
  $("installed").title = now.installedId ?? "";
  $("copy").hidden = !now.installedId;
  $("latest").textContent = now.latest ?? "—";
  $("latest").title = now.latestId ?? "";
  const current = now.installedId && now.installedId === now.latestId;
  const plain = now.matchInstalled?.endsWith("-bnw-mp-probe");
  $("mod-use").textContent = T(dev ? "不经过网站房间，直接用 Steam 打开装好模组的文明 5。" :
    plain ? "已安装原版 BNW。安装文明海斗后即可使用海克斯。" :
    now.matchManual ? "当前版本由你手动安装。更新时，请下载新版 ZIP 并替换原文件。" :
    now.installedId && !now.matchInstalled ? "旧版仍可离线游玩。更新一次即可使用同一个版本玩单人游戏和加入对战房间。" :
    "单人和联机共用同一个版本。安装后也能离线玩单人游戏。");
  $("mod-options").hidden = dev;
  $("dev-options").hidden = !dev;
  $("show-multiplayer").hidden = !dev;
  $("dev-restore").hidden = $("dev-remove").hidden = !dev;
  $("dlc-folder").hidden = dev;
  $("restore-mods").hidden = dev || !now.can.includes("mod-restore");
  $("update").textContent = T(dev ? "仅更新模组" : !now.installedId || plain ? "安装模组" : "更新模组");
  $("update").className = dev ? "" : "gold";
  $("update").hidden = !dev && (current || now.matchManual);
  $("mod-current").hidden = dev || !current;
  $("mod-current").textContent = T("已是最新版");
  $("manual").disabled = !now.can.includes("mod-zip");
  $("other-builds").disabled = !now.can.includes("mod-check");
  $("play").textContent = now.play;
  $("pin").checked = now.pinned;
  $("game").textContent = now.game ?? T("Steam 游戏目录未找到");
  $("automatic").checked = now.automatic;
  $("hangs").checked = now.hangs;
  $("retry").hidden = !now.retry;
  $("observer-panel").hidden = !now.edition;
  $("observer").textContent = now.observer ?? T("未安装");
  $("observer-install").textContent = now.observer ? T("更新观战") : T("安装观战");
  $("launcher").textContent = T("启动器 {0}", now.launcher);
  $("launcher-news").textContent = [now.update ? T("新版本 {0} 已下载，重启后生效。", now.update) : now.updateProblem ?? T("启动器会自动检查更新。"),
    now.elevated && T("启动器正以管理员身份运行。平时不需要这样做。")].filter(Boolean).join(" ");
  multiplayer.render();
  video.render();
  report.render();
}

bridge.addEventListener("message", async event => {
  now = event.data.launcher;
  site = event.data.site;
  if (now.language !== language) {
    language = now.language;
    await translate();
  }
  render();
  cards.follow(now.installedId);
  notes.follow(now.installedId);
  if (document.body.hidden) {
    document.body.hidden = false;
    openTab(tab);
  }
});

// ---- A list with one selected row, used by the encyclopedia and the patch notes ----

function picker(list, chosen) {
  let keys = [], current = -1;
  function select(index, tell = true) {
    if (index < 0 || index >= keys.length) return;
    list.children[current]?.setAttribute("aria-selected", false);
    current = index;
    const row = list.children[index];
    row.setAttribute("aria-selected", true);
    list.setAttribute("aria-activedescendant", row.id);
    row.scrollIntoView({block:"nearest"});
    if (tell) chosen(keys[index]);
  }
  list.addEventListener("click", event => {
    const row = event.target.closest("[role=option]");
    if (row) select([...list.children].indexOf(row));
  });
  function move(event) {
    const page = Math.max(1, Math.floor(list.clientHeight / 50) - 1);
    const step = {ArrowDown:1, ArrowUp:-1, PageDown:page, PageUp:-page, Home:-keys.length, End:keys.length}[event.key];
    if (!step) return;
    event.preventDefault();
    select(Math.max(0, Math.min(keys.length - 1, current + step)));
  }
  list.addEventListener("keydown", move);
  return {move, select, fill(rows, wanted) {
    keys = rows.map(row => row.key);
    current = -1;
    list.scrollTop = 0;
    list.removeAttribute("aria-activedescendant");
    list.replaceChildren(...rows.map((row, i) => {
      row.view.id = `${list.id}-${i}`;
      row.view.setAttribute("role", "option");
      row.view.setAttribute("aria-selected", false);
      return row.view;
    }));
    select(Math.max(0, keys.indexOf(wanted)), false);
    return keys[current];
  }};
}

// ---- Encyclopedia ----

const cards = (() => {
  let options = null, odds = null, tier = 0, code = "", shown = "", build, asked = 0;
  const list = picker($("results"), key => { code = key; details(); });
  const number = id => Number($(id).value) || 0;

  function icon(card) {
    const view = h("i", {class:"icon"});
    // One sheet holds every icon. A few cards have none.
    if (card.icon === null) view.classList.add("none");
    else {
      const columns = options.iconColumns, place = value => `calc(var(--size) * ${-value})`;
      view.style.backgroundSize = place(-columns);
      view.style.backgroundPosition = place(card.icon % columns) + " " + place(Math.floor(card.icon / columns));
    }
    return view;
  }

  // The turn of each round depends on the game speed.
  async function setup() {
    const speed = number("speed"), kept = {category:number("category"), round:number("round"), rules:number("rules")};
    options = await get("/api/encyclopedia", {speed});
    $("tier").replaceChildren(...options.tiers.map((name, i) => h("button", {type:"button", "aria-pressed":String(i === tier), onclick() {
      tier = i;
      [...$("tier").children].forEach((button, place) => button.setAttribute("aria-pressed", place === i));
      search();
    }}, name)));
    choices($("category"), options.categories, kept.category);
    choices($("round"), options.rounds, kept.round);
    choices($("rules"), options.rules, kept.rules);
    choices($("speed"), options.speeds, speed);
    $("speed").disabled = !options.hasSpeeds;
    $("show-odds").hidden = !options.hasOdds;
  }

  async function search() {
    const ask = ++asked;
    const found = await get("/api/cards", {query:$("query").value, tier, category:number("category"),
      round:number("round"), rules:number("rules")});
    if (ask !== asked) return;
    $("count").textContent = found.count;
    const key = found.cards.map(card => card.code).join();
    const wanted = found.exact ? found.cards[0].code : code;
    if (key !== shown || wanted !== code) {
      shown = key;
      const rows = found.cards.map(card => ({key:card.code, view:h("li", {class:"tier-" + card.tier},
        icon(card), h("span", {}, card.name), h("small", {class:"tier"}, card.label))}));
      const chosen = list.fill(rows, wanted);
      if (chosen) code = chosen;
    }
    await details(!found.cards.length);
  }

  async function details(none) {
    const view = $("card");
    if (none === true) return view.replaceChildren(h("div", {class:"empty"}, h("h2", {}, T("没有找到匹配的海克斯")),
      h("p", {class:"muted"}, T("可以尝试较短的关键词，或调整筛选条件。"))));
    const wanted = code, card = await get("/api/card", {code, round:number("round"), speed:number("speed")});
    if (wanted !== code) return;
    view.className = "scroll tier-" + card.tier;
    view.replaceChildren(
      h("div", {class:"title"}, icon(card), h("div", {}, h("p", {class:"tier"}, card.tag), h("h1", {}, card.title),
        card.english && h("p", {class:"muted"}, card.english))),
      h("ul", {class:"facts"}, h("li", {}, card.offered), card.requirements.map(text => h("li", {}, text))),
      h("h2", {}, card.heading),
      ...card.effects.map(effect => h("p", {class:"effect"}, effect.rounds && h("b", {}, effect.rounds), effect.text)),
      h("p", {class:"muted"}, T("卡文版本 {0}", options.build)));
    view.scrollTop = 0;
  }

  function drawOdds() {
    const speed = number("odds-speed");
    $("odds-rows").replaceChildren(...odds.rows.map((row, i) => {
      const bar = h("div", {class:"odds"}, row.widths.map(() => h("i")));
      row.widths.forEach((width, place) => bar.children[place].style.flexGrow = width);
      return h("tr", {}, h("td", {}, T("第 {0} 轮", i + 1)), h("td", {}, row.turns[speed]), h("td", {}, bar),
        row.odds.map(text => h("td", {}, text)));
    }));
    $("odds-mix").textContent = odds.mix;
  }

  async function open() {
    if (!options) {
      await setup();
      shown = "";
      await search();
    }
    $("query").focus();
  }

  $("query").addEventListener("input", search);
  $("query").addEventListener("keydown", event => { if (["ArrowDown", "ArrowUp"].includes(event.key)) list.move(event); });
  for (const id of ["category", "round", "rules"]) $(id).addEventListener("change", search);
  $("speed").addEventListener("change", async () => { await setup(); await details(!shown); });
  $("filters").addEventListener("submit", event => event.preventDefault());
  $("filters").addEventListener("reset", event => {
    event.preventDefault();
    $("query").value = "";
    for (const id of ["category", "round", "rules"]) $(id).value = 0;
    $("tier").children[0].click();
    $("query").focus();
  });
  $("show-odds").addEventListener("click", async () => {
    odds = await get("/api/odds");
    choices($("odds-speed"), options.speeds, number("speed"));
    drawOdds();
    show("odds");
  });
  $("odds-speed").addEventListener("change", () => {
    drawOdds();
    $("speed").value = $("odds-speed").value;
    $("speed").dispatchEvent(new Event("change"));
  });

  return {
    open,
    forget() { options = null; if (tab === "cards" && !document.body.hidden) open(); },
    // Another installed mod can bring other cards.
    follow(id) { if (id === build) return; build = id; cards.forget(); }
  };
})();

// ---- Patch notes ----

const notes = (() => {
  let page = null, build, label = "";
  const list = picker($("versions"), key => { label = key; draw(); });

  function draw() {
    const entry = page.entries.find(entry => entry.label === label), view = $("note");
    view.replaceChildren(h("div", {class:"note"}, h("p", {class:"muted"}, entry.label, " · ", entry.date), h("h1", {}, entry.title),
      entry.sections.map(section => [h("h2", {}, section.heading), h("ul", {}, section.items.map(item => h("li", {}, item)))])));
    view.scrollTop = 0;
  }

  async function open() {
    if (page) return;
    page = await get("/api/notes");
    $("channel").textContent = page.channel;
    label = list.fill(page.entries.map(entry => ({key:entry.label, view:h("li", {}, h("span", {}, entry.label, h("small", {}, entry.date)),
      (entry.id === now.installedId || now.installedId?.startsWith(entry.id + "-") && entry.label === now.installed) &&
        h("span", {class:"tag"}, T("已安装")))})), label);
    draw();
  }

  return {
    open,
    forget() { page = null; if (tab === "notes" && !document.body.hidden) open(); },
    follow(id) { if (id === build) return; build = id; notes.forget(); }
  };
})();

// ---- Civ V's video options ----

const video = (() => {
  const four = ["最低", "低", "中", "高"], shadow = ["关闭", "低", "中", "高"], three = ["低", "中", "高"];
  // Named and ordered as in Civ V's own menu. A field without a list is a switch.
  const groups = [
    ["屏幕", ["FullScreen", "显示方式", ["窗口", "全屏"]], ["window", "窗口大小", []],
      ["MSAASamples", "抗锯齿", {1:"关闭", 2:"2x", 4:"4x", 8:"8x"}], ["WaitForVSync", "垂直同步"]],
    ["画质", ["LeaderQuality", "领袖场景", four], ["OverlayLevel", "地图覆盖层", three], ["ShadowLevel", "阴影", shadow],
      ["FOWLevel", "战争迷雾", four], ["TerrainDetailLevel", "地形细节", four], ["TerrainTessLevel", "地形曲面细分", three],
      ["TerrainShadowQuality", "地形阴影", shadow], ["TerrainWaterQuality", "水体", three], ["TextureQuality", "纹理", ["低", "高"]]],
    ["其他", ["HDStrategicView", "高清战略视图"], ["UseGPUDecompress", "用显卡解码纹理"],
      ["MinimizeGrayTiles", "减少拖动地图时的灰色地块（可能卡顿）"], ["FadeShadows", "拉远时淡出阴影"]]
  ];
  let page = null, saved = {};
  const field = name => $("video-fields").querySelector(`[name=${name}]`);
  const values = () => Object.fromEntries([...$("video-fields").querySelectorAll("[name]")].map(el =>
    [el.name, el.type === "checkbox" ? String(Number(el.checked)) : el.value]));

  function control(name, label, list) {
    const now = name === "window" ? page.window : page.values[name];
    if (now === undefined || now === null) return null;
    if (!list) {
      const box = h("input", {type:"checkbox", name});
      box.checked = Boolean(now);
      return h("label", {class:"switch"}, box, h("span", {}, T(label)));
    }
    let entries = name === "window" ? page.windows.map(size => [size, size.replace("x", " × ")]) : Object.entries(list);
    // Civ V has no high leader scenes in DirectX 9.
    if (name === "LeaderQuality" && page.file === "DirectX 9") entries = entries.slice(0, -1);
    const select = h("select", {name}, entries.map(([value, text]) => h("option", {value}, T(text))));
    // A value from outside the menu stays until the player picks another.
    if (!entries.some(([value]) => value === String(now))) select.prepend(h("option", {value:now}, String(now)));
    select.value = now;
    return h("label", {class:"setting"}, h("span", {}, T(label)), select);
  }

  function screen() {
    const full = field("FullScreen")?.value === "1";
    if (field("window")) field("window").closest("label").hidden = full;
    if ($("video-full")) $("video-full").hidden = !full;
  }

  function render() {
    if (!page) return;
    const note = !page.file ? T("请先启动一次文明 5，让它生成画面设置。") :
      now.playing ? T("文明 5 正在运行。请退出后再改，或者在游戏的选项里修改。") :
      T("这里修改的是文明 5 的 {0} 版本，下次启动时生效。", page.file);
    $("video-note").textContent = note;
    for (const el of $("video-fields").querySelectorAll("[name]")) el.disabled = !now.can.includes("video");
    $("video-save").hidden = !page.file;
  }

  async function open() {
    page = await get("/api/video");
    $("video-fields").replaceChildren(...(page.file ? groups : []).map(([title, ...fields]) => h("section", {},
      h("h3", {}, T(title)), fields.map(entry => control(...entry)),
      title === "屏幕" && h("p", {id:"video-full", class:"muted"}, T("全屏时使用你上次在游戏里选择的分辨率。")))));
    screen();
    saved = values();
    render();
    show("video");
  }

  $("show-video").addEventListener("click", open);
  $("video-fields").addEventListener("change", screen);
  $("video-save").addEventListener("click", () => {
    const changed = Object.entries(values()).filter(([name, value]) => value !== saved[name]);
    if (changed.length) send("video", JSON.stringify(Object.fromEntries(changed)));
  });
  return {render};
})();

// ---- Report ----

const report = (() => {
  let open = null;
  async function load() {
    const content = await get("/api/report");
    $("report-summary").textContent = content.summary;
    $("report-preview").value = content.preview;
    $("report-preview").setSelectionRange(0, 0);
    $("report-dump").checked = content.dump;
    $("report-dump-row").hidden = !content.dump;
    $("report-steps").value = "";
    show("report");
    $("report-steps").focus();
  }
  for (const name of ["report-send", "report-save"])
    $(name).addEventListener("click", () => send(name, $("report-steps").value, $("report-dump").checked));
  $("report").addEventListener("cancel", event => { event.preventDefault(); send("report-close"); });
  return {render() {
    $("report-problem").textContent = now.problem && open ? now.status : "";
    if (now.report === open) return;
    open = now.report;
    if (open) load();
    else { $("report").close(); place(); }
  }};
})();

// ---- Manual ZIPs, plain BNW and specific versions for old saves ----

const multiplayer = (() => {
  const rules = $("match-rules");
  let lastPrompt = 0, eui = false, manual = false;
  function label(id) {
    if (!now.edition && id === now.latestId) return now.latest;
    if (!now.edition && id === now.installedId) return now.installed;
    return id;
  }
  function choose(wanted) {
    const builds = [{id:"bnw", name:T("最新原版对战版本")}];
    if (now.edition || manual) builds.unshift({id:"chm", name:T("最新联机版本")});
    for (const id of [now.matchRequested, now.matchInstalled])
      if (id && !builds.some(row => row.id === id) && (id === wanted || id !== now.matchLatest)) builds.push({id, name:label(id)});
    choices(rules, builds, builds.some(row => row.id === wanted) ? wanted : builds[0].id);
  }
  function refresh() {
    const dev = !!now.edition;
    const latest = ["chm", "bnw"].includes(rules.value);
    const target = latest ? (rules.value === "chm" ? now.matchLatest : now.bnwLatest) : rules.value;
    const installed = target && target === now.matchInstalled;
    $("multiplayer-title").textContent = T(dev ? "联机模组" : manual ? "手动安装" : "其他版本");
    $("match-builds").hidden = manual;
    $("match-installed").textContent = (dev ? now.matchInstalled : now.installed) || T("未安装");
    $("match-target").textContent = target ? label(target) : "—";
    $("match-target").title = target || "";
    $("match-check").hidden = !latest;
    $("match-install").hidden = dev || installed || now.matchManual;
    $("match-zip").className = manual || now.problem || $("match-install").hidden ? "gold" : "aqua";
    $("match-restore").hidden = !now.can.includes("mod-restore");
    $("match-actions").hidden = manual;
    $("match-keep-row").hidden = $("match-policy").hidden = !dev || now.matchManual;
    $("match-keep").checked = now.keepMatch !== false;
    $("manual-title").hidden = manual;
    $("match-launch").hidden = !dev && (manual || !installed);
    $("match-launch").textContent = T(dev && latest ? "启动联机游戏" : "启动所选版本");
    $("stock-ui").setAttribute("aria-pressed", !eui);
    $("eui-ui").setAttribute("aria-pressed", eui);
    $("match-help").textContent = T(eui ? "EUI 版需要已安装兼容的 UI_bc1。ZIP 不包含 EUI。" : "使用原版界面时，请将 UI_bc1 移出 Assets/DLC。");
    if (now.matchManual) $("match-help").textContent += " " + T("启动器会保留你手动安装的文件。切换版本前请自行移出。");
    $("match-message").textContent = now.status;
    $("match-message").className = now.problem ? "problem" : "muted";
  }
  function open(id, zipOnly = false) {
    manual = zipOnly;
    choose(id);
    refresh();
    show("multiplayer");
  }
  $("manual").addEventListener("click", () => open("chm", true));
  function newest(id) {
    open(id);
    if (now.can.includes("mod-check")) send("mod-check", id);
  }
  $("other-builds").addEventListener("click", () => newest("bnw"));
  $("show-multiplayer").addEventListener("click", () => newest("chm"));
  rules.addEventListener("change", () => {
    refresh();
    if (["chm", "bnw"].includes(rules.value) && now.can.includes("mod-check")) send("mod-check", rules.value);
  });
  $("stock-ui").addEventListener("click", () => { eui = false; refresh(); });
  $("eui-ui").addEventListener("click", () => { eui = true; refresh(); });
  $("match-keep").addEventListener("change", () => send("mod-keep", "", $("match-keep").checked));
  for (const element of $("multiplayer").querySelectorAll("button[data-do]"))
    element.addEventListener("click", () => {
      send(element.dataset.do, rules.value, eui);
      if (element.dataset.do === "multi") $("multiplayer").close();
    });
  return {render() {
    if (now.matchPrompt && lastPrompt !== now.matchPrompt) {
      lastPrompt = now.matchPrompt;
      open(now.matchRequested);
    } else if ($("multiplayer").open) {
      choose(rules.value);
      refresh();
    }
  }};
})();

// ---- Buttons ----

all("button[data-do]", button => {
  if (!button.closest("#multiplayer") && !["report-send", "report-save", "video-save"].includes(button.id)) button.addEventListener("click", () => send(button.dataset.do));
});
for (const id of ["pin", "automatic", "hangs"]) $(id).addEventListener("change", () => {
  // The launcher may ask first. The switch moves once it agrees.
  const on = $(id).checked;
  $(id).checked = !on;
  send(id, "", on);
});
$("language").addEventListener("change", () => send("language", $("language").value));
$("again").addEventListener("click", () => send("home"));
$("launch").addEventListener("click", () => {
  if (localPlay()) return send("play");
  if (tab !== "match") openTab("match");
  send("launch");
});
$("show-licenses").addEventListener("click", async () => {
  const texts = await get("/api/licenses");
  $("licenses-text").textContent = texts.map(entry => `${entry.name}\n\n${entry.text}`).join("\n\n\n");
  show("licenses");
});
all("#tabs button", button => button.addEventListener("click", () => openTab(button.id.slice(4))));
$("tabs").addEventListener("keydown", event => {
  const step = {ArrowRight:1, ArrowLeft:-1}[event.key], tabs = [...$("tabs").children];
  if (!step) return;
  const next = tabs[(tabs.indexOf(document.activeElement) + step + tabs.length) % tabs.length];
  openTab(next.id.slice(4));
  next.focus();
});
all("dialog", dialog => dialog.addEventListener("close", place));
window.addEventListener("resize", place);
window.addEventListener("unhandledrejection", event => {
  $("status").className = "problem";
  $("status").lastElementChild.textContent = event.reason.message;
});
send("hello");
