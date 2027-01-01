"""Optional Chrome integration check. Requires Playwright, Pillow and a local Civ V install."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

TOOLS = Path(__file__).resolve().parents[1] / "tools" / "spectator"
sys.path.insert(0, str(TOOLS))
from example import example
from spectator import render, install, civ_home


def line(row):
    return json.dumps(row, ensure_ascii=False) + "\n"


def exercise(page, folder, args):
    def wait_for(expression):
        # A strict CSP disables eval inside the page's animation loop.
        until = time.monotonic() + 8
        while not page.evaluate("() => " + expression):
            assert time.monotonic() < until, (expression, page.locator("#notice").inner_text(), errors)
            page.wait_for_timeout(100)

    errors = []
    page.on("pageerror", lambda e: errors.append(e))
    page.set_default_timeout(8000)
    cache = folder / "cache"
    html = folder / "CHM Observer.html"
    html.write_bytes(render(args.game, args.db, cache, True))
    page.goto(html.as_uri())
    assert page.locator(".who").count() == 8
    assert page.locator("html").get_attribute("lang") == "zh-CN"
    assert page.locator("#status").inner_text() == "示例"
    assert page.locator("h1").inner_text() == "各文明排名"
    assert page.locator("#turn").inner_text() == "第 106 回合"
    assert "英格兰" in page.locator(".board").inner_text()
    assert "科研" in page.locator("[data-sort=science]").inner_text()
    page.locator("#status").click()
    assert "连接游戏" in page.locator("#help").inner_text()
    assert "Connect a game" not in page.locator("#help").inner_text()
    page.locator("[data-close]").click()
    page.locator(".who[data-player='4']").click()
    assert "伦敦" in page.locator(".cities").inner_text()
    assert "正在研究" in page.locator("#panel-science").inner_text()
    assert "万神殿" in page.locator("#panel-faith").inner_text()
    page.locator("#tech-list summary").click()
    page.locator("#prev").click()
    page.locator("#language").click()
    assert page.locator("#turn").inner_text() == "Turn 105"
    assert page.locator("#tech-list").evaluate("el => el.open")
    assert page.locator("h1").inner_text() == "England"
    assert "London" in page.locator(".cities").inner_text()
    page.reload()
    assert page.locator("#status").inner_text().lower() == "demo"
    assert page.locator("#language").inner_text() == "简体中文"
    page.locator("[data-sort=army]").click()
    assert page.locator("th[aria-sort=descending] [data-sort=army]").count()
    page.locator("#journal").select_option("gold")
    assert page.locator(".activity .gold").count()
    page.locator(".who").first.click()
    page.locator("#tech-list summary").click()
    page.locator(".troop summary").first.click()
    assert page.locator(".techs img").count() > 0
    assert page.locator(".unitrow").first.is_visible()
    page.locator("[data-tab=trends]").click()
    page.locator("#field").select_option("share")
    page.locator("#graph").hover()
    assert page.locator("#guide").get_attribute("d")
    page.locator("[data-toggle]").first.click()
    assert page.locator("[data-toggle][aria-pressed=false]").count() == 1
    page.locator("#language").click()
    assert page.locator("#field").input_value() == "share"
    assert "军事产能占比" in page.locator(".charts h2").inner_text()
    assert page.locator("[data-toggle][aria-pressed=false]").count() == 1
    page.locator("[data-showall]").click()
    page.locator("[data-tab=overview]").click()
    page.locator("#status").click()
    page.locator("[data-close]").click()
    assert page.evaluate("Array.from(document.images).every(i=>i.naturalWidth>0)")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.body.scrollWidth<=innerWidth")
    page.locator("[data-tab=combat]").click()
    assert page.locator("h1").inner_text() == "战斗总览"
    assert page.locator("[data-combat-row]").count() == 8
    assert page.evaluate("document.body.scrollWidth<=innerWidth")
    page.locator("[data-tab=overview]").click()
    page.set_viewport_size({"width": 1440, "height": 900})

    # Exercise the standalone file picker with real browser File objects.
    data = example(args.db)
    first, second, third = data["frames"][:3]
    first["initial"] = True
    first["players"][0]["name"] = "黃金 <img src=x onerror=alert(1)>"
    first["players"][1]["name"] = "Washington"
    first["players"][2].update(name="Washington", nameKey="TXT_KEY_LEADER_WASHINGTON")
    first["players"][1]["cities"][0].update(name="London", nameKey="London")
    first["players"][1]["cities"][1].update(name="Londres", nameKey="TXT_KEY_CITY_NAME_LONDON")
    page.evaluate("""() => {
        window.testData = "";
        window.showOpenFilePicker = async () => [{getFile: async () =>
            new File([testData], "CHMSpectator.jsonl",{lastModified: testData.length})}];
    }""")
    page.evaluate("s=>window.testData=s", line(first) + line(second)[:100])
    page.locator("header [data-open]").click()
    wait_for("mode==='file' && here.turn===92")
    assert page.locator(".who[data-player='0'] img").count() == 1
    assert "黃金" in page.locator(".who[data-player='0']").inner_text()
    assert page.locator("#status").inner_text() == "实时跟踪"
    assert "Washington" in page.locator(".who[data-player='1']").inner_text()
    assert "华盛顿" in page.locator(".who[data-player='2']").inner_text()
    page.locator(".who[data-player='1']").click()
    assert "London" in page.locator(".cities .cityname").nth(0).inner_text()
    assert "伦敦" in page.locator(".cities .cityname").nth(1).inner_text()
    page.locator("[data-tab=overview]").click()
    page.evaluate("s=>window.testData+=s", line(second)[100:])
    wait_for("here.turn===93")
    page.locator("#prev").click()
    assert page.locator("#turn").inner_text() == "第 92 回合"
    page.locator("#language").click()
    assert page.locator("#status").inner_text().lower() == "watching"
    page.evaluate("s=>window.testData+=s", line(third))
    wait_for("turns.length===3")
    assert page.locator("#turn").inner_text() == "Turn 92"
    page.locator("#latest").click()
    assert page.locator("#turn").inner_text() == "Turn 94"
    gold = dict(event="gold", turn=95, player=0, amount=130, kind="plot", item=4, city=8192)
    page.evaluate("s=>window.testData+=s", line(gold) * 2)
    wait_for("byPlayer.get(0).spent===260")

    # Open turn. Two upgrades and a free promotion, a wound, a kill, and a
    # direct removal on the other side without a final HP change.
    unit = first["players"][0]["units"][0]["type"]
    events = [dict(gold, kind="upgrade", amount=n, item=unit, city=-1) for n in (40, 75, 0)]
    hit = dict(event="damage", turn=95, player=0, target=1, unit=unit,
               damage=20, value=24, fullValue=120, kill=False)
    events += [hit, dict(hit, damage=30, value=36, kill=True),
               dict(hit, player=1, target=0, damage=0, value=0, fullValue=60, kill=True),
               dict(hit, player=2, target=3, damage=100, value=100, fullValue=100, kill=True)]
    page.evaluate("s=>window.testData+=s", "".join(map(line, events)))
    # Legacy partial-hit "value" fields are ignored. Only one kill is worth production.
    wait_for("byPlayer.get(0).spent===375 && byPlayer.get(0).destroyed===120")
    assert page.evaluate("!('equivalent' in fields) && !('equivalent' in byPlayer.get(0))")
    page.locator("[data-tab=combat]").click()
    page.locator("[data-period='1']").click()
    cells = page.locator("[data-combat-row='0'] td")
    assert [cells.nth(i).inner_text().strip() for i in range(1, 7)] == [
        "2.00×", "120", "60", "+60", "1 / 1", "50 / 0"]
    assert "115" in cells.nth(7).inner_text() and "2 paid upgrades" in cells.nth(7).inner_text()
    for i, ratio in enumerate(("0.50×", "∞", "0.00×", "—"), 1):
        assert page.locator(f"[data-combat-row='{i}'] .ratio").inner_text() == ratio
    page.locator("[data-battle-sort=ratio]").click()
    assert page.locator("[data-combat-row]").first.get_attribute("data-combat-row") == "2"
    # A forced disband changes only its owner's total, never a matchup.
    deficit = dict(event="deficit", turn=95, player=0, unit=unit, fullValue=40)
    page.evaluate("s=>window.testData+=s", line(deficit))
    wait_for("byPlayer.get(0).losses===100")
    assert cells.nth(1).inner_text() == "1.20×" and cells.nth(5).inner_text() == "1 / 2"
    assert "40" in cells.nth(3).inner_text() and cells.nth(4).inner_text() == "+20"
    assert page.evaluate("byPlayer.get(1).destroyed===60 && byPlayer.get(0).deficitLost===1")
    page.locator("[data-combatant='0']").click()
    assert page.locator("[data-rival='1'] td").nth(1).inner_text() == "2.00×"
    assert page.locator(".battle-log>div").count() == 4
    page.locator("[data-deficit]").click()
    assert page.locator(".battle-log>div").count() == 1
    assert "Treasury deficit" in page.locator(".battle-log").inner_text()
    assert "-40" in page.locator(".battle-log").inner_text()
    page.locator("[data-enemy='1']").click()
    assert page.locator(".battle-log>div").count() == 3
    page.locator("[data-battle-filter=kills]").click()
    assert page.locator(".battle-log>div").count() == 2
    page.locator("[data-battle-filter=upgrade]").click()
    assert page.locator(".battle-log>div").count() == 2
    page.locator("#language").click()
    assert "升级记录" in page.locator("#matchups").inner_text()
    assert "付费升级 2 次" in cells.nth(7).inner_text()
    page.locator("#prev").click()
    assert cells.nth(1).inner_text() == "—" and page.locator(".battle-log").count() == 0
    page.locator("#latest").click()
    page.locator("[data-tab=empire]").click()
    assert "国库亏损" in page.locator("#panel-damage").text_content()
    page.locator("[data-upgrade-open='0']").click()
    assert page.locator(".battle-log>div").count() == 2
    page.locator("#language").click()
    page.evaluate("s=>window.testData+=s", line(dict(third, initial=True)))
    wait_for("byPlayer.get(0).spent===0")
    assert cells.nth(1).inner_text() == "—" and page.locator(".battle-log").count() == 0
    assert page.evaluate("byPlayer.get(0).upgradeGold===0 && byPlayer.get(0).losses===0")
    assert page.locator("[data-deficit]").is_disabled()
    assert page.evaluate("turns.length") == 3
    page.evaluate("s=>window.testData=s", line(first))
    wait_for("turns.length===1 && here.turn===92")
    page.evaluate("window.showOpenFilePicker=undefined")
    page.locator("#upload").set_input_files({"name": "demo.jsonl", "mimeType": "text/plain",
                                              "buffer": line(second).strip().encode("utf-8")})
    wait_for("mode==='upload' && here.turn===93")

    # Rewind T2, then load twice. Each counter is cumulative within one session.
    assert page.evaluate(r"""() => {
        const state={frames:new Map(),events:[],skipped:0};
        const row=(turn,startTurn,ruins,initial=false)=>JSON.stringify({
          turn,startTurn,initial,players:[{id:0,civ:1,ruins}]
        });
        readRows([row(0,0,1),row(1,0,3),row(2,0,6),row(2,2,0,true),
                  row(2,2,1),row(3,2,2),row(4,4,0,true),row(4,4,0,true)].join("\n"),state);
        const counts=()=>withRuinHistory([...state.frames.values()]).map(f=>f.players[0].ruins);
        const before=counts(), again=counts();
        readRows(row(0,0,0,true),state);
        return [before,again,counts()];
    }""") == [[1,3,4,5,5],[1,3,4,5,5],[0]]

    # Use a separate temporary log and a server on an OS-selected loopback port.
    log = folder / "CHMSpectator.jsonl"
    first["players"][0].update(ruins=4, allies=["Geneva"], goldenAges=2,
                                goldenProgress=45, goldenThreshold=500, goldenTurns=0)
    # A load at T93 resets the core. Its final report replaces the initial one.
    second["startTurn"] = 93
    second["players"][0].update(ruins=0, allies=["Geneva"], goldenAges=2,
                                 goldenProgress=45, goldenThreshold=500, goldenTurns=0)
    log.write_bytes(line(first).encode("utf8"))
    command = [sys.executable, "-u", str(TOOLS / "spectator.py"), "--no-browser",
               "--game", str(args.game), "--db", str(args.db), "--cache", str(cache), "--log", str(log)]
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, text=True)
    try:
        url = proc.stdout.readline().strip().split()[-1]
        assert url.startswith("http://127.0.0.1:")
        page.goto(url)
        wait_for("mode==='server' && here.turn===92")
        assert page.locator("#status").inner_text() == "本地日志"
        assert "Geneva" in page.locator("table.compact").first.inner_text()
        wait_for("Array.from(document.images).every(i=>i.complete)")
        assert page.evaluate("Array.from(document.images).every(i=>i.naturalWidth>0)")
        with log.open("ab") as f:
            f.write(line(second).encode("utf8"))
        wait_for("here.turn===93")
        assert page.evaluate("byPlayer.get(0).ruins") == 4
        cell = page.locator("table.compact tr").filter(has_text="Geneva").locator("td").nth(2)
        assert cell.inner_text() == "4" and "92" in cell.get_attribute("title")
        response = page.request.get(url + "feed")
        assert len(response.json()["frames"]) == 2
        assert page.request.get(url + "feed", headers={"If-None-Match": response.headers["etag"]}).status == 304
        assert page.request.get(url + "feed", headers={"Sec-Fetch-Site": "cross-site"}).status == 403

        # Rome's scout, Gao's granary and Harar's chop in build 50.
        assert page.evaluate("""[
          productionETA({cost:16,progress:0,production:12.74,productionBonus:12.74}),
          productionETA({cost:40,progress:19.1,production:10,productionBonus:5.56}),
          productionETA({cost:26,progress:12.6,production:3.15,productionBonus:13}),
          productionETA({cost:40,progress:19.1,production:10,productionBonus:5.56,productionTurns:1})
        ]""") == [1, 2, 1, 1]

        # Center the city with a natural wonder one hex east.
        fuji = page.evaluate("Number(Object.keys(maps.types.feature).find(i=>maps.types.feature[i].includes('FUJI')))")
        assert fuji >= 0
        plots = [dict(i=i, terrain=0, kind=1, feature=fuji if i==61 else -1, improvement=-1, resource=-1,
                      route=-1, rivers=0, owner=-1, yields=[3,2,0,0,0,0]) for i in range(121)]
        players = [dict(id=p["id"], civ=p["civ"], name=p["name"], alive=True, capitalX=i,
                        ruins=4, allies=["Geneva"], goldenAges=2, goldenTurns=i*5,
                        goldenProgress=45, goldenThreshold=500) for i,p in enumerate(second["players"])]
        city = dict(owner=players[0]["id"], id=1, name="Capital", x=5, y=5, hp=200, maxHp=200,
                    population=8, capital=True, strength=15, kind="unit", item=1, cost=50, progress=25, majority=1,
                    productionTurns=3, foodStored=20, foodNeeded=40, growthTurns=7,
                    religions=[dict(id=0, followers=2, pressure=0, beliefs=[1]),
                               dict(id=1, followers=6, pressure=12, beliefs=[2,3], name="Moon", holy=True)])
        players[0]["ruins"] = 1  # Live pickup since the report.
        players[1]["human"] = False
        players.append(dict(id=22, civ=0, name="Geneva", minor=True, alive=True))
        # Identical local IDs must retain each owner's own production.
        ai = dict(city, owner=players[1]["id"], x=2, name="Computer", progress=15, productionTurns=12, foodStored=10, growthTurns=14)
        minor = dict(city, owner=22, x=8, name="Geneva", progress=45, productionTurns=1, foodStored=30, growthTurns=2)
        # The city and a docked carrier share a hex, but not their aircraft.
        fighter, ship, infantry = page.evaluate("""['UNIT_FIGHTER','UNIT_CARRIER','UNIT_INFANTRY'].map(code=>
            Number(Object.keys(maps.types.unit).find(i=>maps.types.unit[i]===code)))""")
        carrier = dict(owner=city["owner"], id=11, type=ship, x=5, y=5, hp=100, maxHp=100, civilian=False)
        coast = page.evaluate("Number(Object.keys(maps.types.terrain).find(i=>maps.types.terrain[i]==='TERRAIN_COAST'))")
        plots[59].update(terrain=coast, kind=3, yields=[1, 0, 1, 0, 0, 0])
        garrison = dict(carrier, id=12, type=infantry)
        planes = [dict(carrier, type=fighter, id=i, air=True, hp=90+i) for i in range(6)]
        for plane in planes[4:]:
            plane["carrier"] = f"{carrier['owner']}/{carrier['id']}"
        world = dict(initial=True, turn=93, ms=1000, width=11, height=11, plots=plots,
                     players=players, cities=[city, ai, minor], units=[garrison, carrier, *planes])
        path = log.with_name("CHMWorld.jsonl")
        path.write_bytes(line(world).encode("utf8"))
        # The canvas must paint the order to the right of the name before hover.
        page.evaluate("""() => {
          window.painted = {};
          window.portraits = new Set();
          window.icons = new Set();
          window.symbols = {};
          window.populations = new Set();
          window.airCounts = {};
          window.bars = {};
          window.foodBars = {};
          const fill = CanvasRenderingContext2D.prototype.fillRect;
          CanvasRenderingContext2D.prototype.fillRect = function(x,y,w,h) {
            if(this.canvas.classList.contains('cx-map') && this.fillStyle==='#ffbe48')
              bars[x]={x,y,w,h};
            if(this.canvas.classList.contains('cx-map') && this.fillStyle==='#9ddd43')
              foodBars[x]={x,y,w,h};
            return fill.call(this,x,y,w,h);
          };
          const drawImage = CanvasRenderingContext2D.prototype.drawImage;
          CanvasRenderingContext2D.prototype.drawImage = function(img,...args) {
            if(this.canvas.classList.contains('cx-map') && img.src) {
              const path = new URL(img.src).pathname;
              portraits.add(path);
              if(path==='/art/unit/1') icons.add(args[0]);
              if(path.startsWith('/art/religion/')) {
                const [x,y,w,h]=args;
                symbols[x+w/2]=[x+w/2,y+h/2];
              }
            }
            return drawImage.call(this,img,...args);
          };
          const draw = CanvasRenderingContext2D.prototype.fillText;
          CanvasRenderingContext2D.prototype.fillText = function(label, x, ...args) {
            if(this.canvas.classList.contains('cx-map')) {
              painted[label]=x;
              if(label==='8')populations.add(x);
              if(this.fillStyle==='#fff3d1')airCounts[label]=[x,args[0]];
            }
            return draw.call(this,label,x,...args);
          };
        }""")
        page.locator("#openWorld").click()
        page.locator(".cx-player").first.wait_for()
        assert "Geneva" in page.locator(".cx-allies").first.inner_text()
        assert page.locator('.cx-player[data-id="0"] .cx-era b').first.inner_text() == "5"
        assert "45/500" in page.locator(".cx-era").first.inner_text()
        assert "剩 5 回合" in page.locator(".cx-era").nth(1).inner_text()
        wait_for("portraits.has('/art/religion/1') && icons.size===3")
        assert page.evaluate("!(names.unit[1] in painted) && !Object.keys(painted).some(s=>s.includes('≈'))")
        bars = page.evaluate("Object.values(bars).sort((a,b)=>a.x-b.x)")
        icons = page.evaluate("[...icons].sort((a,b)=>a-b)")
        titles = page.evaluate("""Object.keys(painted).filter(s=>s.endsWith(' ★'))
                                  .map(s=>painted[s]).sort((a,b)=>a-b)""")
        symbols = page.evaluate("Object.values(symbols).sort((a,b)=>a[0]-b[0])")
        pops = page.evaluate("[...populations].sort((a,b)=>a-b)")
        assert len(bars) == len(titles) == len(symbols) == len(pops) == 3
        turns = page.evaluate("[painted['12'], painted['3'], painted['1']]")
        food = page.evaluate("Object.values(foodBars).sort((a,b)=>a.x-b.x)")
        growth = page.evaluate("[painted['14'], painted['7'], painted['2']]")
        assert len(food) == 3
        assert abs(food[0]["h"]/food[1]["h"] - 0.5) < 0.01
        assert abs(food[2]["h"]/food[1]["h"] - 1.5) < 0.01
        for pop, meter, n, symbol, x, eta, bar, icon in zip(pops, food, growth, symbols, titles, turns, bars, icons):
            assert pop < meter["x"] < n < symbol[0] < x < eta < bar["x"] < icon
            assert meter["h"] > meter["w"]
            assert bar["h"] > bar["w"]
        assert abs(bars[0]["h"]/bars[1]["h"] - 0.6) < 0.01
        assert abs(bars[2]["h"]/bars[1]["h"] - 1.8) < 0.01
        assert page.locator('[data-cx="yields"]').get_attribute("aria-pressed") == "true"
        page.mouse.move(720,450)
        tip = page.locator(".cx-tooltip")
        tip.wait_for()
        assert all(text in tip.inner_text() for text in ("50%", "20/40", "7 回合后增长", "Moon", "6 人", "+12/回合", "信条", "食物 3", "产能 2")), tip.inner_text()
        assert "驻城飞机 · 4" in tip.inner_text() and "舰载机 · 2" in tip.inner_text()
        counts = page.evaluate("airCounts")
        assert set(counts) == {"4", "2"} and counts["4"][1] < symbols[1][1] < counts["2"][1]
        assert not page.evaluate("Object.keys(painted).some(s=>s.startsWith('+'))")
        fighter_name = page.evaluate("id => names.unit[id]", fighter)
        for count, group in (("4", planes[:4]), ("2", planes[4:])):
            page.mouse.move(*counts[count])
            assert tip.inner_text().splitlines()[1:] == [
                f"{fighter_name} · {p['hp']}/100" for p in group]
        # Rebase one plane in port, then send the ship and its remaining plane west.
        del planes[4]["carrier"]
        carrier["x"] = planes[5]["x"] = 4
        with path.open("ab") as f:
            f.write(line(dict(turn=93, ms=1050, unitChanges=[carrier, *planes[4:]])).encode("utf8"))
        wait_for("airCounts['5'] && airCounts['1'] && airCounts['1'][0]<670")
        assert page.evaluate("airCounts['1'][1] > 450")
        assert "驻城飞机 · 5" in tip.inner_text() and "舰载机" not in tip.inner_text()
        page.mouse.move(*page.evaluate("airCounts['1']"))
        assert "舰载机 · 1" in tip.inner_text() and "95/100" in tip.inner_text()
        page.mouse.move(*page.evaluate("airCounts['5']"))
        assert "驻城飞机 · 5" in tip.inner_text() and "94/100" in tip.inner_text()
        page.mouse.move(*symbols[1])
        assert tip.locator(".cx-holy").inner_text() == "Moon的圣城"
        rows = tip.locator("div").all_inner_texts()
        assert rows[1] == "6 追随者（+12 压力）" and rows[-1] == "2 追随者"
        assert rows[2:-1] == page.evaluate("[maps[language].belief[2],maps[language].belief[3]]")
        assert "产能" not in tip.inner_text()
        city.update(progress=40, majority=0, foodStored=32, growthTurns=4)
        city["religions"] = [dict(id=0, followers=8, pressure=0, beliefs=[1])]
        with path.open("ab") as f:
            f.write(line(dict(turn=93, ms=1100, cities=[city, ai, minor])).encode("utf8"))
        wait_for("document.querySelector('.cx-religion-tip').textContent.includes('万神殿')")
        assert tip.locator(".cx-holy").count() == 0
        assert tip.locator(".cx-belief").inner_text() == page.evaluate("maps[language].belief[1]")
        wait_for("portraits.has('/art/religion/0')")
        updated = page.evaluate("Object.values(bars).sort((a,b)=>a.x-b.x)[1]")
        stored = page.evaluate("Object.values(foodBars).sort((a,b)=>a.x-b.x)[1]")
        assert stored["y"] < food[1]["y"]
        assert abs(stored["y"]+stored["h"] - food[1]["y"]-food[1]["h"]) < 0.01
        assert updated["y"] < bars[1]["y"]
        assert abs(updated["y"]+updated["h"] - bars[1]["y"]-bars[1]["h"]) < 0.01
        page.mouse.move(titles[1],symbols[1][1])
        assert "80%" in tip.inner_text() and "万神殿" in tip.inner_text()
        page.mouse.move(803,458)
        assert "富士" in tip.inner_text()

        # A build 50 city-state's progress comes from the matching start-of-turn save.
        legacy = dict(owner=22, id=1, name="LegacyTown", x=5, y=5, population=6, hp=200, maxHp=200,
                      religionTurn=94, majority=-1, religions=[],
                      savedProgress=dict(foodStored=20, foodNeeded=34, growthTurns=5, kind="unit",
                                         item=2, cost=23, progress=8, production=6, productionBonus=3.5))
        page.evaluate("window.painted={}")
        with path.open("ab") as f:
            f.write(line(dict(turn=94, ms=1200, cities=[legacy], unitRemoved=[garrison, carrier, *planes])).encode("utf8"))
        wait_for("portraits.has('/art/unit/2')")
        wait_for("!!painted.LegacyTown")
        assert page.evaluate("painted['6'] < painted['5'] && painted['5'] < painted.LegacyTown && painted.LegacyTown < painted['2']")
        page.mouse.move(720,450)
        assert "按自动存档估算" in tip.inner_text() and "50%" in tip.inner_text()

        # Change the human city's order twice without ever appending a new turn report.
        player = second["players"][0]
        town = dict(owner=player["id"], id=player["cities"][0]["id"], name="HumanTown",
                    x=5, y=5, population=6, hp=200, maxHp=200, religionTurn=94, majority=-1, religions=[])
        for i, (item, progress, turns) in enumerate(((2, 24, 3), (1, 11, 4))):
            town["turnProduction"] = dict(kind="unit", item=item, cost=50, progress=progress, production=10)
            page.evaluate("window.painted={}")
            with path.open("ab") as f:
                f.write(line(dict(turn=94, ms=1300+i*100, cities=[town])).encode("utf8"))
            wait_for(f"painted.HumanTown < painted['{turns}']")
            assert "按本回合结算" in tip.inner_text() and f"{progress}/50" in tip.inner_text()
        # A pickup in the final seconds can reach the report after the last map roster.
        third["startTurn"] = 93
        third["players"][0]["ruins"] = 2
        with log.open("ab") as f:
            f.write(line(third).encode("utf8"))
        wait_for("""document.querySelector('.cx-player[data-id="0"] .cx-era b').textContent==='6'""")
        assert page.evaluate("byPlayer.get(0).ruins") == 6
        page.keyboard.press("y")
        assert page.locator('[data-cx="yields"]').get_attribute("aria-pressed") == "false"
        # An older roster has no quest data. It must not appear peaceful by default.
        assert "和平" not in page.locator(".cx-relations").first.inner_text()
        page.locator('[data-cx="states"]').click()
        panel = page.locator(".cx-states")
        assert "更新游戏内观战界面" in panel.inner_text() and "和平" not in panel.inner_text()
        shared = {"kind": "KILL_CAMP", "target": "(2, 8)", "turns": 3, "global": True}
        # A six-player match with populated late-game cards.
        players = [p for p in players if p["id"] not in (5, 6)]
        for p in players[:-1]:
            p.update(allies=["Venice", "Panama City", "Cape Town"], tourism=123,
                     policies=[dict(id=i, count=4) for i in range(6)], wonders=list(range(12)))
        players[-1].update(wars=[2], quests=[
            dict(shared, player=0), dict(shared, player=1),
            dict(shared, player=0, kind="CONTEST_TECHS", target="2 / 5"),
            dict(shared, player=1, kind="CONTEST_TECHS", target="5 / 5"),
            dict(player=0, kind="CONNECT_RESOURCE", target="Iron <ore>"),
            dict(player=1, kind="GIFT_UNIT", event=True)])
        players.append(dict(id=23, civ=0, name="Florence", minor=True, alive=True, wars=[],
                            quests=[dict(player=7, kind="CONSTRUCT_WONDER", target="Stonehenge")]))
        players.append(dict(id=63, civ=0, name="Barbarians", minor=True, alive=True, barbarian=True))
        with path.open("ab") as f:
            f.write(line(dict(turn=94, ms=1500, players=players)).encode("utf8"))
        panel.locator(".cx-quest").first.wait_for()
        assert panel.locator(".cx-state").count() == 2
        assert "Geneva" in page.locator('.cx-player[data-id="2"] .cx-wars').inner_text()
        assert "交战" in panel.locator(".cx-state").first.inner_text()
        assert "和平" in panel.locator(".cx-state").last.inner_text()
        assert panel.locator(".cx-quest").count() == 5
        assert "2 / 5" in panel.inner_text() and "5 / 5" in panel.inner_text()
        assert all(s in panel.inner_text() for s in ("公共", "(2, 8)", "剩 3 回合", "专属", "Iron <ore>", "事件"))
        panel.locator("select").select_option("1")
        assert "专属" not in panel.inner_text() and "交战" not in panel.inner_text()
        assert "公共" in panel.inner_text() and "事件" in panel.inner_text()
        assert "2 / 5" not in panel.inner_text() and "5 / 5" in panel.inner_text()
        page.keyboard.press("Escape")
        assert not panel.is_visible() and page.locator("#chm-cast").is_visible()

        # Tab from the map opens the information panel. Inside the controls
        # it remains ordinary keyboard focus navigation.
        page.locator("#chm-cast").focus()
        page.keyboard.press("Tab")
        assert panel.is_visible() and "Stonehenge" in panel.inner_text()
        panel.locator("select").focus()
        page.keyboard.press("Tab")
        assert panel.locator('[data-cx="close-picker"]').evaluate("el=>el===document.activeElement")
        page.keyboard.press("Escape")
        page.keyboard.press("Tab")
        assert not panel.is_visible()
        page.set_viewport_size({"width": 1920, "height": 1200})
        for side in ("west", "east"):
            rail = page.locator(".cx-" + side)
            assert rail.locator(".cx-player").count() == 3
            assert rail.evaluate("el=>el.scrollHeight===el.clientHeight && el.scrollWidth===el.clientWidth")
            assert all(s not in rail.inner_text() for s in ("任务", "专属", "Iron <ore>", "Stonehenge", "(2, 8)"))
        assert "和平" in page.locator('.cx-player[data-id="3"] .cx-relations').inner_text()
        card = page.locator('.cx-player[data-id="2"]')
        assert "Cape Town" in card.locator(".cx-allies").get_attribute("title")
        assert "Geneva" in card.locator(".cx-wars").get_attribute("title")
        assert page.evaluate("""document.querySelector(".cx-east").getBoundingClientRect().bottom <
                                  document.querySelector(".cx-inset").getBoundingClientRect().top""")
        page.set_viewport_size({"width": 480, "height": 720})
        assert page.locator(".cx-player").evaluate_all("cards=>cards.every(c=>c.scrollWidth===c.clientWidth)")

        # The city-state picker is independent of team assignment or first capitals.
        players[0]["capitalX"] = -1
        with path.open("ab") as f:
            f.write(line(dict(turn=94, ms=1600, players=players, cities=[town, ai, minor])).encode("utf8"))
        page.locator(".cx-waiting").wait_for()
        page.keyboard.press("d")
        assert panel.is_visible() and "交战" in panel.inner_text()
        assert panel.evaluate("p=>p.scrollWidth===p.clientWidth && [...p.children].every(e=>e.scrollWidth===e.clientWidth)")
        panel.locator('[data-cx="locate"]').first.click()
        assert not panel.is_visible() and page.locator('[data-cx="follow"]').get_attribute("aria-pressed") == "false"
        page.keyboard.press("c")
        assert "Geneva" in page.locator(".cx-citylist").inner_text()
        page.keyboard.press("Escape")
        page.keyboard.press("Escape")
    finally:
        proc.terminate()
        proc.wait(timeout=10)
    assert not errors, errors


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, default=install())
    parser.add_argument("--db", type=Path, default=civ_home() / "cache/Civ5DebugDatabase.db")
    parser.add_argument("--browser", type=str, help="Path to a Chromium executable")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="chm-browser-") as temp, sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=args.browser)
        try:
            exercise(browser.new_page(), Path(temp), args)
        finally:
            browser.close()
    print("English and Simplified Chinese browser overview, details, combat, forced disbands, upgrades, trends, standalone watch, rewind and loopback tests passed.")


if __name__ == "__main__":
    main()
