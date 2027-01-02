"""The launcher's own pages in Chromium, with the launcher's side of the bridge replaced.

Start tests/LauncherPageServer.cs with a compiled launcher first. It answers the pages' requests with
the launcher's real code, so the encyclopedia and the patch notes here are the ones in that launcher.
  python3 tests/test_launcher_window_browser.py PORT [--shots FOLDER]
"""
import argparse
import json
from pathlib import Path
import re
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright

ADDRESS = "https://launcher.invalid/"
REPO = Path(__file__).resolve().parents[1]
SOURCE = (REPO / "launcher/LauncherWeb.cs").read_text(encoding="utf-8")
HEADERS = "".join(re.findall(r'"([^"]*)"', SOURCE.split("Headers = ")[1].split(";\n")[0]))
POLICY = re.search(r"Content-Security-Policy: (.*?)\\n", HEADERS)[1]
KINDS = {".html":"text/html", ".css":"text/css", ".js":"text/javascript"}
BRIDGE = """
window.sent = []; window.ears = [];
window.chrome = {webview:{postMessage:text => sent.push(JSON.parse(text)), addEventListener:(name, ear) => ears.push(ear)}};
window.push = data => Promise.all(ears.map(ear => ear({data})));
"""
EVERYTHING = """website github play update use pin restore remove copy folder check automatic hangs language launch report video multi mod-check mod-install mod-zip mod-verify mod-folder mod-restore mod-keep""".split()
BETA = "1.0.25-0123456789ab-mp-probe"
UNIFIED = dict(installed="Beta 1.0.25", installedId=BETA, matchInstalled=BETA, latest="Beta 1.0.25",
               latestId=BETA, matchLatest=BETA)


def state(**changes):
    return dict(dict(can=EVERYTHING, language="zh-Hans", status="已是最新版，可通过 Steam 启动。", launcher="2.0.8", update=None,
        updateProblem=None, edition="", game=r"C:\Program Files (x86)\Steam\steamapps\common\Sid Meier's Civilization V",
        installed="Beta 1.0.14", installedId="0.1.0-alpha73", latest="Beta 1.0.14", latestId="0.1.0-alpha73", play="启动游戏",
        report=None, observer=None, keepMatch=True, waiting=False, running=False, restart=False, busy=False, playing=False, problem=False, pinned=False, automatic=False, hangs=False,
        retry=False, elevated=False), **changes)


VIDEO = dict(file="DirectX 11", window="1500x900", windows=["1500x900", "1920x1080", "1280x800"], values=dict(FullScreen=0,
    WaitForVSync=1, MSAASamples=8, LeaderQuality=3, UseGPUDecompress=1, OverlayLevel=2, ShadowLevel=3, FOWLevel=3, TerrainDetailLevel=3,
    TerrainTessLevel=2, TerrainShadowQuality=3, TerrainWaterQuality=2, TextureQuality=1, HDStrategicView=1, MinimizeGrayTiles=0, FadeShadows=1))


