"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const { odds, replay, withoutMatch } = require("../tools/scorekeeper/scoring.js");

function roster(ids, host = "") {
  return [...ids].map(id => ({ id, name: id, host: id === host }));
}

function game(n, left, right, winner = "left") {
  return { id: String(n), time: `2026-12-28T20:${String(n).padStart(2, "0")}`,
    left: [...left], right: [...right], winner };
}

test("个人分对比对方赛前均分，同队可有不同变化，两队加扣总额可不同", () => {
  const example = odds([1300, 1100], [1200, 1200]);
  assert.deepEqual(example.leftWin, {left: [15, 25], right: [-20, -20]});
  assert.deepEqual(example.rightWin, {left: [-25, -15], right: [20, 20]});
  const {leftAvg, rightAvg, leftP, rightWin} = odds([1350, 1250, 1150], [1200, 1150, 1100]);
  assert.deepEqual([leftAvg, rightAvg], [1250, 1150]);
  assert.equal((1 - leftP).toFixed(4), "0.2403");
  assert.deepEqual(rightWin, {left: [-30, -25, -20], right: [22.5, 25, 27.5]});
  assert.deepEqual(odds([1220, 1100, 1100, 1100], Array(4).fill(1100)).leftWin,
    {left: [14, 20, 20, 20], right: [-18.5, -18.5, -18.5, -18.5]});
});

test("按分差比例调整，最终加扣分的绝对值四舍五入到一位，极端分差不反向计分", () => {
  const team = odds([1065, 1135], [1100, 1100]);
  assert.deepEqual(team.leftWin.left, [21.8, 18.3]);
  assert.deepEqual(team.rightWin.left, [-18.3, -21.8]);
  for (const [gap, win, loss] of [[0,10,10], [1,10.1,10], [19,11,9.1], [20,11,9], [35,11.8,8.3],
      [100,15,5], [200,20,0], [220,21,0]]) {
    const {leftWin, rightWin} = odds([1300 - gap], [1300]);
    assert.deepEqual(leftWin, {left:[win], right:[-win]});
    assert.deepEqual(rightWin, {left:[loss ? -loss : 0], right:[loss]});
  }
  const trio = odds([1000, 1010.2, 1004], [1011.1, 1011.2, 1011.3]);
  assert.deepEqual(trio.leftWin.left, [20.6, 20.1, 20.4]);
  assert.deepEqual(odds([1401, 1401], [1000, 1000]).leftWin, {left:[0, 0], right:[0, 0]});
});

test("单挑和团队赛按个人余额限制实际扣分，胜方正常加分", () => {
  assert.deepEqual(odds([1000], [1000]).leftWin, {left:[10], right:[-10]});
  assert.deepEqual(odds([1134.6], [1000]).leftWin, {left:[3.3], right:[-3.3]});
  assert.deepEqual(odds([955.3], [950]).rightWin, {left:[-5.3], right:[10.3]});
  assert.deepEqual(odds([955, 950], [955, 955]).rightWin,
    {left:[-5, 0], right:[19.9, 19.9]});
  assert.deepEqual(odds([990, 950], [950, 950]).rightWin,
    {left:[-22, 0], right:[21, 21]});
});

test("按北京时间切换到 950 分下限，保留旧战报和手动重置", () => {
  const previous = "2026-12-27T11:28", current = "2026-12-27T11:29";
  const matches = Array.from({length:3}, (_,i) => ({...game(i+1,"AB","CD"), time:previous}));
  matches.push({...game(4,"AB","CD"), time:current});
  const db = {players:roster("ABCD"), matches, resets:[{playerId:"D",time:previous,after:3}]};
  const {games, rows} = replay(db);
  assert.deepEqual(games.map(g => g.right[0].after), [980,962,945.8,950]);
  assert.deepEqual(games[3].right.map(p => [p.before,p.delta,p.after]), [[950,0,950],[1000,-17.3,982.7]]);
  assert.equal(rows.find(p => p.id === "C").losses, 4);
  const preview = time => replay(db, {time,index:3}).rows.find(p => p.id === "C").score;
  assert.equal(preview(previous), 945.8);
  assert.equal(preview(current), 950);
  assert.equal(replay(withoutMatch(db, "4")).rows.find(p => p.id === "C").score, 950);
});

test("多次单挑后的个人积分带入团队赛，双方都按开赛前的分数结算", () => {
  const matches = [game(1, "A", "B"), game(2, "A", "B"), game(3, "AB", "CD")];
  const {games} = replay({players: roster("ABCD"), matches});
  const last = games[2];
  assert.deepEqual(last.left.map(p => p.before), [1019, 981]);
  assert.deepEqual([last.leftAvg, last.rightAvg], [1000, 1000]);
  assert.deepEqual([...last.left, ...last.right].map(p => p.delta), [19.1, 21, -20, -20]);
});

