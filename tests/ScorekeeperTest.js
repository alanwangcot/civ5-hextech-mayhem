"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const { odds, replay } = require("../tools/scorekeeper/scoring.js");

function roster(ids, host = "") {
  return [...ids].map(id => ({ id, name: id, host: id === host }));
}

function game(n, left, right, winner = "left") {
  return { id: String(n), time: `2026-12-21T20:${String(n).padStart(2, "0")}`,
    left: [...left], right: [...right], winner };
}

test("积分规则中的四种赛制和 3v3 爆冷示例", () => {
  const examples = [[1120, 3.2, 12.8], [1060, 10.7, 21.3], [1040, 12.4, 19.6], [1030, 13.3, 18.7]];
  examples.forEach((expected, i) => {
    const others = Array(i).fill(1000);
    const result = odds([1120, ...others], [1000, ...others]);
    assert.deepEqual([result.leftAvg, result.leftGain, result.rightGain], expected);
  });
  const { leftAvg, rightAvg, leftP, leftGain, rightGain } = odds([1150, 1050, 950], [1000, 950, 900]);
  assert.deepEqual([leftAvg, rightAvg, leftGain, rightGain], [1050, 950, 7.7, 24.3]);
  assert.equal((1 - leftP).toFixed(4), "0.2403");
  assert.equal(odds([1004.9, 1000, 1000], [1000, 1000, 1000]).leftGain, 15.8);
  assert.equal(odds([2000], [1000]).leftGain, 0.1);
});

test("补录和更正按时间重算，时间相同保持录入顺序，原记录与赛前快照不变", () => {
  const db = { players: roster("ABCD"), matches: [
    game(2, "AB", "CD", "right"), game(1, "AB", "CD"), { ...game(2, "AD", "BC"), id: "0" }
  ] };
  const saved = structuredClone(db);
  const { games, rows } = replay(db);
  assert.deepEqual(db, saved);
  assert.deepEqual(games.map(g => g.id), ["1", "2", "0"]);
  assert.deepEqual(games.map(g => g.points), [16, 18.9, 16]);
  assert.deepEqual(games[1].left[0], {
    id: "A", name: "A", host: false, before: 1016, delta: -18.9, after: 997.1
  });
  assert.equal(rows.reduce((sum, p) => sum + p.score * 10, 0), 40000);
  assert.deepEqual(rows.find(p => p.id === "A"), {
    id: "A", name: "A", host: false, score: 1013.1, wins: 2, losses: 1, played: 3,
    teamWins: 2, duels: 0, rank: null, prize: 30, lastDelta: 16
  });
  db.matches[1].winner = "right";
  assert.equal(replay(db).games[1].points, 13.1);
  assert.equal(games[1].points, 18.9);
});

test("每人限一场单挑，胜负双方都占用名额，单挑胜场不计团队胜场", () => {
  const players = roster("ABCD");
  const first = game(1, "A", "B");
  const { rows } = replay({ players, matches: [first] });
  assert.deepEqual(rows.map(p => [p.score, p.duels, p.teamWins, p.prize]),
    [[1008, 1, 0, 0], [1000, 0, 0, 0], [1000, 0, 0, 0], [992, 1, 0, 0]]);
  for (const id of ["A", "B"]) {
    assert.throws(() => replay({ players, matches: [game(2, "C", id), first] }), /单挑/);
  }
});

test("五场进入正式排名，同分比较团队胜场，主办方只计分", () => {
  const players = roster("ABCDEF", "E");
  const matches = [game(1, "A", "B", "right"), game(2, "C", "D"), game(3, "AC", "EF")];
  for (let n = 4; n <= 7; n++) matches.push(game(n, "AB", "EF"));
  const { rows } = replay({ players, matches });
  assert.equal(rows[0].score, rows[1].score);
  assert.deepEqual(rows.map(p => [p.id, p.played, p.rank, p.prize]), [
    ["A", 6, 1, 180], ["B", 5, 2, 120], ["F", 5, 3, 90],
    ["C", 2, null, 0], ["D", 1, null, 0], ["E", 5, null, 0]
  ]);
  assert.equal(rows[2].score, rows[5].score);
});

test("并列跨第五、第六名时各得 40 元", () => {
  const matches = [];
  for (let n = 1; n <= 5; n++) matches.push(game(n, "AB", "CD"));
  for (let n = 6; n <= 10; n++) matches.push(game(n, "CD", "EF"));
  const { rows } = replay({ players: roster("ABCDEF"), matches });
  assert.deepEqual(rows.map(p => p.rank), [1, 1, 3, 3, 5, 5]);
  assert.deepEqual(rows.map(p => p.prize), [150, 150, 75, 75, 40, 40]);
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