class Window:
    """One launcher window. The test plays the launcher's part."""

    def __init__(self, browser, port, size, scale=1):
        self.port, self.language, self.problems, self.video = port, "zh-Hans", [], VIDEO
        self.context = browser.new_context(viewport=dict(width=size[0], height=size[1]), device_scale_factor=scale)
        self.context.add_init_script(BRIDGE)
        self.context.route("**/*", self.answer)
        self.context.set_default_timeout(5000)
        self.page = self.context.new_page()
        self.page.on("console", lambda line: line.type == "error" and self.problems.append(line.text))
        self.page.on("pageerror", lambda error: self.problems.append(str(error)))
        self.page.goto(ADDRESS)
        assert self.sent("hello")

    def answer(self, route):
        url = route.request.url
        assert url.startswith(ADDRESS), url
        if url.endswith("/api/report?"):
            body = dict(summary="Mod 版本：0.1.0-alpha73\n游戏日志见下方预览。\n最新转储 CvMiniDump.mdmp", dump=True,
                preview="Lua.log\n" + "\n".join(f"[{i}.250] CHM <b>line</b> {i}" for i in range(300)))
            return route.fulfill(status=200, content_type="application/json", body=json.dumps(body))
        if url.endswith("/api/video?"):
            return route.fulfill(status=200, content_type="application/json", body=json.dumps(self.video))
        file = REPO / "launcher/ui" / (url[len(ADDRESS):] or "index.html")
        if file.is_file():
            return route.fulfill(path=file, headers={"Content-Type":KINDS[file.suffix], "Content-Security-Policy":POLICY})
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}/{url[len(ADDRESS):]}", headers={"X-Language":self.language})
        try:
            with urllib.request.urlopen(request) as answer:
                route.fulfill(status=200, body=answer.read(), headers={"Content-Type":answer.headers["Content-Type"],
                    "Content-Security-Policy":POLICY})
        except urllib.error.HTTPError as error:
            route.fulfill(status=error.code, body=error.read())

    def push(self, link="open", player=None, room=None, stage=None, alone=None, **changes):
        self.language = changes.get("language", "zh-Hans")
        self.page.evaluate("data => push(data)", dict(launcher=state(**changes),
            site=dict(link=link, player=player, room=room, state=stage, alone=alone)))

    def sent(self, name):
        """The last message of this kind since the previous call."""
        found = self.page.evaluate("name => { const last = sent.filter(m => m.name === name).pop(); sent.length = 0; return last }", name)
        return found

    def until(self, test, value=None):
        """The pages' security policy rules out Playwright's own waiting."""
        for _ in range(100):
            if self.page.evaluate(test, value): return
            self.page.wait_for_timeout(50)
        raise AssertionError((test, value))

    def text(self, selector): return self.page.locator(selector).inner_text()

    def fits(self, where):
        """Nothing is wider than its box, and no button's text is cut."""
        wide = self.page.evaluate("""() => [...document.querySelectorAll("body *")].filter(el => el.checkVisibility() &&
            (el.matches("button,select,h1,h2,p,th,td,label") && el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).display !== "inline"
             || el.getBoundingClientRect().right > innerWidth + 1)).map(el => el.tagName + "#" + el.id + " " + el.textContent.slice(0, 40))""")
        assert not wide, (where, wide)


def match_page(w):
    w.push("loading")
    assert w.text("#connection-title") == "正在连接对战网站…" and w.sent("place")["on"] is True
    w.push("offline", alone="play")
    assert "无法连接" in w.text("#connection-title") and w.text("#room") == "离线游玩"
    assert "离线" in w.text("#connection-text")
    w.page.click("#again")
    assert w.sent("home")
    for player, room, stage, alone, line in (None, None, None, None, "正在连接对战网站…"), ("甲", None, None, "play", "Beta 1.0.14"), \
            ("甲", "7KQ2", "ready", None, "房间 7KQ2 · 可以进入游戏"), ("甲", "<i>x</i>", "nonsense", None, "房间 <i>x</i>"):
        w.push(player=player, room=room, stage=stage, alone=alone)
        assert w.text("#room") == line, w.text("#room")
    # Without a room it starts the normal mod, which has to be possible. An open game can always be shown.
    for running, can, off in (False, ["launch"], True), (False, ["launch", "play"], False), (True, ["launch"], False):
        w.push(alone="play", running=running, can=can)
        assert w.page.locator("#launch").is_disabled() == off, (running, can)
    # An open game only has to start again for a room that the player can enter.
    for stage, running, restart, words in ("playing", False, False, "启动游戏"), ("playing", True, False, "回到游戏"), \
            ("draft", True, True, "回到游戏"), ("ready", True, True, "重启并进入"), ("playing", True, True, "重启并进入"):
        w.push(player="甲", room="7KQ2", stage=stage, running=running, restart=restart)
        assert w.text("#launch-text") == words, (stage, w.text("#launch-text"))
    # Without the website nobody can join, so the button only shows the game.
    w.push("offline", player="甲", room="7KQ2", stage="playing", alone="play", running=True, restart=True)
    assert w.text("#launch-text") == "回到游戏" and w.text("#room") == "离线游玩"
    w.push(player="甲", room="7KQ2", stage="playing", running=True, language="en")
    w.until("() => document.querySelector('#launch-text').textContent === 'Back to the game'")
    w.push(player="甲", room="7KQ2", stage="playing")
    w.until("() => document.querySelector('#launch-text').textContent === '启动游戏'")
    w.page.click("#launch")
    assert w.sent("launch")
    # The website's view gets exactly the space between the two bars, in real pixels.
    w.page.evaluate("place()")
    area, scale = w.sent("place"), w.page.evaluate("devicePixelRatio")
    assert area["top"] == round(60 * scale) and area["bottom"] == round(84 * scale) and area["on"], area
    w.page.click("#tab-mod")
    assert w.sent("place")["on"] is False
    w.page.click("#launch")
    assert w.page.evaluate("sent.some(m => m.name === 'launch') && tab === 'match'") and w.sent("place")["on"]
    w.push(can=["website", "github"], busy=True, status="正在下载对局版本…")
    assert w.page.locator("#launch").is_disabled()
    w.push(can=["website"], busy=True, waiting=True)
    assert w.text("#room") == "正在等待服务器准备对局…"