test("补录和更正按时间重算，时间相同保持录入顺序，原记录与赛前快照不变", () => {
  const db = { players: roster("ABCD"), matches: [
    game(2, "AB", "CD", "right"), game(1, "AB", "CD"), { ...game(2, "AD", "BC"), id: "0" }
  ] };
  const saved = structuredClone(db);
  const { games, rows } = replay(db);
  assert.deepEqual(db, saved);
  assert.deepEqual(games.map(g => g.id), ["1", "2", "0"]);
  assert.deepEqual(games.map(g => g.left[0].delta), [20, -22, 20.1]);
  assert.deepEqual(games[1].left[0], {
    id: "A", name: "A", host: false, before: 1020, delta: -22, after: 998
  });
  assert.ok(rows.every(p => p.score >= 950));
  assert.deepEqual(rows.find(p => p.id === "A"), {
    id: "A", name: "A", host: false, removed: false, score: 1018.1, wins: 2, losses: 1, played: 3,
    teamPlayed: 3, teamWins: 2, duels: 0, rank: null, prize: 0, lastDelta: 20.1
  });
  db.matches[1].winner = "right";
  assert.equal(replay(db).games[1].right[0].delta, 18);
  assert.equal(games[1].right[0].delta, 22);
});

test("重置只改变所选玩家的当前分数和派生排名，老备份和比赛明细不变", () => {
  const matches = Array.from({length:5}, (_,i) => game(i+1, "AB", "CD"));
  matches.push(game(6, "A", "B"));
  const db = {players:roster("ABCD"), matches};
  const before = replay(db);
  const a = result => result.rows.find(p => p.id === "A");
  const time = matches.at(-1).time;
  const reset = {time, after:6, playerId:"A"};
  const result = replay({...db, resets:[reset]});
  assert.deepEqual(result.games, before.games);
  assert.deepEqual(a(result), {...a(before), score:1000, rank:2, prize:120, lastReset:time});
  for (const p of result.rows.filter(p => p.id !== "A")) {
    assert.equal(p.score, before.rows.find(r => r.id === p.id).score);
  }
  for (const invalid of [{playerId:"?"}, {time:"x"}, {after:7}, {after:-1}]) {
    assert.throws(() => replay({...db, resets:[{...reset, ...invalid}]}), /重置/);
  }
});

test("同分钟重置、再次重置、赛前预览、补录和撤销按实际时间和录入顺序结算", () => {
  const time = game(2, "A", "B").time;
  const db = {players:roster("AB"), matches:[game(1, "A", "B"), game(2, "A", "B"),
    {...game(3, "A", "B"), time}, game(4, "A", "B")],
    resets:[{playerId:"A", time, after:2}, {playerId:"A", time, after:3}]};
  const first = result => result.rows.find(p => p.id === "A").score;
  const {games} = replay(db);
  assert.equal(games[1].left[0].before, games[0].left[0].after);
  for (const i of [2,3]) assert.equal(games[i].left[0].before, 1000);
  db.matches.forEach((m,index) => {
    const preview = replay(db, {time:m.time, index});
    assert.equal(first(preview), games[index].left[0].before);
  });
  assert.equal(first(replay(db, {time:game(1, "A", "B").time, index:4})), games[0].left[0].after);
  const fewer = withoutMatch(db, "2");
  assert.deepEqual(fewer.resets.map(r => r.after), [1,2]);
  assert.equal(replay(fewer).games[1].left[0].before, 1000);
  const backfill = {...db, matches:[...db.matches, game(0, "A", "B", "right")]};
  assert.equal(replay(backfill).games[3].left[0].before, 1000);
});

test("报名名单保留零场选手，积分榜只显示有对局的选手和主办方", () => {
  const players = roster("ABCD", "D");
  const empty = replay({players, matches: []});
  assert.equal(empty.rows.length, 4);
  assert.deepEqual(empty.standings, []);
  const {rows, standings} = replay({players, matches: [game(1, "A", "B")]});
  assert.equal(rows.length, 4);
  assert.deepEqual(standings.map(p => p.id), ["A", "B"]);
  const edited = replay({players, matches: [game(1, "D", "B")]});
  assert.deepEqual(edited.standings.map(p => p.id), ["B", "D"]);
});

test("删除选手只退出排名和奖金分配，恢复后保留全部战绩", () => {
  const players = roster("ABCDE");
  const matches = Array.from({length:5}, (_, i) => game(i + 1, "AB", "CD"));
  matches.push(game(6, "A", "B"));
  const before = replay({players, matches});
  players[0].removed = players[4].removed = true;
  const result = replay({players, matches});
  assert.deepEqual(result.games, before.games);
  assert.deepEqual(result.removed.map(p => [p.id, p.played, p.rank, p.prize]),
    [["A", 6, null, 0], ["E", 0, null, 0]]);
  assert.deepEqual(result.standings.map(p => [p.id, p.rank, p.prize]),
    [["B", 1, 180], ["C", 2, 105], ["D", 2, 105]]);
  for (const p of [...result.rows, ...result.removed]) {
    assert.equal(p.score, before.rows.find(old => old.id === p.id).score);
  }
  players[0].removed = players[4].removed = false;
  assert.deepEqual(replay({players, matches}), before);
});

