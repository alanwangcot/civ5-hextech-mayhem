"use strict";

const $ = id => document.getElementById(id);
const icon = name => `<svg aria-hidden="true" class="icon"><use href="#${name}"/></svg>`;
const esc = s => s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
const sides = ["left", "right"];
const team = {left:"左队", right:"右队"};
const mapName = size => size < 3 ? "高地" : "盘古大陆";
const signed = v => v ? (v > 0 ? "+" : "−") + Math.abs(v).toFixed(1) : "—";
const stamp = time => time.replaceAll("-", ".").replace("T", " ");
const now = () => new Date(Date.now() + 8 * 3600000).toISOString().slice(0, 16);
const uuid = () => crypto.randomUUID();
const key = "chm.scorekeeper.2026";
let db = {players: [], matches: []};
let {rows, games} = Scoring.replay(db);
let saved = null, canStore = true, historyOpen = false, toastTimer;
let size = 3, editId = null, slots, winner, manualTime = false;

function warn(message) {
  $("warning").textContent = message;
  $("warning").hidden = !message;
  $("storage").hidden = !!message;
}

function notify(message) {
  clearTimeout(toastTimer);
  $("toast").textContent = message;
  $("toast").hidden = false;
  toastTimer = setTimeout(() => $("toast").hidden = true, 2800);
}

function openDialog(title, html, className = "") {
  $("toast").hidden = true;
  $("modal").className = className;
  $("dialogTitle").textContent = title;
  $("content").innerHTML = html;
  if (!$("modal").open) $("modal").showModal();
  $("modal").scrollTop = 0;
}

function closeDialog() {
  $("modal").close();
  $("content").replaceChildren();
}

$("close").onclick = closeDialog;
$("modal").onkeydown = event => {
  if (event.key === "Escape") {
    event.preventDefault();
    closeDialog();
  }
};

function confirmChange(title, message, action, run) {
  openDialog(title, `<div class="dialog-body"><p>${message}</p><div class="end">
    <button id="back">取消</button><button class="danger" id="confirm">${action}</button></div></div>`);
  $("back").onclick = closeDialog;
  $("confirm").onclick = () => {
    closeDialog();
    try { run(); } catch (err) { notify(err.message); }
  };
}

function load() {
  try {
    saved = localStorage.getItem(key);
  } catch {
    canStore = false;
    warn("浏览器不允许本机保存。关闭前请在「数据备份」中导出记录。");
    return;
  }
  if (!saved) return;
  try {
    const data = JSON.parse(saved);
    ({rows, games} = Scoring.replay(data));
    db = data;
  } catch {
    canStore = false;
    warn("本机记录无法读取，已暂停自动保存，避免覆盖原记录。请从备份恢复。");
  }
}

// Commit the roster and results together. Standings are always derived from these facts.
function commit(next, restoring = false) {
  const result = Scoring.replay(next);
  if (canStore || restoring) {
    const raw = JSON.stringify(next);
    let stale = false;
    try {
      stale = localStorage.getItem(key) !== saved;
      if (!stale) {
        localStorage.setItem(key, raw);
        saved = raw;
        canStore = true;
        warn("");
      }
    } catch {
      canStore = false;
      warn("本次改动只保留在当前页面。关闭前请在「数据备份」中导出记录。");
    }
    if (stale) {
      const message = "其他窗口已修改记录，请刷新页面后再操作。";
      warn(message);
      throw new Error(message);
    }
  }
  db = next;
  ({rows, games} = result);
  $("query").value = "";
}

function render() {
  $("playerCount").textContent = rows.length;
  $("gameCount").textContent = games.length;
  $("boardTab").setAttribute("aria-pressed", !historyOpen);
  $("historyTab").setAttribute("aria-pressed", historyOpen);
  $("share").disabled = !rows.length;
  $("add").hidden = !rows.length;
  $("filter").hidden = historyOpen ? games.length < 6 : rows.length < 9;
  renderList();
  renderEntry();
}