def unified(w):
    page = w.page
    w.push("loading", language="en", installed="Beta 1.0.24", installedId="1.0.24", latest="Beta 1.0.25", latestId=BETA)
    page.click("#tab-mod")
    assert w.text("#installed") == "Beta 1.0.24" and w.text("#latest") == "Beta 1.0.25"
    assert "offline" in w.text("#mod-use")
    assert page.is_hidden("#show-multiplayer") and page.is_hidden("#dev-options") and page.is_hidden("#observer-panel")
    assert page.is_hidden("#dev-restore") and page.is_hidden("#dev-remove")
    page.click("#launch")
    assert w.sent("play") and page.is_visible("#mod")
    assert w.text("#update") == "Update mod"
    page.click("#update")
    assert w.sent("update")
    w.push("offline", alone="play", language="en", installed=None, installedId=None)
    assert w.text("#launch-text") == "Install and play" and w.text("#update") == "Install the mod"
    assert page.is_hidden("#copy") and "offline" not in w.text("#room")
    w.push("offline", alone="play", language="en", **UNIFIED)
    assert page.is_hidden("#update") and w.text("#mod-current") == "Up to date"
    assert page.is_visible("#restore-mods")
    page.click("#restore-mods")
    assert w.sent("mod-restore")
    page.click("#launch")
    assert w.sent("play")
    # One manual download path serves the two interface options, even with an existing installation.
    page.click("#manual")
    assert page.is_visible("#multiplayer") and page.is_hidden("#match-keep-row")
    assert page.is_visible("#match-restore")
    assert page.is_hidden("#match-rules") and page.is_hidden("#match-install") and page.is_hidden("#match-launch")
    page.click("#match-zip")
    assert w.sent("mod-zip") == dict(name="mod-zip", value="chm", on=False)
    page.click("#eui-ui")
    assert "UI_bc1" in w.text("#match-help")
    page.click("#match-zip")
    assert w.sent("mod-zip") == dict(name="mod-zip", value="chm", on=True)
    page.click("#match-verify")
    assert w.sent("mod-verify")["value"] == "chm"
    page.keyboard.press("Escape")
    w.push(language="en", matchManual=True, can=[n for n in EVERYTHING if n not in ("mod-restore", "update")], **UNIFIED)
    assert "manually" in w.text("#mod-use") and page.is_hidden("#update") and page.is_hidden("#restore-mods")
    w.push(language="en", **UNIFIED)
    page.click("#other-builds")
    assert w.sent("mod-check")["value"] == "bnw"
    page.click("#match-install")
    assert w.sent("mod-install")["value"] == "bnw"
    page.keyboard.press("Escape")
    w.push(language="en", matchPrompt=1, matchRequested="older-mp-probe", **UNIFIED)
    assert page.is_visible("#multiplayer") and w.text("#match-target") == "older-mp-probe"
    page.click("#match-install")
    assert w.sent("mod-install")["value"] == "older-mp-probe"
    page.click("#match-zip")
    assert w.sent("mod-zip")["value"] == "older-mp-probe"
    w.push(language="en", matchPrompt=1, matchRequested="older-mp-probe", matchInstalled="older-mp-probe")
    assert page.is_hidden("#match-install")
    page.click("#match-launch")
    assert w.sent("multi")["value"] == "older-mp-probe"
    assert page.is_hidden("#multiplayer")
    w.push(language="en", matchPrompt=2, matchRequested=BETA, installedId=None, installed=None,
           matchLatest=BETA, latest="Beta 1.0.25", latestId=BETA, problem=True, status="Access denied.")
    assert w.text("#match-target") == "Beta 1.0.25" and w.text("#match-message") == "Access denied."
    page.click("#match-zip")
    assert w.sent("mod-zip")["value"] == BETA


