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
    page.evaluate("s=>window.testData+=s", line(dict(third, initial=True)))
    wait_for("byPlayer.get(0).spent===0")
    assert page.evaluate("turns.length") == 3
    page.evaluate("s=>window.testData=s", line(first))
    wait_for("turns.length===1 && here.turn===92")
    page.evaluate("window.showOpenFilePicker=undefined")
    page.locator("#upload").set_input_files({"name": "demo.jsonl", "mimeType": "text/plain",
                                              "buffer": line(second).strip().encode("utf-8")})
    wait_for("mode==='upload' && here.turn===93")

    # Use a separate temporary log and a server on an OS-selected loopback port.
    log = folder / "CHMSpectator.jsonl"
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
        wait_for("Array.from(document.images).every(i=>i.complete)")
        assert page.evaluate("Array.from(document.images).every(i=>i.naturalWidth>0)")
        with log.open("ab") as f:
            f.write(line(second).encode("utf8"))
        wait_for("here.turn===93")
        response = page.request.get(url + "feed")
        assert len(response.json()["frames"]) == 2
        assert page.request.get(url + "feed", headers={"If-None-Match": response.headers["etag"]}).status == 304
        assert page.request.get(url + "feed", headers={"Sec-Fetch-Site": "cross-site"}).status == 403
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
    print("English and Simplified Chinese browser overview, details, trends, standalone watch, rewind and loopback tests passed.")


if __name__ == "__main__":
    main()
