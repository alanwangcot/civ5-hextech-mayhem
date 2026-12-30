# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The website as the launcher shows it, with a stand-in for the launcher's side. Requires Playwright."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from test_match_site import Browser, accounts, site_server
from play import Play
from store import Store

# What WebView2 gives a page. Tests read what the page sent and send what the launcher would.
BRIDGE = """
const sent = [], ears = [];
window.chrome = {webview:{postMessage:text => sent.push(JSON.parse(text)), addEventListener:(name, ear) => ears.push(ear)}};
window.fromPage = () => sent.splice(0);
window.toPage = data => ears.forEach(ear => ear({data}));
"""


def run(browser, shots):
    with TemporaryDirectory() as folder:
        store = Store(Path(folder) / "site.sqlite3")
        site = site_server.build(store.path, 0)
        Thread(target=site.serve_forever, daemon=True).start()
        problems, home = [], f"http://127.0.0.1:{site.server_port}/"
        context = browser.new_context(viewport=dict(width=1280, height=640))
        context.set_default_timeout(6000)
        context.add_init_script(BRIDGE)
        page = context.new_page()
        page.on("console", lambda m: m.type == "error" and "status of" not in m.text and problems.append(m.text))
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.goto(home)

        def shot(name):
            if shots:
                page.wait_for_timeout(300)
                page.screenshot(path=shots / f"launcher-{name}.png")

        def told(wanted):
            """Wait until the page has sent exactly this, or a message with this one field."""
            seen = []
            for _ in range(80):
                for message in page.evaluate("fromPage()"):
                    seen.append(message)
                    if message == wanted or list(message) == [wanted]:
                        return message
                page.wait_for_timeout(100)
            raise AssertionError((wanted, seen))

        def launch(words):
            page.evaluate("toPage({launch:true})")
            expect(page.locator("#toast p")).to_have_text(words)

        # Signed out. The launcher has its own title and language switch.
        told(dict(name=None, room=None, state=None))
        expect(page.locator("html")).to_have_class("embedded")
        expect(page.locator(".brand")).to_be_hidden()
        assert page.get_by_role("button", name="English").count() == 0
        launch("请先登录，再启动游戏。")
        shot("sign-in")

        guest = Browser(site.server_port)
        for name in ("Host", "Guest"):
            invite, = accounts.create_invites(store, 1, "")
            assert guest.post("register", invite=invite, name=name, password="harbour-Lantern")[0] == 200
        page.get_by_label("用户名").fill("Host")
        page.get_by_label("密码").fill("harbour-Lantern")
        page.locator("form button").click()
        told(dict(name="Host", room=None, state=None))
        launch("请先创建或加入一个房间。")

        page.get_by_role("button", name="1v1").click()
        page.get_by_role("button", name="创建房间").click()
        code = page.locator(".ticket .code").inner_text()
        told(dict(name="Host", room=code, state="open"))
        assert guest.post("room/join", code=code)[0] == 200
        assert guest.post("room/say", code=code, text="马上来")[0] == 200
        expect(page.locator(".lines")).to_contain_text("马上来")
        # A redrawn room must not disturb a message being typed.
        page.locator(".chat input").fill("写了一半")
        assert guest.post("room/lock", code=code, locked=True, size=2, revision=0)[0] == 200
        expect(page.locator(".seats .locked")).to_have_count(1)
        expect(page.locator(".chat input")).to_have_value("写了一半")
        page.locator(".chat input").press("Enter")
        expect(page.locator(".lines .own")).to_have_text("Host写了一半")
        expect(page.locator(".chat input")).to_have_value("")
        shot("room")

        # From another page, the button leads back to the room.
        for name, title in (("我的数据", "Host"), ("赛事统计", "赛事统计")):
            page.get_by_role("link", name=name).click()
            expect(page.get_by_role("heading", name=title, exact=True)).to_be_visible()
        page.get_by_role("link", name="积分榜", exact=True).click()
        expect(page.locator(".ticket")).to_have_count(0)
        launch("等所有人确认后，就会开始选文明。")
        expect(page.locator(".ticket .code")).to_have_text(code)
        page.get_by_role("link", name="对战大厅").click()
        expect(page.get_by_role("heading", name="当前房间")).to_be_visible()
        page.locator(".pill").click()
        page.get_by_role("button", name="确认参赛").click()
        told(dict(name="Host", room=code, state="draft"))
        launch("所有人锁定文明后，就可以启动游戏。")
        page.locator(".own .civ").first.click()
        page.locator(".own button.primary").click()
        pool = next(m["pool"] for m in guest.get("room?code=" + code)[1]["members"] if m["name"] == "Guest")
        assert guest.post("room/civ", code=code, civ=pool[0])[0] == 200
        told(dict(name="Host", room=code, state="ready"))

        # Now both buttons hand the launcher a code that works once.
        play = Play(store)
        for press in (lambda: page.evaluate("toPage({launch:true})"), lambda: page.get_by_role("button", name="打开游戏").click()):
            page.evaluate("fromPage()")
            press()
            made = told("join")["join"]
            assert play.follow(play.redeem("here", made), False)["room"] == code
            assert page.url.startswith(home)
        shot("ready")

        page.evaluate("toPage({language:'en'})")
        expect(page.get_by_role("button", name="Open the game")).to_be_visible()
        text = page.locator("body").inner_text().replace("马上来", "").replace("写了一半", "")
        assert not re.search("[\u4e00-\u9fff]", text), text
        shot("ready-en")
        page.evaluate("toPage({language:'zh'})")
        expect(page.get_by_role("button", name="打开游戏")).to_be_visible()
        page.set_viewport_size(dict(width=760, height=700))
        shot("narrow")

        # An ended session is reported, so the launcher's button never acts for the old name.
        with store.write() as db:
            db.execute("DELETE FROM sessions")
        told(dict(name=None, room=None, state=None))
        launch("请先登录，再启动游戏。")
        assert not problems, problems

        # An ordinary browser has no bridge and keeps the page's own title and language button.
        plain = browser.new_page()
        plain.goto(home)
        expect(plain.locator(".brand")).to_be_visible()
        expect(plain.get_by_role("button", name="English")).to_be_visible()
        assert "embedded" not in (plain.locator("html").get_attribute("class") or "")
        site.shutdown()
        site.server_close()
    print("Launcher page passed: reports, sign-in, room, chat, launch at every step, one-time codes, language and an ended session.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--browser", help="Path to a Chromium executable")
    parser.add_argument("--shots", type=Path, help="Folder for screenshots")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.browser)
        run(browser, args.shots)
        browser.close()