def multiplayer(w):
    page = w.page
    w.push(language="en", edition="开发版", alone="multi", matchInstalled="one-mp-probe", matchLatest="two-mp-probe")
    page.click("#show-multiplayer")
    assert w.sent("mod-check")["value"] == "chm"
    assert w.text("#match-installed") == "one-mp-probe" and w.text("#match-target") == "two-mp-probe"
    assert w.text("#match-zip") == "Download ZIP"
    assert page.is_checked("#match-keep") and page.is_visible("#match-restore")
    page.click("#match-keep")
    assert w.sent("mod-keep") == dict(name="mod-keep", value="", on=False)
    w.push(language="en", edition="开发版", keepMatch=False)
    assert not page.is_checked("#match-keep")
    assert page.is_visible("#match-restore")  # a partial managed folder has no build ID
    w.push(language="en", edition="开发版", can=[verb for verb in EVERYTHING if verb != "mod-restore"], matchInstalled="one-mp-probe")
    assert page.is_hidden("#match-restore")
    page.click("#match-zip")
    assert w.sent("mod-zip") == dict(name="mod-zip", value="chm", on=False)
    page.click("#eui-ui")
    page.select_option("#match-rules", "bnw")
    assert w.sent("mod-check")["value"] == "bnw"
    page.click("#match-zip")
    assert w.sent("mod-zip") == dict(name="mod-zip", value="bnw", on=True)
    page.keyboard.press("Escape")
    w.push(language="en", edition="开发版", matchPrompt=1, matchRequested="older-mp-probe", matchManual=True,
           can=[verb for verb in EVERYTHING if verb != "mod-restore"],
           problem=True, status="Access denied.")
    page.wait_for_selector("#multiplayer[open]")
    assert page.input_value("#match-rules") == "older-mp-probe" and page.is_hidden("#match-restore")
    assert "Access denied" in w.text("#match-message") and w.text("#match-launch") == "Launch selected build"
    assert page.is_hidden("#match-keep-row")
    page.click("#match-zip")
    assert w.sent("mod-zip")["value"] == "older-mp-probe"
    page.click("#match-verify")
    assert w.sent("mod-verify")["value"] == "older-mp-probe"
    page.click("#match-launch")
    assert w.sent("multi")["value"] == "older-mp-probe"
    w.push(edition="开发版", matchPrompt=2, matchRequested="older-mp-probe", busy=True, can=[])
    assert page.is_disabled("#match-zip")
    page.keyboard.press("Escape")
    w.push(edition="开发版", matchPrompt=2)
    assert page.is_hidden("#multiplayer")