test("同一对选手可反复单挑，每场计分，单挑不计入排名和领奖所需场次", () => {
  const matches = Array.from({length: 10}, (_, i) => game(i + 1, "A", "B"));
  const { rows, games } = replay({ players: roster("AB"), matches });
  assert.deepEqual(games.slice(0, 2).map(g => g.left[0].delta), [10, 9]);
  assert.deepEqual(games.at(-1).right.map(p => [p.delta, p.after]), [[0, 950]]);
  assert.ok(games.at(-1).left[0].delta > 0);
  assert.deepEqual(rows.map(p => [p.wins, p.losses]), [[10, 0], [0, 10]]);
  for (const p of rows) {
    assert.deepEqual([p.played, p.duels, p.teamPlayed, p.teamWins, p.rank, p.prize],
      [10, 10, 0, 0, null, 0]);
  }
});

test("四场团队赛加单挑仍无奖金，各赛制累计五场团队赛后胜负双方都入榜", () => {
  const players = roster("ABCDEFGH");
  const matches = [game(1, "A", "B"), game(2, "AC", "BD"), game(3, "ACE", "BDF"),
    game(4, "ACEG", "BDFH"), game(5, "AC", "BD")];
  const standings = () => replay({players, matches}).rows.filter(p => p.id === "A" || p.id === "B")
    .map(p => [p.id, p.teamPlayed, p.rank, p.prize]);
  assert.deepEqual(standings(), [["A", 4, null, 0], ["B", 4, null, 0]]);
  matches.push(game(6, "AEG", "BFH"));
  assert.deepEqual(standings(), [["A", 5, 1, 180], ["B", 5, 2, 120]]);
  matches[5] = game(6, "A", "B");
  assert.deepEqual(standings(), [["A", 4, null, 0], ["B", 4, null, 0]]);
});

test("五场团队赛进入正式排名，同分比较团队胜场，主办方只计分", () => {
  const players = roster("ABCDEFGHIJ", "E");
  const matches = [game(1, "AG", "CD"), game(2, "B", "H"), game(3, "I", "J"), game(4, "B", "I")];
  for (let n = 5; n <= 9; n++) matches.push(game(n, "AB", "EF"));
  const { rows } = replay({ players, matches });
  assert.equal(rows[0].score, rows[1].score);
  assert.deepEqual(rows.filter(p => p.rank || p.host).map(p => [p.id, p.played, p.rank, p.prize]), [
    ["A", 6, 1, 180], ["B", 7, 2, 120], ["F", 5, 3, 90], ["E", 5, null, 0]
  ]);
  assert.equal(rows[2].score, rows.at(-1).score);
});

test("并列跨第五、第六名时各得 40 元", () => {
  const matches = [];
  for (let n = 1; n <= 5; n++) matches.push(game(n, "AB", "CD"));
  for (let n = 6; n <= 10; n++) matches.push(game(n, "CD", "EF"));
  matches.push(game(11, "AB", "CD"));
  const { rows } = replay({ players: roster("ABCDEF"), matches });
  assert.deepEqual(rows.map(p => p.rank), [1, 1, 3, 3, 5, 5]);
  assert.deepEqual(rows.map(p => p.prize), [150, 150, 75, 75, 40, 40]);
  matches.push(game(12, "E", "F"));
  assert.deepEqual(replay({players: roster("ABCDEF"), matches}).rows.slice(-2)
    .map(p => [p.id, p.rank, p.prize]), [["E", 5, 50], ["F", 6, 30]]);
});

test("昵称去空格、不区分大小写，校验玩家、比赛时间、赛制与胜方", () => {
  const players = roster("ABCDEF");
  players[0].name = "  玩家甲  ";
  assert.equal(replay({ players, matches: [] }).rows[0].name, "玩家甲");
  for (const name of [" ", " b ", "甲".repeat(25)]) {
    assert.throws(() => replay({ players: [...players, { id: "G", name, host: false }], matches: [] }), /昵称/);
  }
  const valid = game(1, "AB", "CD");
  for (const invalid of [game(1, "AA", "BC"), game(1, "AB", "AC"), game(1, "AB", "C"),
    game(1, "A", "Z"), game(1, "", ""), game(1, "AB", "CD", "draw"),
    { ...valid, time: "2026-02-29T02:00" }]) {
    assert.throws(() => replay({ players, matches: [invalid] }));
  }
  assert.throws(() => replay({ players, matches: [valid, valid] }), /编号/);
  assert.throws(() => odds([1000], [NaN]), /积分/);
  assert.throws(() => odds(Array(5).fill(1000), Array(5).fill(1000)), /人数/);
});
