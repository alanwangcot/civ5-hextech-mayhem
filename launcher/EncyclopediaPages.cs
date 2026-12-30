using System;
using System.Collections.Generic;
using System.Linq;

namespace ChmLauncher
{
    // What the encyclopedia page shows, already in the player's language.
    internal sealed partial class EncyclopediaCatalog
    {
        private static readonly string[] RuleNames = {
            "不限抽取条件", "无其他抽取条件", "须启用蛮族", "须启用城邦", "须允许核武器"
        };

        internal object Options(int speed)
        {
            int last = cards.Max(card => card.EligibleRounds.Last());
            return new {
                build = Brand.DisplayBuild(buildId),
                total = cards.Length,
                iconColumns = IconColumns,
                hasSpeeds = HasSpeeds,
                // Pinned older packages have their own catalogs without schedule data.
                hasOdds = tierOdds != null,
                tiers = new[] { Locale.Text("全部品级") }.Concat(Tiers.Select(name => Locale.Text(name))),
                categories = new[] { Category.Any }.Concat(cards.Select(card => card.EffectCategory).Distinct()
                    .OrderBy(value => value)).Select(value => new { id = (int)value, name = CategoryLabel(value) }),
                // Each round names the turn it opens on at the chosen speed.
                rounds = new[] { Locale.Text("全部抽取轮次") }.Concat(Enumerable.Range(1, last)
                    .Select(number => RoundTitle(number, speed))),
                rules = RuleNames.Select(name => Locale.Text(name)),
                speeds = SpeedNames.Select(name => Locale.Text(name))
            };
        }

        internal object Results(string query, int tier, int category, int round, int rules)
        {
            var found = Find(query, tier - 1, (Category)category, round, (Rules)rules);
            return new {
                count = found.Length == cards.Length ? Locale.Text("{0} 张海克斯", found.Length) :
                    Locale.Text("{0} / {1} 张海克斯", found.Length, cards.Length),
                // Typing a card's exact name or number selects it.
                exact = found.Length > 0 && found[0].IsExact(Locale.SearchForm(query.Trim())),
                cards = found.Select(card => new { card.code, card.tier, name = card.NameLabel, label = card.TierLabel, card.icon })
            };
        }

        internal object Details(string code, int round, int speed)
        {
            var card = cards.FirstOrDefault(entry => entry.code == code);
            if (card == null)
                return null;
            var requirements = new List<string>();
            if (card.barbarians) requirements.Add(Locale.Text("须启用蛮族"));
            if (card.cityStates) requirements.Add(Locale.Text("须启用城邦"));
            if (card.nukes) requirements.Add(Locale.Text("须允许核武器"));
            requirements.AddRange(card.limits.Select(limit => limit.DisplayText));
            // A chosen draft round shows only the values dealt in that round.
            var shown = round > 0 ? card.effects.Where(group => group.rounds.Contains(round)).ToArray() : card.effects;
            string speedName = Locale.Text(SpeedNames[speed]);
            return new {
                card.code, card.tier, card.icon,
                tag = card.code + " · " + card.TierLabel + " · " + CategoryLabel(card.EffectCategory),
                title = card.NameLabel,
                english = Locale.Language == Locale.English ? "" : card.english,
                offered = Locale.Text("{0}可能抽取", card.EligibleRounds.Length == 1
                    ? RoundTitle(card.EligibleRounds[0], speed) : RoundLabel(card.EligibleRounds)),
                requirements,
                heading = Locale.Text("卡牌效果 · {0}", round > 0
                    ? Locale.Text("第 {0} 轮", round) + " · " + speedName : speedName),
                effects = shown.Select(group => new {
                    rounds = shown.Length == 1 ? "" : RoundLabel(group.rounds), text = group.Display(SpeedPercents[speed])
                })
            };
        }

        internal object Odds()
        {
            if (tierOdds == null || !HasSpeeds)
                return null;
            return new {
                rows = roundTurns.Select((turn, i) => new {
                    turns = SpeedPercents.Select(percent => AtSpeed(turn, percent)),
                    odds = tierOdds[i].Select(value => value.ToString("0.0") + "%"),
                    widths = tierOdds[i]
                }),
                mix = Locale.Text("混合 {0}%     ·     全棱彩 {1}%     ·     第 3 轮棱彩，其余白银 {2}%",
                    scheduleMix[0], scheduleMix[1], scheduleMix[2])
            };
        }

        private string RoundTitle(int number, int speed)
        {
            return HasSpeeds && number <= roundTurns.Length
                ? Locale.Text("第 {0} 轮 · 第 {1} 回合", number, AtSpeed(roundTurns[number - 1], SpeedPercents[speed]))
                : Locale.Text("第 {0} 轮", number);
        }

        private static string RoundLabel(int[] rounds)
        {
            var sorted = rounds.OrderBy(number => number).ToArray();
            int first = sorted[0], last = sorted[sorted.Length - 1];
            string value = sorted.Length > 1 && last - first + 1 == sorted.Length ?
                first + "–" + last : String.Join(Locale.Language == Locale.English ? ", " : "、", sorted);
            return Locale.Text(sorted.Length == 1 ? "第 {0} 轮" : "第 {0} 各轮", value);
        }
    }
}