def encyclopedia(w):
    page = w.page
    w.push()
    page.click("#tab-cards")
    page.wait_for_selector("#card h1")
    def code(): return w.text("#card .tier").split(" ")[0]
    def settle(want): w.until("want => document.querySelector('#card .tier')?.textContent.startsWith(want + ' ')", want)
    total = page.locator("#results li").count()
    assert total == 415 and w.text("#count") == f"{total} 张海克斯"
    page.fill("#query", "P111")
    page.fill("#query", "p11")
    settle("P11")
    page.press("#query", "ArrowDown")
    w.until("() => !document.querySelector('#card .tier').textContent.startsWith('P11 ')")
    assert page.locator("#results [aria-selected=true]").count() == 1
    page.fill("#query", "P11")
    settle("P11")
    turns = {}
    for speed in 0, 2:
        page.select_option("#speed", str(speed))
        page.wait_for_timeout(250)
        turns[speed] = page.locator("#round option").nth(3).inner_text()
        assert code() == "P11"
    assert turns == {0:"第 3 轮 · 第 25 回合", 2:"第 3 轮 · 第 56 回合"}, turns
    before = w.text("#card")
    page.select_option("#round", "3")
    page.wait_for_timeout(250)
    assert code() == "P11" and w.text("#card") != before and page.input_value("#speed") == "2"
    page.click("#show-odds")
    page.wait_for_selector("#odds[open]")
    assert w.sent("place")["on"] is False
    third = page.locator("#odds-rows tr").nth(2).locator("td")
    assert third.nth(1).inner_text() == "56" and third.nth(5).inner_text() == "72.4%", third.all_inner_texts()
    for speed, turn in enumerate(("130", "194", "291", "582")):
        page.select_option("#odds-speed", str(speed))
        assert page.locator("#odds-rows tr").nth(7).locator("td").nth(1).inner_text() == turn
    page.locator("#odds button").click()
    page.wait_for_timeout(250)
    assert page.input_value("#speed") == "3" and page.input_value("#round") == "3" and code() == "P11"
    page.select_option("#round", "0")
    page.locator("#tier button").nth(1).click()
    page.wait_for_selector("#card .empty")
    page.locator("#tier button").nth(0).click()
    settle("P11")
    page.fill("#query", "P144")  # This card has moved to another tier.
    settle("G160")
    page.fill("#query", "S35")
    settle("S35")
    assert page.locator("#card .facts li").count() >= 2
    assert page.locator("#card .effect").count() and "[object" not in w.text("#card")
    assert page.locator("#tier [aria-pressed=true]").inner_text() == "全部品级"
    page.locator("#filters [type=reset]").click()
    w.until("total => document.querySelectorAll('#results li').length === total", total)
    assert code() == "S35"
    # Every icon comes from its own place in the sheet.
    places = page.evaluate("[...document.querySelectorAll('#results .icon:not(.none)')].map(i => i.style.backgroundPosition)")
    assert len(set(places)) > 200, len(set(places))


def notes(w):
    w.push(installedId="0.1.0-alpha73")
    w.page.click("#tab-notes")
    w.page.wait_for_selector("#note h1")
    first = w.text("#note h1")
    assert w.page.locator("#note li").count() > 0 and "[object" not in w.text("#note")
    if "1.0.22" in first:
        assert "P64" in w.text("#note") and "P79" in w.text("#note")
    assert w.page.locator("#versions .tag").count() == 1 and w.text("#channel") == "正式版"
    w.page.locator("#versions li").nth(3).click()
    assert w.text("#note h1") != first
    w.push(installedId="0.1.0-alpha72")
    # By name, as every release adds a row above it.
    w.until("() => document.querySelector('#versions li:has(.tag)')?.textContent.includes('Beta 1.0.13')")
    w.push(**UNIFIED)
    w.until("() => document.querySelector('#versions li:has(.tag)')?.textContent.includes('Beta 1.0.25')")


