"use strict";

const Poster = (() => {
  const width = 1080, margin = 52, right = width - margin, header = 194;
  const navy = "#102A39", ink = "#143344", muted = "#536B75", line = "#DBE5E5";
  const green = "#00766F", red = "#B34335", gold = "#FFD386", paper = "#FFFDF8";
  const signed = n => n === 0 ? "0.0" : (n > 0 ? "+" : "−") + Math.abs(n).toFixed(1);

  function hexagon(ctx, x, y, radius, color) {
    ctx.beginPath();
    for (let i = 0; i < 6; i++) {
      const a = i * Math.PI / 3;
      ctx.lineTo(x + radius * Math.sin(a), y - radius * Math.cos(a));
    }
    ctx.closePath();
    ctx.fillStyle = color;
    ctx.fill();
  }

  function emblem(ctx) {
    ctx.save();
    ctx.translate(110, 95);
    hexagon(ctx, 0, 0, 64, gold);
    hexagon(ctx, 0, 0, 59, navy);
    hexagon(ctx, 0, 0, 46, "#80E9D4");
    const facets = ["#56CBBD", "#0D978F", "#005B65", "#14777F", "#2BB6AF", "#B8F6DC"];
    for (const color of facets) {
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.lineTo(0, -46);
      ctx.lineTo(40, -23);
      ctx.fillStyle = color;
      ctx.fill();
      ctx.rotate(Math.PI / 3);
    }
    hexagon(ctx, 0, 0, 23, navy);
    hexagon(ctx, 0, 0, 16, gold);
    ctx.restore();
  }

  function sheet(height, title, detail, stamp) {
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    ctx.textBaseline = "middle";
    function rect(x, y, w, h, color) {
      ctx.fillStyle = color;
      ctx.fillRect(x, y, w, h);
    }
    function text(value, x, y, size, color = ink, weight = 400, align = "left", limit = width) {
      ctx.font = weight + ' ' + size + 'px "Segoe UI", "Microsoft YaHei", "PingFang SC", sans-serif';
      ctx.fillStyle = color;
      ctx.textAlign = align;
      ctx.fillText(value, x, y, limit);
    }
    function player(name, x, y, space) {
      // Keep long nicknames distinguishable even when they only differ in the last character.
      ctx.font = '600 36px "Segoe UI", "Microsoft YaHei", "PingFang SC", sans-serif';
      if (ctx.measureText(name).width <= space * 1.25) {
        text(name, x, y, 36, ink, 600, "left", space);
      } else {
        const letters = Array.from(name);
        const split = Math.ceil(letters.length / 2);
        text(letters.slice(0, split).join(""), x, y - 17, 29, ink, 600, "left", space);
        text(letters.slice(split).join(""), x, y + 17, 29, ink, 600, "left", space);
      }
    }
    function change(delta, x, y) {
      text(signed(delta), x, y, 36, delta > 0 ? green : delta < 0 ? red : muted, 700, "right");
    }
    rect(0, 0, width, height, paper);
    const gradient = ctx.createLinearGradient(0, 0, width, 0);
    gradient.addColorStop(0, navy);
    gradient.addColorStop(1, "#134453");
    rect(0, 0, width, header - 5, gradient);
    rect(0, header - 5, width, 5, gold);
    emblem(ctx);
    text("文明海斗 · 首届海克斯团队积分赏金赛", 202, 57, 30, gold, 600);
    text(title, 200, 128, 59, paper, 700, "left", 530);
    text(stamp, right, 57, 29, "#D4E9EA", 400, "right");
    text(detail, right, 128, 35, paper, 600, "right");
    return {canvas, ctx, rect, text, player, change};
  }

  function board(rows, games, stamp) {
    // Balance page lengths so the last poster never holds just one leftover player.
    const pages = Math.max(1, Math.ceil(rows.length / 32));
    const perPage = Math.ceil(rows.length / pages);
    return Array.from({length: pages}, (_, page) => {
      const slice = rows.slice(page * perPage, (page + 1) * perPage);
      const groups = [
        ["正式排名", "#DFF2EE", green, slice.filter(r => r.rank !== null)],
        [`待定 · 团队赛未满 ${Scoring.requiredTeamGames} 场`, "#E8EFF2", muted, slice.filter(r => !r.host && r.rank === null)],
        ["主办方 · 不参与排名", "#FAEED7", "#84560E", slice.filter(r => r.host)]
      ].filter(group => group[3].length);
      const height = header + groups.length * 72 + Math.max(1, slice.length) * 84 + 88;
      const detail = rows.length + " 人  ·  " + games.length + " 场";
      const {canvas, ctx, rect, text, player, change} = sheet(height, "个人积分榜", detail, stamp);
      let y = header;
      for (const [title, bg, accent, members] of groups) {
        rect(0, y, width, 72, bg);
        rect(margin, y + 21, 7, 30, accent);
        text(title, margin + 24, y + 36, 31, accent, 700);
        text("胜 / 负", 546, y + 36, 29, ink, 600, "center");
        text("团队胜", 691, y + 36, 29, ink, 600, "center");
        text("上局", 863, y + 36, 29, ink, 600, "right");
        text("积分", right, y + 36, 29, ink, 600, "right");
        y += 72;
        for (const r of members) {
          const mid = y + 42;
          const medal = [null, gold, "#D4E2E9", "#ECC19A"][r.rank];
          if (medal) hexagon(ctx, 84, mid, 33, medal);
          const place = r.host ? "—" : r.rank ?? `${r.teamPlayed}/${Scoring.requiredTeamGames}`;
          text(place, 84, mid, r.rank ? 35 : 29, medal ? navy : muted, 700, "center");
          player(r.name, 146, mid, 319);
          text(r.wins + " / " + r.losses, 546, mid, 34, ink, 500, "center", 134);
          text(r.teamWins, 691, mid, 35, muted, 500, "center");
          change(r.lastDelta, 863, mid);
          text(r.score.toFixed(1), right, mid, 41, ink, 700, "right");
          y += 84;
          rect(margin, y - 2, right - margin, 2, line);
        }
      }
      if (!slice.length) text("暂无参赛记录", margin, y + 42, 33, muted);
      text(`1v1 不限场次，每场计分。团队赛满 ${Scoring.requiredTeamGames} 场才参与排名和领奖。`, margin, height - 44, 28, muted);
      if (pages > 1) text((page + 1) + " / " + pages, right, height - 44, 30, green, 700, "right");
      return canvas;
    });
  }

  function match(game, index) {
    const n = game.left.length;
    const title = "第 " + index + " 局 · " + (game.winner === "left" ? "左队胜" : "右队胜");
    const detail = n + "v" + n + "  ·  " + (n < 3 ? "高地" : "盘古大陆");
    const stamp = game.time.replaceAll("-", ".").replace("T", "  ");
    const height = header + 2 * (98 + 56 + 88 * n) + 32;
    const {canvas, rect, text, player, change} = sheet(height, title, detail, stamp);
    let y = header;
    for (const side of ["left", "right"]) {
      const left = side === "left";
      const accent = left ? "#007D76" : "#995B00";
      const average = left ? game.leftAvg : game.rightAvg;
      const chance = left ? game.leftP : 1 - game.leftP;
      rect(0, y, width, 98, left ? "#DFF2EE" : "#FAEED7");
      rect(0, y, 12, 98, left ? accent : "#E6A039");
      text(left ? "左队" : "右队", margin, y + 49, 46, accent, 700);
      text(game.winner === side ? "胜" : "负", 191, y + 49, 39, accent, 700);
      text("赛前均分  " + average.toFixed(1), 635, y + 49, 33, ink, 600, "right");
      text("参考胜率  " + (chance * 100).toFixed(1) + "%", right, y + 49, 33, ink, 600, "right");
      y += 98;
      text("玩家", margin, y + 32, 29, muted);
      text("赛前", 633, y + 32, 29, muted, 400, "right");
      text("加减分", 820, y + 32, 29, muted, 400, "right");
      text("赛后", right, y + 32, 29, muted, 400, "right");
      y += 56;
      for (const r of game[side]) {
        const mid = y + 44;
        player(r.name + (r.host ? "（主办方）" : ""), margin, mid, 428);
        text(r.before.toFixed(1), 633, mid, 37, muted, 500, "right");
        change(r.delta, 820, mid);
        text(r.after.toFixed(1), right, mid, 42, ink, 700, "right");
        y += 88;
        rect(margin, y - 2, right - margin, 2, line);
      }
    }
    return canvas;
  }

  return {board, match};
})();
