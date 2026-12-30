"use strict";

const { DatabaseSync } = require("node:sqlite");
const { createServer } = require("node:http");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { execFile } = require("node:child_process");
const { replay } = require("./scoring.js");

function openStore(filename) {
  const sql = new DatabaseSync(filename);
  sql.exec(`
    PRAGMA busy_timeout = 3000;
    PRAGMA foreign_keys = ON;
    CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY, revision INTEGER NOT NULL);
    INSERT OR IGNORE INTO state VALUES (1, 0);
    CREATE TABLE IF NOT EXISTS players (
      id TEXT PRIMARY KEY, seq INTEGER UNIQUE, name TEXT NOT NULL, host INTEGER NOT NULL,
      score REAL NOT NULL, played INTEGER NOT NULL, team_played INTEGER NOT NULL, rank INTEGER, prize REAL NOT NULL,
      removed INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS score_resets (
      seq INTEGER PRIMARY KEY, player_id TEXT NOT NULL REFERENCES players(id),
      time TEXT NOT NULL, after_matches INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS matches (
      id TEXT PRIMARY KEY, seq INTEGER UNIQUE, time TEXT NOT NULL, winner TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS seats (
      match_id TEXT REFERENCES matches(id), side TEXT NOT NULL, seat INTEGER NOT NULL,
      player_id TEXT REFERENCES players(id), before REAL NOT NULL, delta REAL NOT NULL, after REAL NOT NULL,
      PRIMARY KEY (match_id, side, seat), UNIQUE (match_id, player_id)
    );
  `);
  if (!sql.prepare("PRAGMA table_info(players)").all().some(column => column.name === "removed")) {
    sql.exec("ALTER TABLE players ADD COLUMN removed INTEGER NOT NULL DEFAULT 0");
  }
  const revision = () => sql.prepare("SELECT revision FROM state WHERE id=1").get().revision;

  function read() {
    sql.exec("BEGIN");
    try {
      const players = sql.prepare("SELECT id,name,host,removed FROM players ORDER BY seq").all()
        .map(({id, name, host, removed}) => ({id, name, host: Boolean(host), removed: Boolean(removed)}));
      const matches = sql.prepare("SELECT id,time,winner FROM matches ORDER BY seq").all()
        .map(m => ({...m, left:[], right:[]}));
      const byId = new Map(matches.map(m => [m.id, m]));
      for (const row of sql.prepare("SELECT match_id,side,player_id FROM seats ORDER BY seat").all()) {
        byId.get(row.match_id)[row.side].push(row.player_id);
      }
      const resets = sql.prepare("SELECT player_id AS playerId, time, after_matches AS after FROM score_resets ORDER BY seq")
        .all().map(r => ({...r}));
      return {revision:revision(), players, matches, resets};
    } finally {
      sql.exec("COMMIT");
    }
  }

  function save(data) {
    const {rows, removed, games} = replay(data);
    const ratings = new Map([...rows, ...removed].map(p => [p.id, p]));
    const results = new Map(games.map(g => [g.id, g]));
    sql.exec("BEGIN IMMEDIATE");
    try {
      if (data.revision !== revision()) throw new Error("其他窗口已修改记录，请刷新页面后再操作。");
      // 补录或更正会改变后续所有积分。将整份赛事记录和结算明细一起提交。
      sql.exec("DELETE FROM score_resets; DELETE FROM seats; DELETE FROM matches; DELETE FROM players;");
      const player = sql.prepare("INSERT INTO players VALUES (?,?,?,?,?,?,?,?,?,?)");
      const match = sql.prepare("INSERT INTO matches VALUES (?,?,?,?)");
      const seat = sql.prepare("INSERT INTO seats VALUES (?,?,?,?,?,?,?)");
      data.players.forEach(({id}, i) => {
        const p = ratings.get(id);
        player.run(id, i, p.name, Number(p.host), p.score, p.played, p.teamPlayed, p.rank, p.prize, Number(p.removed));
      });
      const reset = sql.prepare("INSERT INTO score_resets VALUES (?,?,?,?)");
      (data.resets ?? []).forEach((r, i) => reset.run(i, r.playerId, r.time, r.after));
      data.matches.forEach(({id}, i) => {
        const g = results.get(id);
        match.run(id, i, g.time, g.winner);
        for (const side of ["left", "right"]) {
          g[side].forEach((p, j) => seat.run(id, side, j, p.id, p.before, p.delta, p.after));
        }
      });
      sql.exec("UPDATE state SET revision=revision+1 WHERE id=1; COMMIT");
      return {revision:data.revision + 1};
    } catch (err) {
      sql.exec("ROLLBACK");
      throw err;
    }
  }
  return {read, save, close: () => sql.close()};
}

function serve(store, html) {
  const server = createServer(async (req, res) => {
    const host = "127.0.0.1:" + server.address().port;
    res.setHeader("Cache-Control", "no-store");
    res.setHeader("X-Frame-Options", "DENY");
    if (req.headers.host !== host) return res.writeHead(403).end();
    if (req.url === "/" && req.method === "GET") {
      return res.writeHead(200, {"Content-Type":"text/html; charset=utf-8"}).end(html);
    }
    if (req.url !== "/data") return res.writeHead(404).end();
    res.setHeader("Content-Type", "application/json; charset=utf-8");
    try {
      if (req.method === "GET") return res.end(JSON.stringify(store.read()));
      if (req.method !== "PUT" || req.headers.origin !== "http://" + host ||
          req.headers["content-type"] !== "application/json") return res.writeHead(403).end();
      let raw = "";
      req.setEncoding("utf8");
      for await (const chunk of req) raw += chunk;
      res.end(JSON.stringify(store.save(JSON.parse(raw))));
    } catch (err) {
      res.writeHead(400).end(JSON.stringify({error: err.message}));
    }
  });
  return server;
}

if (require.main === module) {
  const html = readFileSync(join(__dirname, "index.html"));
  const file = join(__dirname, "..", "比赛记录.sqlite3");
  const store = openStore(file);
  const server = serve(store, html);
  server.listen(0, "127.0.0.1", () => {
    const url = "http://127.0.0.1:" + server.address().port + "/";
    console.log("文明海斗记分台  " + url + "\n数据库  " + file + "\n使用期间请保留此窗口，结束后关闭窗口即可。");
    execFile("rundll32.exe", ["url.dll,FileProtocolHandler", url], err => {
      if (err) console.log("请在浏览器中打开上方地址。");
    });
  });
}

module.exports = {openStore, serve};
