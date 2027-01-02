// Copyright (c) 2027 Alan Wang
// An administrator and a participant see the same choices. The server checks every download.
"use strict";
function matchExports(match) {
  if (!/^m\d+$/.test(match.id) || !me || !match.sides.flat().some(p => p.id === "u" + me.id)) return null;
  const card = document.createElement("section");
  card.className = "card stack match-exports";
  window.adminExports(card, match.id.slice(1), lang === "en");
  return card;
}

window.adminExports = async function(root, number, en) {
  const id = "m" + number;
  const tr = (zh, english) => en ? english : zh;
  function node(tag, text, cls) {
    const item = document.createElement(tag);
    if (text) item.textContent = text;
    if (cls) item.className = cls;
    return item;
  }
  async function send(options) {
    const res = await fetch("/api/save", {method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({id,...options})});
    const data = await res.json();
    if (!res.ok) throw new Error(data.error);
    return data;
  }
  const title = node("h2", tr("下载多人存档", "Multiplayer save"));
  const status = node("p", tr("正在读取存档…", "Checking saved turns…"), "muted");
  status.setAttribute("role", "status");
  root.replaceChildren(title, status);
  let info;
  try { info = await send({}); }
  catch {
    status.textContent = tr("这场对局没有可用的多人存档。", "No multiplayer save is available for this match.");
    return;
  }
  const turnName = n => tr("第 " + n + " 回合", "Turn " + n);
  const choices = node("select");
  choices.setAttribute("aria-label", tr("存档回合", "Saved turn"));
  choices.add(new Option(tr("开局", "Opening") + " · " + turnName(info.first), info.first));
  if (info.checkpoint != null && info.checkpoint !== info.first)
    choices.add(new Option(tr("检查点", "Checkpoint") + " · " + turnName(info.checkpoint), info.checkpoint));
  if (info.replay) {
    choices.add(new Option(tr("指定回合开始时", "Start of a specific turn"), "select"));
    choices.add(new Option(tr("结束前最后的局面", "Last playable position") + " · " + turnName(info.last), "final"));
  }
  const turn = node("input");
  turn.type = "number"; turn.min = info.first; turn.max = info.last; turn.value = info.last;
  turn.setAttribute("aria-label", tr("回合数", "Turn number"));
  const prepare = node("button", tr("生成存档", "Prepare save"));
  prepare.type = "button";
  const download = node("a", tr("下载 .Civ5Save", "Download .Civ5Save"), "button");
  download.download = "";
  const controls = node("div", "", "row");
  controls.append(choices, turn, prepare, download);
  const mod = node("a", tr("用启动器下载配套版本", "Get matching build in launcher"));
  mod.href = "chm://package/" + info.build;
  const beta = /^([1-9]\d*\.\d+\.\d+)-[0-9a-f]{12}-mp-probe$/.exec(info.build);
  const details = node("p", tr("需要相同版本 ", "Required build ") + (beta ? "Beta " + beta[1] : info.build), "muted");
  details.title = info.build;
  if (info.replay) details.append(" · ", mod);
  const help = node("p", tr("将文件放入文明 5 用户目录的 Saves\\multi。所有人使用相同版本，在多人游戏中载入。导出的对局不会影响积分。",
    "Place the file in Saves\\multi in your Civ V profile. Use Multiplayer to load it with the same build on every PC. Local results do not change the standings."), "muted");
  root.replaceChildren(title, controls, status, details, help);
  let revision = 0;
  const selected = () => choices.value === "final" ? -1 : Number(choices.value === "select" ? turn.value : choices.value);
  function ready(value) {
    download.href = "/api/save?id=" + id + "&turn=" + (value === -1 ? "final" : value);
    download.hidden = false; prepare.hidden = true;
  }
  function change() {
    ++revision;
    const n = selected();
    turn.hidden = choices.value !== "select";
    download.hidden = true; prepare.hidden = false;
    prepare.disabled = !turn.hidden && (!turn.value || !turn.checkValidity());
    if (n === info.first || n === info.checkpoint) ready(n);
    status.textContent = info.replay ? "" : tr("原始版本已不在服务器上。可以下载保留的存档，载入需要自备相同版本。", "This build is no longer on the server. You can download stored saves and load them if you kept the matching version.");
  }
  choices.onchange = turn.oninput = change;
  async function prepareSave(check) {
    const version = ++revision, n = selected();
    prepare.disabled = true;
    status.textContent = tr("等待服务器空闲后重建存档…", "Waiting for the server to be idle to recreate this save…");
    try {
      while (root.isConnected && version === revision) {
        const result = await send({turn:n, check});
        if (version !== revision) return;
        if (result.state === "ready") {
          ready(n);
          status.textContent = tr("存档已生成，可在生成后一小时内下载。", "Save ready. Available for one hour after preparation.");
          return;
        }
        if (result.state !== "queued") throw new Error(result.state);
        check = true;
        await new Promise(resolve => setTimeout(resolve, 3000));
      }
    } catch (error) {
      if (version === revision) {
        prepare.disabled = false;
        status.textContent = error.message === "save_busy"
          ? tr("前一个存档仍在处理中，请稍后重试。", "Your earlier save is still being prepared. Try again shortly.")
          : tr("无法重建这一回合，请选择其他回合或下载检查点。", "This turn could not be recreated. Try another turn or the checkpoint.");
      }
    }
  }
  prepare.onclick = () => prepareSave(false);
  // A live match can keep a request queued long after its owner leaves this page.
  const job = info.replay && info.export;
  if (job) {
    choices.value = job.turn === -1 ? "final" : "select";
    if (job.turn !== -1) turn.value = job.turn;
  }
  change();
  if (job) prepareSave(true);
};