function empty() {
  const noPlayers = !rows.length;
  $("list").innerHTML = `<div class="empty ${noPlayers ? "start" : ""}">
    <svg class="empty-art" viewBox="0 0 180 115" fill="none" aria-hidden="true">
      <path d="M90 2 138 29v54l-48 28-48-28V29Z" fill="#ecf7f5"/>
      <path d="M9 82h162m-148 9h134m-110 10h86" stroke="#d9e8e8" stroke-linecap="round"/>
      <path d="M57 41H42q0 24 25 22m56-22h15q0 24-25 22" stroke="#d8a054" stroke-width="5"/>
      <path d="M86 65h8v18h-8z" fill="#c68935"/>
      <path d="M60 30h60v14q0 28-30 29T60 44Z" fill="#eeb758"/>
      <path d="M90 30h30v14q0 28-30 29" fill="#daa049"/>
      <path d="M57 28h66v6H57z" fill="#ffcf78"/>
      <path d="m90 38 10 13-10 15-10-15Z" fill="#007e78"/>
      <path d="M90 38v17l-10-4Z" fill="#8ce2d6"/>
      <path d="M73 80h34l4 8H69Z" fill="#133c4c"/>
      <path d="M66 88h48v6H66Z" fill="#316272"/>
      <path d="m30 27 3 7 7 3-7 3-3 7-3-7-7-3 7-3Zm117 28 2 5 5 2-5 2-2 5-2-5-5-2 5-2Z" fill="#82c6be"/>
      <path d="m126 10 2 5 5 2-5 2-2 5-2-5-5-2 5-2Z" fill="#e7b76c"/>
    </svg>
    <h2>${noPlayers ? "添加首批参赛选手" : "还没有对局记录"}</h2>
    <p>${noPlayers ? "每人从 1000 分起步，可批量粘贴选手名单。" : "记分后可在这里查看战报、修改或撤销赛果。"}</p>
    <button class="primary" id="first">${icon(noPlayers ? "plus" : "swords")}${noPlayers ? "添加选手" : "记录首场赛果"}</button></div>`;
  $("first").onclick = () => noPlayers ? playerForm() : $("editor").scrollIntoView({behavior:"smooth"});
}

function avatar(row) {
  return `<span class="avatar c${row.id.charCodeAt(0) % 5}" aria-hidden="true">${esc([...row.name][0])}</span>`;
}