def settings(w):
    page = w.page
    w.push(edition="开发版", retry=True, update="2.0.1", can=EVERYTHING + ["retry", "restart"])
    page.click("#tab-mod")
    for name in "play update use check copy folder restore remove report retry website github restart".split():
        page.locator(f"button[data-do={name}]:visible").click()
        assert w.sent(name), name
    page.locator("#pin").click()
    assert w.sent("pin")["on"] is True and not page.locator("#pin").is_checked()  # It waits for the launcher.
    w.push(edition="开发版", pinned=True, automatic=True, play="启动固定版本", retry=False)
    assert page.locator("#pin").is_checked() and page.locator("#automatic").is_checked() and page.locator("#retry").is_hidden()
    page.locator("#automatic").click()
    assert w.sent("automatic")["on"] is False
    page.locator("#hangs").click()
    assert w.sent("hangs")["on"] is True and not page.locator("#hangs").is_checked()
    w.push(hangs=True)
    assert page.locator("#hangs").is_checked() and not page.locator("#automatic").is_checked()
    assert page.locator("#observer-panel").is_hidden() and page.locator("#restart").is_hidden()
    w.push(can=["website", "github", "copy"], playing=True, status="游戏运行中 Beta 1.0.14")
    for name in "play update use check folder restore remove report".split():
        assert page.locator(f"button[data-do={name}]").first.is_disabled(), name
    w.push(edition="开发版", observer="0.1.0-build31-bnw-observer", can=EVERYTHING + ["observer", "observer-remove"])
    assert w.text("#observer-install") == "更新观战" and page.locator("#observer-panel").is_visible()
    w.push(report="r1", can=["report-send", "report-save", "report-close"])
    page.wait_for_selector("#report[open]")
    assert "<b>line</b>" in page.input_value("#report-preview") and page.locator("#report-dump").is_checked()
    page.fill("#report-steps", "第三轮选卡后\n游戏退出")
    page.locator("#report-dump").uncheck()
    page.click("#report-send")
    assert w.sent("report-send") == dict(name="report-send", value="第三轮选卡后\n游戏退出", on=False)
    page.keyboard.press("Escape")
    assert w.sent("report-close") and page.locator("#report").is_visible()
    w.push()
    assert page.locator("#report").is_hidden()
    page.click("#show-licenses")
    page.wait_for_selector("#licenses[open]")
    assert all(name in w.text("#licenses-text") for name in ("WebView2-LICENSE", "Microsoft Corporation", "OpenCC-LICENSE"))
    page.keyboard.press("Escape")
    page.select_option("#language", "en")
    assert w.sent("language")["value"] == "en"


def video(w):
    page = w.page
    def field(name): return page.locator(f"#video [name={name}]")
    def open_it():
        page.click("#show-video")
        page.wait_for_selector("#video[open]")
    w.push()
    open_it()
    assert w.sent("place")["on"] is False and "DirectX 11" in w.text("#video-note")
    assert field("window").input_value() == "1500x900" and field("MSAASamples").input_value() == "8" and field("WaitForVSync").is_checked()
    assert page.locator("#video [name]").count() == 17 and page.locator("#video-full").is_hidden()
    page.click("#video-save")  # Nothing changed, so there is nothing to save.
    assert page.locator("#video").is_hidden() and not w.sent("video")
    open_it()
    field("window").select_option("1920x1080")
    field("ShadowLevel").select_option("0")
    field("WaitForVSync").uncheck()
    page.click("#video-save")
    assert json.loads(w.sent("video")["value"]) == dict(window="1920x1080", ShadowLevel="0", WaitForVSync="0")
    open_it()
    field("FullScreen").select_option("1")
    assert field("window").is_hidden() and page.locator("#video-full").is_visible()
    page.locator("#video button").first.click()
    assert page.locator("#video").is_hidden() and not w.sent("video")
    open_it()
    assert field("FullScreen").input_value() == "0"
    w.push(can=["website"], playing=True)
    assert field("FullScreen").is_disabled() and page.locator("#video-save").is_disabled() and "正在运行" in w.text("#video-note")
    page.keyboard.press("Escape")
    w.push()
    w.video = dict(VIDEO, file="DirectX 9", values=dict(VIDEO["values"], LeaderQuality=1, MSAASamples=16))
    open_it()
    assert field("LeaderQuality").locator("option").count() == 3 and field("MSAASamples").input_value() == "16"
    page.keyboard.press("Escape")
    w.video = dict(file=None)
    open_it()
    assert "请先启动一次" in w.text("#video-note") and page.locator("#video-save").is_hidden()


