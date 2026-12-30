"use strict";

const Scoring = (() => {
  const prizes = [180, 120, 90, 60, 50];
  const participation = 30;
  const requiredTeamGames = 5;
  // 本届比赛按北京时间切换，保留此前各场的真实结算。
  const floorFrom = "2026-12-27T11:29";
  const minimumScore = 950;

  function checkTeams(left, right) {
    if (!Array.isArray(left) || !Array.isArray(right) || left.length !== right.length ||
        left.length < 1 || left.length > 4) {
      throw new Error("请为左右两队各选相同人数，每队 1 至 4 人。");
    }
  }

  function odds(leftScores, rightScores, time = floorFrom) {
    checkTeams(leftScores, rightScores);
    if (![...leftScores, ...rightScores].every(Number.isFinite)) {
      throw new Error("请填写每位玩家的积分。");
    }
    const size = leftScores.length;
    const base = size === 1 ? 10 : 20;
    // 以十分之一分求和，先做差再除以人数，避免 0.05 分边界受浮点误差影响。
    const total = scores => scores.reduce((sum, score) => sum + Math.round(score * 10), 0);
    const leftTotal = total(leftScores);
    const rightTotal = total(rightScores);
    const leftAvg = leftTotal / (size * 10);
    const rightAvg = rightTotal / (size * 10);
    const leftP = 1 / (1 + 10 ** ((rightAvg - leftAvg) / 200)); // 仅用于展示参考胜率
    function changes(scores, opponentTotal, won) {
      return scores.map(score => {
        const gap = opponentTotal - Math.round(score * 10) * size;
        const adjustment = gap / (size * 20);
        const magnitude = base * 10 + (won ? adjustment : -adjustment);
        let points = Math.max(0, Math.round(magnitude));
        if (!won && time >= floorFrom) {
          points = Math.min(points, Math.max(0, Math.round((score - minimumScore) * 10)));
        }
        return (won || points === 0 ? points : -points) / 10;
      });
    }
    function outcome(leftWon) {
      return {left:changes(leftScores, rightTotal, leftWon), right:changes(rightScores, leftTotal, !leftWon)};
    }
    return {leftAvg, rightAvg, leftP, leftWin:outcome(true), rightWin:outcome(false)};
  }

  function rankPlayers(rows) {
    const group = row => row.host ? 2 : row.teamPlayed < requiredTeamGames ? 1 : 0;
    rows.sort((a, b) => group(a) - group(b) || b.score - a.score || b.teamWins - a.teamWins);
    for (let start = 0; start < rows.length && group(rows[start]) === 0;) {
      const row = rows[start];
      // 并列者平分占用名次的奖金，包括第五名之后的参与奖。
      let end = start;
      let total = 0;
      while (end < rows.length && group(rows[end]) === 0 &&
             rows[end].score === row.score && rows[end].teamWins === row.teamWins) {
        total += prizes[end] ?? participation;
        end++;
      }
      for (let i = start; i < end; i++) {
        rows[i].rank = start + 1;
        rows[i].prize = total / (end - start);
      }
      start = end;
    }
  }

  function validTime(time) {
    if (typeof time !== "string" || !/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(time)) return false;
    const ms = Date.parse(time + ":00Z");
    return Number.isFinite(ms) && new Date(ms).toISOString().slice(0, 16) === time;
  }

  function withoutMatch(db, id) {
    const index = db.matches.findIndex(m => m.id === id);
    if (index === -1) return db;
    const matches = db.matches.filter(m => m.id !== id);
    const resets = (db.resets ?? []).map(r => r.after > index ? {...r, after:r.after - 1} : r);
    return {...db, matches, resets};
  }

  function replay(db, cutoff) {
    if (!Array.isArray(db?.players) || !Array.isArray(db.matches)) {
      throw new Error("缺少玩家名单或比赛记录。");
    }
    const players = new Map();
    const names = new Set();
    for (const player of db.players) {
      if (typeof player?.id !== "string" || !player.id.trim() || players.has(player.id) ||
          typeof player.host !== "boolean" || (player.removed !== undefined && typeof player.removed !== "boolean")) {
        throw new Error("玩家记录格式有误或编号重复。");
      }
      const { id, host, removed = false } = player;
      const name = typeof player.name === "string" ? player.name.trim() : "";
      if (!name || [...name].length > 24) throw new Error("昵称长度应为 1 至 24 个字符。");
      if (names.has(name.toLowerCase())) throw new Error(`昵称「${name}」已存在。`);
      names.add(name.toLowerCase());
      players.set(id, { id, name, host, removed, score: 1000, wins: 0, losses: 0, played: 0,
        teamWins: 0, duels: 0, rank: null, prize: 0, lastDelta: 0 });
    }

    const matchIds = new Set();
    for (const match of db.matches) {
      if (typeof match?.id !== "string" || !match.id.trim() || matchIds.has(match.id)) {
        throw new Error("比赛编号缺失或重复。");
      }
      matchIds.add(match.id);
      const { time, winner } = match;
      if (!validTime(time)) throw new Error("请填写有效的比赛日期和时间。");
      if (winner !== "left" && winner !== "right") throw new Error("请选择获胜队伍。");
    }

    // after 是重置时已录入的比赛数，用来确定同一分钟内重置和对局的先后顺序。
    const events = db.matches.map((match, index) => ({time:match.time, order:index, match}));
    const resets = db.resets === undefined ? [] : db.resets;
    if (!Array.isArray(resets)) throw new Error("积分重置记录格式有误。");
    for (const r of resets) {
      if (!players.has(r?.playerId) || !validTime(r.time) || !Number.isInteger(r.after) ||
          r.after < 0 || r.after > db.matches.length) throw new Error("积分重置记录有误。");
      events.push({time:r.time, order:r.after - 0.5, playerId:r.playerId});
    }
    // 补录旧比赛时，先保留原始战报，再于新规生效时统一执行下限。
    events.push({time:floorFrom, order:-1, floor:true});
    events.sort((a, b) => a.time.localeCompare(b.time) || a.order - b.order);
    const games = [];
    for (const event of events) {
      const {time, order, match} = event;
      if (cutoff && (order === cutoff.index || time > cutoff.time ||
          (time === cutoff.time && order >= cutoff.index))) continue;
      if (event.floor) {
        for (const row of players.values()) row.score = Math.max(minimumScore, row.score);
        continue;
      }
      if (!match) {
        const row = players.get(event.playerId);
        row.score = 1000;
        row.lastReset = time;
        continue;
      }
      const {id, winner, left, right} = match;
      checkTeams(left, right);
      const ids = [...left, ...right];
      if (ids.some(pid => !players.has(pid))) throw new Error("请选择名单中的玩家。");
      if (new Set(ids).size !== ids.length) throw new Error("同一场比赛不能重复选择玩家。");
      const duel = left.length === 1;
      const score = pid => players.get(pid).score;
      const preview = odds(left.map(score), right.map(score), time);
      const result = preview[winner + "Win"];

      function settle(side) {
        const won = side === winner;
        return (side === "left" ? left : right).map((pid, i) => {
          const delta = result[side][i];
          const row = players.get(pid);
          const { id, name, host, score: before } = row;
          const after = Math.round((before + delta) * 10) / 10;
          row.score = after;
          row.lastDelta = delta;
          row.played++;
          if (won) row.wins++;
          else row.losses++;
          if (duel) row.duels++;
          else if (won) row.teamWins++;
          return { id, name, host, before, delta, after };
        });
      }

      const {leftAvg, rightAvg, leftP} = preview;
      games.push({ id, time, winner, leftAvg, rightAvg, leftP,
        left: settle("left"), right: settle("right") });
    }
    // 已删除的选手参与历史结算，退出当前排名和奖金分配。
    const rows = [], removed = [];
    for (const row of players.values()) {
      row.teamPlayed = row.played - row.duels;
      (row.removed ? removed : rows).push(row);
    }
    rankPlayers(rows);
    return { rows, removed, games, standings: rows.filter(row => row.played > 0) };
  }

  return { odds, replay, withoutMatch, requiredTeamGames, floorFrom, minimumScore };
})();

if (typeof module !== "undefined") module.exports = Scoring;