function renderList() {
  if (!rows.length || (historyOpen && !games.length)) return empty();
  const filter = $("query").value.toLowerCase().trim();
  const match = p => p.name.toLowerCase().includes(filter);
  if (historyOpen) {
    const history = games.map((game, i) => {
      if (![...game.left, ...game.right].some(match)) return "";
      const n = game.left.length;
      const lines = sides.map(side => {
        const won = game.winner === side;
        return `<div class="entry"><span class="side ${side}">${team[side]}</span>
          <span class="lineup">${game[side].map(p => esc(p.name)).join("、")}</span>
          ${won ? '<span class="winner-mark">胜</span>' : ""}
          <b class="${won ? "up" : "loss"}">${signed(game[side][0].delta)}</b></div>`;
      }).join("");
      return `<article class="game" data-game="${i}">
        <div class="spread"><div class="meta"><b>第 ${i+1} 场</b>
        <span>${n}v${n} · ${mapName(n)}</span><time>${stamp(game.time)}</time></div>
        <div class="history-actions">
          <button class="link" data-action="report">${icon("camera")}战报</button>
          <button class="quiet square" data-action="edit" title="修改赛果" aria-label="修改第${i+1}场">${icon("edit")}</button>
          <button class="quiet square danger" data-action="delete" title="撤销本场" aria-label="撤销第${i+1}场">${icon("trash")}</button>
        </div></div>${lines}</article>`;
    }).reverse().join("");
    $("list").innerHTML = history || '<div class="caption">没有这位选手的对局。</div>';
    return;
  }
  const body = rows.map((row, i) => {
    if (!match(row)) return "";
    const rank = row.rank ? `<span class="medal m${row.rank}">${row.rank}</span>` : "—";
    const status = row.host ? "主办方" : row.rank ? row.rank <= 5 ? "前五名" : "已入榜" : `${row.played} / 5`;
    return `<tr>
      <td>${rank}</td>
      <td><button class="player" data-player="${i}" title="查看或编辑选手">${avatar(row)}<span class="name">${esc(row.name)}</span></button></td>
      <td class="score">${row.score.toFixed(1)}</td>
      <td class="last-delta ${row.lastDelta > 0 ? "up" : row.lastDelta < 0 ? "loss" : "faint"}">${signed(row.lastDelta)}</td>
      <td class="matches-played">${row.played}</td><td>${row.wins} / ${row.losses}</td>
      <td class="win-rate">${row.played ? Math.round(row.wins * 100 / row.played)+"%" : "—"}</td>
      <td><span class="tag ${row.rank ? row.rank <= 5 ? "prize" : "eligible" : ""}">${status}</span></td>
    </tr>`;
  }).join("");
  $("list").innerHTML = `<table class="board"><thead><tr><th>名次</th><th>选手</th><th>积分</th>
    <th class="last-delta">上局</th><th class="matches-played">场次</th><th>胜 / 负</th><th class="win-rate">胜率</th><th>状态</th></tr></thead>
    <tbody>${body || '<tr><td colspan="8">未找到选手</td></tr>'}</tbody></table>
    <p class="caption">满 5 场进入正式排名，未满 5 场按积分展示。点击昵称可查看详情或修改选手。</p>`;
}

function setTab(history) {
  historyOpen = history;
  $("query").value = "";
  render();
}

$("boardTab").onclick = () => setTab(false);
$("historyTab").onclick = () => setTab(true);
$("query").oninput = renderList;
$("list").onclick = event => {
  const button = event.target.closest("button");
  if (!button) return;
  if (button.dataset.player !== undefined) return playerForm(rows[button.dataset.player]);
  const article = button.closest("[data-game]");
  if (!article) return;
  const index = Number(article.dataset.game);
  const game = games[index];
  switch (button.dataset.action) {
    case "report": shareImage(game); break;
    case "edit":
      startGame(game);
      $("editor").scrollIntoView({behavior:"smooth", block:"nearest"});
      break;
    case "delete":
      confirmChange(`撤销第 ${index + 1} 场？`,
        `${stamp(game.time)}，${team[game.winner]}获胜。撤销后会按时间重算其后所有比赛的积分。`, "确认撤销", () => {
          commit({...db, matches:db.matches.filter(m => m.id !== game.id)});
          if (editId === game.id) startGame();
          render();
          notify("已撤销本场，积分已重算");
        });
  }
};

