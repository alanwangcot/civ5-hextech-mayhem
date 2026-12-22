"use strict";

const Scoring = (() => {
  const prizes = [180, 120, 90, 60, 50];
  const participation = 30;

  function checkTeams(left, right) {
    if (!Array.isArray(left) || !Array.isArray(right) || left.length !== right.length ||
        left.length < 1 || left.length > 4) {
      throw new Error("请为左右两队各选相同人数，每队 1 至 4 人。");
    }
  }

  function odds(leftScores, rightScores) {
    checkTeams(leftScores, rightScores);
    if (![...leftScores, ...rightScores].every(Number.isFinite)) {
      throw new Error("请填写每位玩家的积分。");
    }
    const mean = scores => scores.reduce((sum, score) => sum + score, 0) / scores.length;
    const leftAvg = mean(leftScores);
    const rightAvg = mean(rightScores);
    const leftP = 1 / (1 + 10 ** ((rightAvg - leftAvg) / 200));
    const k = leftScores.length === 1 ? 16 : 32;
    const gain = p => Math.max(1, Math.round(10 * k * p)) / 10;
    return { leftAvg, rightAvg, leftP, leftGain: gain(1 - leftP), rightGain: gain(leftP) };
  }

  function rankPlayers(rows) {
    const group = row => row.host ? 2 : row.played < 5 ? 1 : 0;
    rows.sort((a, b) => group(a) - group(b) || b.score - a.score || b.teamWins - a.teamWins);
    for (let start = 0; start < rows.length;) {
      const row = rows[start];
      if (group(row) !== 0) {
        if (!row.host && row.played >= 3) row.prize = participation;
        start++;
        continue;
      }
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

  function replay(db) {
    if (!Array.isArray(db?.players) || !Array.isArray(db.matches)) {
      throw new Error("缺少玩家名单或比赛记录。");
    }
    const players = new Map();
    const names = new Set();
    for (const player of db.players) {
      if (typeof player?.id !== "string" || !player.id.trim() || players.has(player.id) ||
          typeof player.host !== "boolean") {
        throw new Error("玩家记录格式有误或编号重复。");
      }
      const { id, host } = player;
      const name = typeof player.name === "string" ? player.name.trim() : "";
      if (!name || [...name].length > 24) throw new Error("昵称长度应为 1 至 24 个字符。");
      if (names.has(name.toLowerCase())) throw new Error(`昵称「${name}」已存在。`);
      names.add(name.toLowerCase());
      players.set(id, { id, name, host, score: 1000, wins: 0, losses: 0, played: 0,
        teamWins: 0, duels: 0, rank: null, prize: 0, lastDelta: 0 });
    }

    const matchIds = new Set();
    for (const match of db.matches) {
      if (typeof match?.id !== "string" || !match.id.trim() || matchIds.has(match.id)) {
        throw new Error("比赛编号缺失或重复。");
      }
      matchIds.add(match.id);
      const { time, winner } = match;
      const ms = Date.parse(time + ":00Z");
      if (typeof time !== "string" || !/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(time) ||
          !Number.isFinite(ms) || new Date(ms).toISOString().slice(0, 16) !== time) {
        throw new Error("请填写有效的比赛日期和时间。");
      }
      if (winner !== "left" && winner !== "right") throw new Error("请选择获胜队伍。");
    }

    const matches = [...db.matches].sort((a, b) => a.time.localeCompare(b.time));
    const games = matches.map(({ id, time, winner, left, right }) => {
      checkTeams(left, right);
      const ids = [...left, ...right];
      if (ids.some(pid => !players.has(pid))) throw new Error("请选择名单中的玩家。");
      if (new Set(ids).size !== ids.length) throw new Error("同一场比赛不能重复选择玩家。");
      const duel = left.length === 1;
      if (duel) {
        const used = ids.map(pid => players.get(pid)).find(row => row.duels);
        if (used) throw new Error(`「${used.name}」全赛季只能计入一场单挑。`);
      }
      const score = pid => players.get(pid).score;
      const { leftAvg, rightAvg, leftP, leftGain, rightGain } = odds(left.map(score), right.map(score));
      const points = winner === "left" ? leftGain : rightGain;

      function settle(team, won) {
        const delta = won ? points : -points;
        return team.map(pid => {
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

      return { id, time, winner, leftAvg, rightAvg, leftP, points,
        left: settle(left, winner === "left"), right: settle(right, winner === "right") };
    });
    const rows = [...players.values()];
    rankPlayers(rows);
    return { rows, games };
  }

  return { odds, replay };
})();

if (typeof module !== "undefined") module.exports = Scoring;