def look(browser, port, folder):
    """Every page at every size, in every language that size is likely to break."""
    for size, scale, language in ((1280, 760), 1, "zh-Hans"), ((1280, 760), 1, "en"), ((984, 611), 1, "en"), ((984, 611), 1, "zh-Hans"), \
            ((1900, 1130), 1, "zh-Hant"), ((1264, 681), 1.5, "en"), ((984, 611), 1.5, "zh-Hans"):
        w = Window(browser, port, size, scale)
        name = f"{size[0]}x{size[1]}@{scale}-{language}"
        play = dict(en="Launch game").get(language, "启动游戏")
        common = dict(language=language, player="Player", room="7KQ2", stage="ready", update="2.0.1", retry=True, edition="开发版",
            running=True, restart=True, play=play, can=EVERYTHING + ["retry", "restart", "observer"], status=dict(en="Up to date. Launch through Steam.").get(language, "已是最新版，可通过 Steam 启动。"))
        for tab, link in ("match", "offline"), ("cards", "open"), ("notes", "open"), ("mod", "open"):
            w.push(link, **common, alone="use" if link == "offline" else None)
            w.page.click("#tab-" + tab)
            w.page.wait_for_timeout(500)
            w.fits((name, tab))
            if folder: w.page.screenshot(path=f"{folder}/{name}-{tab}.png")
        w.page.click("#tab-cards")
        w.page.click("#show-odds")
        w.page.wait_for_timeout(300)
        w.fits((name, "odds"))
        if folder: w.page.screenshot(path=f"{folder}/{name}-odds.png")
        w.page.keyboard.press("Escape")
        w.page.click("#show-video")
        w.page.wait_for_selector("#video[open]")
        w.fits((name, "video"))
        if folder: w.page.screenshot(path=f"{folder}/{name}-video.png")
        w.page.keyboard.press("Escape")
        w.push(**dict(common, matchInstalled="0.1.0-0123456789ab-bnw-mp-probe", matchLatest="0.1.0-0123456789ab-mp-probe"))
        w.page.click("#show-multiplayer")
        w.page.wait_for_selector("#multiplayer[open]")
        w.fits((name, "multiplayer"))
        if folder: w.page.screenshot(path=f"{folder}/{name}-multiplayer.png")
        w.page.keyboard.press("Escape")
        w.push(**dict(common, report="r1"))
        w.page.wait_for_selector("#report[open]")
        w.fits((name, "report"))
        if folder: w.page.screenshot(path=f"{folder}/{name}-report.png")
        w.push(language=language, alone="play", status=dict(en="Ready to play.").get(language, "已是最新版，可通过 Steam 启动。"), **UNIFIED)
        w.page.click("#tab-mod")
        w.page.evaluate("document.querySelector('#mod').scrollTop = 0")
        w.fits((name, "unified"))
        if folder: w.page.screenshot(path=f"{folder}/{name}-unified.png")
        w.page.click("#manual")
        w.fits((name, "manual"))
        if folder: w.page.screenshot(path=f"{folder}/{name}-manual.png")
        w.page.keyboard.press("Escape")
        w.push(language=language, alone="play", installed="Beta 1.0.24", installedId="1.0.24", latest="Beta 1.0.25", latestId=BETA,
               can=[name for name in EVERYTHING if name != "mod-restore"], status=dict(en="Beta 1.0.25 is available.").get(language, "可更新至 Beta 1.0.25。"))
        w.fits((name, "upgrade"))
        if folder: w.page.screenshot(path=f"{folder}/{name}-upgrade.png")
        assert not w.problems, (name, w.problems)
        w.context.close()


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("port", type=int)
    options.add_argument("--shots", type=Path)
    options.add_argument("--browser", default="/usr/bin/chromium")
    options = options.parse_args()
    with sync_playwright() as play:
        browser = play.chromium.launch(executable_path=options.browser)
        for check in match_page, unified, multiplayer, encyclopedia, notes, settings, video:
            w = Window(browser, options.port, (1280, 760))
            check(w)
            assert not w.problems, (check.__name__, w.problems)
            w.context.close()
            print("passed", check.__name__, flush=True)
        look(browser, options.port, options.shots)
        print("passed look")
        browser.close()


if __name__ == "__main__":
    main()