$("add").onclick = () => playerForm();
function playerForm(row, onAdded) {
  const detail = row ? `<div class="info">
    当前 ${row.score.toFixed(1)} 分 · ${row.wins} 胜 ${row.losses} 负 · 团队赛 ${row.teamWins} 胜<br>
    单挑${row.duels ? "已用" : "可用"} · ${row.host ? "主办方不参与排名" :
    row.prize ? "按当前排名预计可获 "+Number(row.prize.toFixed(2))+" 元" : "再完成 "+(3-row.played)+" 场可获参与奖资格"}</div>` : "";
  openDialog(row ? "选手详情" : "添加选手", `<form id="playerForm" class="form">
    ${detail}<label>${row ? "选手昵称" : "选手名单"}
      ${row ? `<input id="names" value="${esc(row.name)}" required>` :
        '<textarea id="names" rows="4" placeholder="每行一个昵称，也可以用逗号或顿号分隔" required autofocus></textarea><small>新选手初始 1000 分，昵称最多 24 个字。</small>'}
    </label>
    <label class="inline"><input type="checkbox" id="host" ${row?.host ? "checked" : ""}>主办方，只计分不参与排名</label>
    <div id="playerError" class="error" role="alert"></div>
    <div class="end">
      ${row && !row.played ? '<button type="button" id="removePlayer" class="danger">移除选手</button>' : ""}
      <button type="button" id="back">取消</button>
      <button class="primary" type="submit">${row ? "保存修改" : "确认添加"}</button>
    </div></form>`);
  $("back").onclick = closeDialog;
  if ($("removePlayer")) $("removePlayer").onclick = () => {
    confirmChange("移除选手？", `移除尚未参赛的「${esc(row.name)}」。`, "确认移除", () => {
      commit({...db, players:db.players.filter(p => p.id !== row.id)});
      for (const side of sides) slots[side] = slots[side].map(id => id === row.id ? null : id);
      render();
    });
  };
  $("playerForm").onsubmit = e => {
    e.preventDefault();
    const host = $("host").checked;
    const value = $("names").value.trim();
    const names = row ? [value] : value.split(/[\n,，、]+/).map(x => x.trim()).filter(Boolean);
    if (!names.length) return $("playerError").textContent = "请填写选手昵称。";
    const added = names.map(name => ({id:row ? row.id : uuid(), name, host}));
    const players = row ? db.players.map(p => p.id === row.id ? added[0] : p) : db.players.concat(added);
    try {
      commit({...db, players});
    } catch (err) {
      $("playerError").textContent = err.message;
      return;
    }
    closeDialog();
    if (onAdded) onAdded(added[0].id);
    if (!row && !editId && !onAdded && !slots.left.some(Boolean) && !slots.right.some(Boolean)) {
      if ([2,4,6,8].includes(players.length)) size = players.length/2;
      startGame();
    }
    setTab(false);
    notify(row ? "选手信息已更新" : `已添加 ${added.length} 位选手`);
  };
}

function startGame(game) {
  editId = game?.id ?? null;
  size = game?.left.length ?? size;
  winner = game?.winner ?? "";
  slots = {};
  for (const side of sides) slots[side] = game ? game[side].map(p => p.id) : Array(size).fill(null);
  manualTime = !!game;
  $("time").value = game ? game.time : now();
  renderEntry();
}

// Insert at the same point in time as replay(). A correction must use the original
// pre-game ratings, even when there are later matches on file.
function preGame() {
  const time = $("time").value;
  const index = editId ? db.matches.findIndex(m => m.id === editId) : db.matches.length;
  const before = db.matches.filter((m,i) => m.id !== editId && (m.time < time || (m.time === time && i < index)));
  const roster = before.length === games.length ? rows : Scoring.replay({...db, matches:before}).rows;
  const used = new Set();
  for (const m of db.matches) {
    if (m.id !== editId && m.left.length === 1) {
      used.add(m.left[0]);
      used.add(m.right[0]);
    }
  }
  return {players:new Map(roster.map(p => [p.id, p])), used, index:before.length+1};
}

