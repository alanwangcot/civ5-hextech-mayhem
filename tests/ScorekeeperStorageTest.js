"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const { mkdtempSync, unlinkSync, rmdirSync } = require("node:fs");
const { tmpdir } = require("node:os");
const { join } = require("node:path");
const { DatabaseSync } = require("node:sqlite");
const { openStore } = require("../tools/scorekeeper/server.js");

function tournament() {
  const players = [..."甲乙丙丁戊"].map(id => ({id, name:id, host:id === "丙", removed:false}));
  const game = {time:"2026-12-28T10:00", left:["乙","甲"], right:["丁","丙"]};
  const matches = [{...game, id:"z", winner:"left"}, {...game, id:"a", winner:"right"}];
  return {players, matches, resets:[], revision:0};
}

test("重启保留同一分钟录入顺序、座次和零场选手，改判及撤销会更新数据库明细", t => {
  const dir = mkdtempSync(join(tmpdir(), "chm-score-"));
  const path = join(dir, "联赛.sqlite3");
  const data = tournament();
  const first = openStore(path);
  first.save(data);
  first.close();
  const next = openStore(path);
  const sql = new DatabaseSync(path, {readOnly:true});
  t.after(() => {
    sql.close();
    next.close();
    unlinkSync(path);
    rmdirSync(dir);
  });
  const db = next.read();
  assert.deepEqual(db, {...data, revision:1});
  const score = () => sql.prepare("SELECT score FROM players WHERE name='乙'").get().score;
  const changes = () => sql.prepare("SELECT delta FROM seats WHERE player_id='乙' ORDER BY match_id").all()
    .map(r => r.delta);
  assert.equal(score(), 998);
  assert.deepEqual(changes(), [-22,20]);
  db.matches[0].winner = "right";
  next.save(db);
  assert.deepEqual(changes(), [-18,-20]);
  assert.equal(score(), 962);
  const nextGame = {...db.matches[0], id:"b"};
  next.save({...next.read(), matches:[...db.matches,nextGame]});
  assert.deepEqual(changes(), [-18,-12,-20]);
  assert.equal(score(), 950);
  next.save({...next.read(), matches:[]});
  assert.deepEqual(changes(), []);
  assert.equal(score(), 1000);
  assert.equal(next.read().players.length, 5);
});

test("旧库升级后可删除和恢复选手，重启仍保留座次与积分明细", t => {
  const dir = mkdtempSync(join(tmpdir(), "chm-roster-"));
  const path = join(dir, "联赛.sqlite3");
  const legacy = new DatabaseSync(path);
  legacy.exec(`CREATE TABLE players (
    id TEXT PRIMARY KEY, seq INTEGER UNIQUE, name TEXT NOT NULL, host INTEGER NOT NULL,
    score REAL NOT NULL, played INTEGER NOT NULL, team_played INTEGER NOT NULL, rank INTEGER, prize REAL NOT NULL
  );
  INSERT INTO players VALUES ('甲', 0, '甲', 0, 1000, 0, 0, NULL, 0);`);
  legacy.close();
  let store = openStore(path);
  const sql = new DatabaseSync(path, {readOnly:true});
  t.after(() => {
    sql.close();
    store.close();
    unlinkSync(path);
    rmdirSync(dir);
  });
  assert.deepEqual(store.read().players, [{id:"甲", name:"甲", host:false, removed:false}]);
  const data = tournament();
  store.save(data);
  const seats = () => sql.prepare("SELECT * FROM seats ORDER BY match_id,side,seat").all();
  const before = seats();
  const changed = store.read();
  changed.players[0].removed = true;
  store.save(changed);
  store.close();
  store = openStore(path);
  assert.deepEqual(store.read(), {...changed, revision:2});
  assert.deepEqual(seats(), before);
  store.save({...data, revision:2});
  assert.deepEqual(store.read(), {...data, revision:3});
  assert.deepEqual(seats(), before);
});

test("数据库与 JSON 往返保留重置时间、同分钟顺序及比赛场次", t => {
  const dir = mkdtempSync(join(tmpdir(), "chm-reset-"));
  const path = join(dir, "联赛.sqlite3");
  let store = openStore(path);
  const data = tournament();
  data.resets = [1,2].map(after => ({playerId:"乙", time:data.matches[0].time, after}));
  store.save(data);
  store.close();
  store = openStore(path);
  const sql = new DatabaseSync(path, {readOnly:true});
  t.after(() => {
    sql.close();
    store.close();
    unlinkSync(path);
    rmdirSync(dir);
  });
  const backup = JSON.parse(JSON.stringify(store.read()));
  assert.deepEqual(backup, {...data, revision:1});
  store.save(backup);
  assert.equal(sql.prepare("SELECT before FROM seats WHERE match_id='a' AND player_id='乙'").get().before, 1000);
  const row = sql.prepare("SELECT score,played,team_played FROM players WHERE id='乙'").get();
  assert.deepEqual({...row}, {score:1000, played:2, team_played:2});
});

test("旧窗口和无效备份都不能覆盖已保存的比赛", t => {
  const store = openStore(":memory:");
  t.after(() => store.close());
  const data = tournament();
  store.save(data);
  const current = store.read();
  assert.throws(() => store.save({...data, matches:[]}), /其他窗口/);
  const bad = structuredClone(current);
  bad.matches[1].left[0] = "不存在";
  assert.throws(() => store.save(bad), /名单/);
  assert.deepEqual(store.read(), current);
});
