"use strict";
// UI phrases only. Game names come from Civ V's local language tables.
// English keys double as the English text. Numbered slots allow reordering.
const simplified = {
  "CHM Observer · Civilization V":"文明海斗观战面板 · 文明 5",
  "CHM Observer":"文明海斗观战面板", "Observer":"观战面板", "View":"视图",
  "Overview":"总览", "Empire":"文明详情", "Trends":"趋势",
  "Open log":"打开日志", "About the data and controls":"查看数据与操作说明",
  "Turn selection":"选择回合", "Game turn":"游戏回合", "Previous turn":"上一回合",
  "Next turn":"下一回合", "Follow the newest turn":"跟随最新回合", "Latest":"最新回合",
  "Data & controls":"数据与操作说明", "Close":"关闭", "View example match":"查看示例对局",
  "Return to local log":"返回本地日志", "CHM spectator log":"文明海斗观战日志",
  "Demo":"示例", "Snapshot":"快照", "Local log":"本地日志", "Watching":"实时跟踪",
  "Example match":"示例对局", "Watching file":"正在跟踪日志", "Uploaded log":"已导入日志",
  "Turn {0}":"第 {0} 回合", "Last completed turn":"最近结束的回合", "Opening state":"回合初始状态",
  "Civilization V":"文明 5", "Hextech Mayhem":"文明海斗",
  "World standings":"各文明排名", "Empire trends":"文明发展趋势",
  "{0} civilizations":"{0} 个文明", "{0} cities":"{0} 座城市", "{0} citizens":"{0} 人口",
  "Example match · Fictional data":"示例对局 · 模拟数据", "{0} snapshots":"{0} 个回合快照",
  "T{0} activity":"第 {0} 回合动态", "{0} incomplete rows skipped":"已跳过 {0} 行不完整记录",
  "Civilization":"文明", "Science":"科研", "Cities":"城市", "Treasury":"国库", "Faith":"信仰",
  "Military":"军力", "Damage":"伤害", "Great people":"伟人", "Sort by {0}":"按{0}排序",
  "Science per turn":"每回合科研", "Technologies":"已掌握科技", "Production per turn":"每回合产能",
  "Population":"人口", "Gold reserves":"金币储备", "Net gold per turn":"每回合金币净收入",
  "Gold spent":"金币支出", "Faith reserves":"信仰储备", "Faith per turn":"每回合信仰",
  "Army value":"军队总产能价值", "Military units":"军事单位", "Damage dealt":"造成伤害",
  "Damage received":"受到伤害", "Damage in production":"伤害折算产能",
  "Production destroyed":"歼敌产能", "Production lost":"战损产能", "Military share (%)":"军事产能占比（%）",
  "Great Person points per turn":"每回合伟人点数", "Ready":"已达门槛", "None":"无",
  "{0} turn":"{0} 回合", "{0} turns":"{0} 回合", "No research":"未选择科技", "Out":"已淘汰",
  "/t":"/回合", "pop.":"人口", "{0} units":"{0} 个单位", "HP":"生命值", "{0} kill":"歼敌 {0}",
  "{0} kills":"歼敌 {0}", "No forecast":"暂无预测", "Production period":"统计时段",
  "Turn":"本回合", "10 turns":"近 10 回合", "All":"全部", "Production split":"产能分配",
  "Other production":"其他产能", "Recent activity":"最近动态", "Filter activity":"筛选动态",
  "All activity":"全部动态", "Gold":"金币", "Combat":"战斗", "Land purchase":"购买地块",
  "Upgrade to {0}":"升级为{0}", "Payment":"付款", "Rush production":"加速生产",
  "Trade payment":"贸易付款", "Research agreement":"科研协议", "Deal fee":"交易费用",
  "City-state buyout":"收购城邦", "City-state gift":"赠送城邦金币", "City-state improvement":"为城邦改良地块",
  "Barbarian ransom":"向蛮族支付赎金", "Rush policy or research":"加速政策或科研",
  "Pantheon":"万神殿", "Great Prophet spawn":"大先知诞生", "Tile improvement":"改良地块",
  "Rush wonder":"加速建造奇观", "City-state levy":"征召城邦军队", "Patronage":"赞助伟人",
  "No matching activity in the recorded turns.":"已记录的回合中没有符合条件的动态。",
  "Destroyed {0}":"消灭{0}", "Hit {0}":"击中{0}", "Starving":"饥荒", "Paused":"暂停",
  "Stalled":"停止增长", "Capital":"首都", "{0} gross food per turn":"每回合食物总产出 {0}",
  "food":"食物", "Idle":"闲置", "production":"产能", "{0}t":"{0} 回合", "Avg.":"平均",
  "Researching":"正在研究", "No research selected":"尚未选择研究项目", "City":"城市", "Pop.":"人口",
  "Surplus":"盈余", "Growth":"人口增长", "In production":"正在生产", "ETA":"剩余时间",
  "Other":"其他", "Applied production":"实际投入产能", "Selected turn":"所选回合",
  "Last 10 turns":"最近 10 回合", "Recorded game":"全部已记录回合", "Warfare":"战况",
  "{0} HP dealt":"造成 {0} 点伤害", "HP received":"受到伤害", "Kills / lost":"歼敌 / 损失",
  "Damage equiv.":"伤害折算产能", "Destroyed":"歼敌产能", "Trade ratio":"产能交换比",
  "Opponent":"对手", "Dealt":"造成伤害", "Taken":"受到伤害", "Damage converted to production":"按损失的生命值折算产能",
  "Equiv.":"折算产能", "Lost":"战损产能", "No combat against major civilizations recorded.":"尚无与其他主要文明交战的记录。",
  "Combat history":"战斗记录", "Religion":"宗教", "faith":"信仰", "No founded religion":"尚未创立宗教",
  "{0} prophet generated":"已诞生 {0} 位大先知", "{0} prophets generated":"已诞生 {0} 位大先知",
  "Faith spent":"信仰支出", "{0} technologies owned":"已掌握 {0} 项科技", "GPP":"伟人点数",
  "No active specialist progress.":"暂无伟人点数积累记录。", "No combat units":"暂无作战单位",
  "Expand for health, melee, ranged strength and cost.":"展开查看每个单位的生命值、近战与远程战斗力及产能成本。",
  "Metric":"指标", "{0} over {1} turns":"{0}，共 {1} 回合", "Show all":"显示全部",
  "Move across the chart to compare turns. Select a civilization in the legend to toggle its line.":"在图表上移动鼠标可比较各回合的数据。点击图例中的文明可隐藏或显示对应曲线。",
  "{0} recorded turns.":"已记录 {0} 个回合。", "This preview uses fictional data.":"当前预览使用模拟数据。",
  "Waiting for the first local turn.":"正在等待本地首条回合记录。",
  "Waiting for the first complete CHMSpectator turn. The previous view is still displayed.":"正在等待首条完整的回合记录。当前仍显示之前的数据。",
  "No CHMSpectator turns found. Select a development game’s CHMSpectator.jsonl file.":"未找到回合记录。请选择开发版游戏生成的 CHMSpectator.jsonl 文件。",
  "Could not read that file. Choose a CHMSpectator log.":"无法读取文件。请选择 CHMSpectator 观战日志。",
  "Waiting for the next game. Showing the last recorded turn.":"正在等待下一局游戏。当前显示上局最后一个回合。",
  "Waiting for the first local CHMSpectator turn. Showing an example match.":"正在等待本地首条回合记录。当前显示示例对局。",
  "Waiting for the first local CHMSpectator turn. Showing the previous log.":"正在等待本地首条回合记录。当前显示上一次的日志。",
  "Log unavailable. Retrying automatically. Use Open log if the file moved.":"暂时无法读取日志，正在自动重试。如果文件已移动，请点击“打开日志”重新选择。"
};
const demoNames = {Nightjar:"夜鹰",Polaris:"北极星",Quetzal:"绿咬鹃",Inkstone:"砚台",
                   Meridian:"子午线",Sextant:"六分仪",Copperfin:"铜鳍",Highland:"高地"};