function renderEntry() {
  const {players, used, index} = preGame();
  const oldNo = games.findIndex(g => g.id === editId) + 1;
  $("entryTitle").textContent = editId ? `修改第 ${oldNo} 场` : "记录赛果";
  $("cancelEdit").hidden = !editId;
  $("nextGame").textContent = `第 ${index} 场`;
  $("nextGame").hidden = !!editId;
  $("formats").innerHTML = [1,2,3,4].map(n =>
    `<button data-size="${n}" aria-pressed="${size === n}">${n}v${n}</button>`).join("");
  $("map").textContent = mapName(size);
  const hands = sides.map(side => slots[side].map(id => players.get(id)));
  const full = hands.every(hand => hand.every(Boolean));
  const preview = full ? Scoring.odds(...hands.map(hand => hand.map(p => p.score))) : null;
  $("teams").innerHTML = '<div class="pair">'+sides.map((side, i) => {
    const seats = hands[i].map((player, j) => {
      const selection = player ? `<span>${esc(player.name)}</span><small>${player.score.toFixed(1)}</small>` : icon("plus")+"选择选手";
      const clear = player ? `<button class="square" aria-label="移除${esc(player.name)}" data-clear="1">${icon("cross")}</button>` : "";
      return `<div class="slot ${player ? "filled" : ""}" data-side="${side}" data-slot="${j}">
        <button aria-label="${team[side]}第${j+1}位选手" title="${player ? esc(player.name) : "选择选手"}">${selection}</button>${clear}</div>`;
    }).join("");
    const mean = preview ? "均分 "+preview[side+"Avg"].toFixed(1) : hands[i].filter(Boolean).length+" / "+size;
    return `<div class="${side}"><div class="spread team-head"><b>${team[side]}</b><small>${mean}</small></div>${seats}</div>`;
  }).join("")+"</div>";
  const percent = preview && Math.round(preview.leftP * 1000) / 10;
  $("prediction").innerHTML = preview ? `<div class="spread">
    <span>${percent.toFixed(1)}%</span>预计胜率<span>${(100-percent).toFixed(1)}%</span></div>
    <div class="bar"><i style="width:${percent}%"></i><b></b></div>` : "";
  $("winner").innerHTML = sides.map(side => `<button data-winner="${side}" class="${side}" aria-pressed="${winner === side}">
    ${winner === side ? icon("check") : ""}${team[side]}胜${preview ? " "+signed(preview[side+"Gain"]) : ""}</button>`).join("");
  const available = rows.length - (size === 1 ? used.size : 0);
  let message = "";
  if (!$("time").validity.valid) message = "请选择比赛时间";
  else if (available < size*2) message = size === 1 && used.size ? "可单挑人数不足，每人限一场" : `还需添加 ${size*2 - available} 位选手`;
  else if (!full) message = size === 1 ? "全赛季每人仅计一场单挑" : "请按地图左右位置选择两队选手";
  else if (!winner) message = "请选择获胜方";
  $("submit").disabled = !!message;
  if (!message) {
    const points = preview[winner+"Gain"].toFixed(1);
    message = `胜方每人 +${points}　败方每人 −${points}`;
    if (index <= games.length - Number(!!editId)) message += "，并重算后续对局";
  }
  $("formMessage").textContent = message;
  $("submit").innerHTML = icon("check") + (editId ? "保存修改并重算" : "确认记分");
}

$("formats").onclick = e => {
  const n = Number(e.target.closest("button")?.dataset.size);
  if (!n || n === size) return;
  const {used} = preGame();
  for (const side of sides) {
    slots[side] = Array.from({length:n}, (_,i) => {
      const id = slots[side][i];
      return n === 1 && used.has(id) ? null : id ?? null;
    });
  }
  size = n;
  winner = "";
  renderEntry();
};
$("time").oninput = () => { manualTime = true; renderEntry(); };
$("winner").onclick = e => {
  const side = e.target.closest("button")?.dataset.winner;
  if (side) { winner = side; renderEntry(); }
};
$("cancelEdit").onclick = () => startGame();
$("teams").onclick = e => {
  const button = e.target.closest("button");
  if (!button) return;
  const {side, slot} = button.closest(".slot").dataset;
  const assign = id => { slots[side][slot] = id; renderEntry(); };
  if (button.dataset.clear) return assign(null);
  if (!rows.length) return playerForm(null, assign);
  const {players, used} = preGame();
  const taken = new Set([...slots.left, ...slots.right]);
  taken.delete(slots[side][slot]);
  const options = db.players.map(p => players.get(p.id));
  openDialog(`${team[side]} · 第 ${Number(slot)+1} 位选手`,
    `<input id="lookup" type="search" aria-label="查找选手" placeholder="搜索选手昵称" class="wide" autofocus>
     <div class="player-options" id="options"></div>
     <div class="spread"><small class="faint">${size===1 ? "已单挑的选手无法再次参加" : "显示本场赛前积分"}</small>
     <button class="link" id="extra">${icon("plus")}添加选手</button></div>`);
  const showOptions = () => {
    const q = $("lookup").value.toLowerCase().trim();
    $("options").innerHTML = options.map((p, i) => {
      if (!p.name.toLowerCase().includes(q)) return "";
      const reason = taken.has(p.id) ? "已上场" : size === 1 && used.has(p.id) ? "已单挑" : "";
      return `<button data-index="${i}" ${reason ? "disabled" : ""}>${avatar(p)}
        <span class="opt-name">${esc(p.name)}</span><small>${reason || p.score.toFixed(1)}</small></button>`;
    }).join("") || '<p class="faint">没有匹配的选手</p>';
  };
  showOptions();
  $("lookup").oninput = showOptions;
  $("lookup").onkeydown = event => {
    if (event.key === "Enter" && !event.isComposing) $("options").querySelector("button:enabled")?.click();
  };
  $("options").onclick = event => {
    const b = event.target.closest("button:enabled");
    if (!b) return;
    closeDialog();
    assign(options[Number(b.dataset.index)].id);
  };
  $("extra").onclick = () => playerForm(null, assign);
};

$("submit").onclick = () => {
  const result = {id:editId || uuid(), time:manualTime ? $("time").value : now(), winner,
    left:slots.left.slice(), right:slots.right.slice()};
  const matches = editId ? db.matches.map(m => m.id === editId ? result : m) : [...db.matches, result];
  try {
    commit({...db, matches});
  } catch (err) {
    $("formMessage").textContent = err.message;
    return;
  }
  startGame();
  render();
  shareImage(games.find(g => g.id === result.id), true);
};

function download(blob, filename) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 15000);
}

$("share").onclick = () => shareImage();
function shareImage(game, justSaved = false) {
  const index = games.findIndex(g => g.id === game?.id) + 1;
  const time = now();
  openDialog(game ? `${justSaved ? "已记分 · " : ""}第 ${index} 场战报` : "积分榜截图",
    `<div class="preview ${game ? "single" : ""}" id="preview"></div>
    <div class="share-tools" id="pageTools" hidden></div>
    <div class="share-tools">
      ${game ? '<button id="toBoard">积分榜截图</button>' : ""}
      <button id="copyPng">${icon("copy")}复制图片</button>
      <button class="primary" id="downloadPng">${icon("download")}保存 PNG</button>
    </div><div class="help" id="imageState" role="status"></div>`, "sharing");
  const pages = game ? [Poster.match(game,index)] : Poster.board(rows, games, stamp(time));
  let page = 0;
  const display = i => {
    page = i;
    $("imageState").textContent = "";
    $("preview").replaceChildren(pages[i]);
    $("preview").scrollTop = 0;
    if (pages.length > 1) {
      $("pageTools").hidden = false;
      $("pageTools").innerHTML = `<button id="prev" ${!i ? "disabled" : ""}>上一张</button>
        <span class="inline">第 ${i+1} / ${pages.length} 张</span><button id="next" ${i+1===pages.length ? "disabled" : ""}>下一张</button>`;
      $("prev").onclick = () => display(i-1);
      $("next").onclick = () => display(i+1);
    }
  };
  display(0);
  if (game) $("toBoard").onclick = () => shareImage();
  $("downloadPng").onclick = () => {
    const title = game ? `第${index}场战报` : "积分榜";
    const part = pages.length > 1 ? `-${page+1}` : "";
    const filename = `文明海斗-${title}-${time.replace(/\D/g, "")}${part}.png`;
    pages[page].toBlob(blob => download(blob,filename));
  };
  $("copyPng").onclick = async () => {
    const status = $("imageState");
    try {
      const png = new Promise(resolve => pages[page].toBlob(resolve));
      await navigator.clipboard.write([new ClipboardItem({"image/png": png})]);
      status.textContent = "图片已复制，可以直接粘贴到群聊。";
    } catch {
      status.textContent = "浏览器未允许复制，请点击「保存 PNG」后发送图片。";
    }
  };
}