const languageKey = "chm.observer.language";
let language = "zh-CN";
try { if(localStorage.getItem(languageKey)==="en") language="en" } catch {}
function tr(key,...args){
  const format=language==="zh-CN" && Object.hasOwn(simplified,key)?simplified[key]:key;
  if(!args.length)return format;
  return format.replace(/\{(\d+)\}/g,(_,i)=>args[i]);
}
const damageUnit = () => language==="zh-CN" ? "点" : "HP";
const turnText = n => tr("Turn {0}",n);
const shortTurn = n => language==="zh-CN" ? "第"+n+"回合" : "T"+n;
// Retain the original strings so a language change never touches user data.
const labels = [...document.querySelectorAll("[data-i18n]")].map(el=>[el,el.textContent]);
const attributes = ["aria-label","title"].flatMap(key=>
  [...document.querySelectorAll("["+key+"]")].map(el=>[el,key,el.getAttribute(key)]));
function localizePage(){
  document.documentElement.lang=language;
  for(const [el,key] of labels) el.textContent=tr(key);
  for(const [el,attr,key] of attributes) el.setAttribute(attr,tr(key));
  for(const el of document.querySelectorAll(".guide")) el.hidden=el.lang!==language;
  const button=document.getElementById("language");
  button.lang=language==="en"?"zh-CN":"en";
  button.textContent=language==="en"?"简体中文":"English";
}