$("backup").onclick = () => {
  openDialog("数据备份", `<div class="dialog-body">
    <div class="info">当前共 ${rows.length} 位选手，${games.length} 场对局。<br>
      ${canStore ? "数据自动保存在这台设备的当前浏览器中。" : "自动保存已暂停，请先导出备份。"}</div>
    <p class="help">更换浏览器、移动记分台文件或清理浏览器数据前，请导出备份。备份包含完整名单和赛果，导入后可接着记分。</p>
    <button id="exportData" class="primary">${icon("download")}导出 JSON 备份</button>
    <button id="importData">${icon("upload")}从备份恢复</button>
    <input type="file" accept="application/json,.json" id="backupFile" hidden>
    <div class="error" role="alert" id="backupError"></div></div>`);
  $("exportData").onclick = () => {
    download(new Blob([JSON.stringify(db, null, 2)], {type:"application/json"}),
      `文明海斗-${games.length}场-${now().replace(/\D/g, "")}.json`);
  };
  $("importData").onclick = () => $("backupFile").click();
  $("backupFile").onchange = async e => {
    const file = e.target.files[0];
    if (!file) return;
    const error = $("backupError");
    try {
      const parsed = JSON.parse(await file.text());
      const restored = Scoring.replay(parsed);
      if (!error.isConnected) return;
      const next = {
        players:parsed.players.map(({id,name,host}) => ({id,name:name.trim(),host})),
        matches:parsed.matches.map(({id,time,left,right,winner}) => ({id,time,left,right,winner}))
      };
      confirmChange("恢复备份？",
        `将用备份中的 ${restored.rows.length} 位选手、${restored.games.length} 场比赛替换当前的 ${rows.length} 位选手、${games.length} 场比赛。`,
        "确认恢复", () => {
          commit(next, true);
          startGame();
          setTab(false);
          notify("已恢复备份并重算积分");
        });
    } catch (err) {
      e.target.value = "";
      error.textContent = "无法恢复，原记录未改动。"+(err instanceof SyntaxError ? "请选择记分台导出的 JSON 文件。" : err.message);
    }
  };
};

$("rules").onclick = () => {
  openDialog("积分与排名规则", `<div class="dialog-body">
    <div class="info">2026 年 12 月 19 日至 2027 年 2 月 13 日<br>
    各赛制共用个人积分榜，起始积分 1000 分。</div>
    <div class="rule"><b>每场如何加减分</b>
    <p>按地图左右分队，取双方赛前个人积分的平均值。胜方每人加多少，败方每人就扣多少。提前灭国也按本队胜负结算。重开的原局无需录入。</p></div>
    <div class="rule"><b>单挑与团队赛</b>
    <p>1v1 每人限计一场，K 为 16。2v2 至 4v4 的 K 为 32。均分相同时，单挑每人加减 8 分，团队赛加减 16 分。</p></div>
    <div class="rule"><b>计算公式</b>
    <p>每人加减分 = K ÷ (1 + 10<sup>(胜队均分 − 负队均分) ÷ 200</sup>)。最终变化量四舍五入到小数点后一位，最少 0.1 分。</p></div>
    <div class="rule"><b>排名与奖金</b>
    <p>满 5 场按积分排名，同分先比团队赛胜场，再同分则平分相应名次奖金。前五名依次为 180、120、90、60、50 元。其余满 3 场选手各得 30 元。主办方正常计分，不参与排名。</p></div>
    <p class="help">比赛按北京时间结算，同一分钟按录入顺序计算。补录、修改或撤销后，所有后续对局的积分都会重算。</p>
  </div>`);
};

load();
startGame();
render();
setInterval(() => {
  if (!manualTime && document.activeElement !== $("time") && $("time").value !== now()) {
    $("time").value = now();
    renderEntry();
  }
}, 15000);
