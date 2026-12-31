# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Set up a custom room in real browser pages, on a computer and on a phone. Requires Playwright."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from test_match_site import Browser, accounts, site_server
import records
from store import Store

PHONE, COMPUTER = dict(width=390, height=844), dict(width=1280, height=860)


def run(browser, shots, art):
    with TemporaryDirectory() as folder:
        store = Store(Path(folder) / "site.sqlite3")
        site = site_server.build(store.path, 0, art=art)
        Thread(target=site.serve_forever, daemon=True).start()
        problems = []

        def player(name, size):
            account = Browser(site.server_port)
            invite, = accounts.create_invites(store, 1, "")
            assert account.post("register", invite=invite, name=name, password="harbour-Lantern")[0] == 200
            context = browser.new_context(viewport=size, locale="en-GB")
            context.set_default_timeout(6000)
            context.add_cookies([dict(name="chm", value=account.jar["chm"], domain="127.0.0.1", path="/")])
            tab = context.new_page()
            tab.on("console", lambda m: m.type == "error" and "status of" not in m.text and problems.append(m.text))
            tab.on("pageerror", lambda e: problems.append(str(e)))
            tab.goto(f"http://127.0.0.1:{site.server_port}/")
            return tab

        def shot(tab, name, full=True):
            words = tab.locator("body").inner_text()
            assert not re.search("false|null|undefined|NaN|TXT_KEY", words), words
            wide = tab.evaluate("[...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > innerWidth + 1)"
                                ".map(e => e.tagName + '.' + e.className + ' ' + e.textContent.slice(0, 30))")
            assert tab.evaluate("document.documentElement.scrollWidth <= innerWidth"), (name, wide)
            if shots:
                tab.wait_for_timeout(300)
                tab.screenshot(path=shots / f"{name}.png", full_page=full)

        a, b = player("海克斯队长", COMPUTER), player("Bella", PHONE)
        a.get_by_role("button", name="自定义房间").click()
        shot(a, "custom-create")
        a.get_by_role("button", name="创建房间").click()
        code = a.locator(".ticket .code").inner_text()
        expect(b.get_by_text("自定义 · ")).to_be_visible(timeout=8000)
        b.locator(".entry button").click()
        expect(b.get_by_role("heading", name="对局设置")).to_be_visible()
        assert b.get_by_role("button", name="修改").count() == 0
        shot(b, "custom-room-phone")

        # The same room can play the original game. Everyone confirms again after a change.
        b.get_by_role("button", name="确认参赛").click()
        expect(a.locator(".seats .locked")).to_have_count(1)
        a.locator("[data-key=mod-bnw]").click()
        for tab in (a, b):
            expect(tab.locator(".chosen")).to_contain_text("原版美丽新世界")
            expect(tab.locator(".seats .locked")).to_have_count(0)
        assert b.locator("[data-key=mod-bnw]").count() == 0, "Only the creator chooses"
        shot(a, "custom-plain")
        a.locator("[data-key=mod-chm]").click()
        expect(b.locator(".chosen")).not_to_contain_text("原版美丽新世界")

        # A lock-in is only for the settings on this player's screen.
        b.get_by_role("button", name="确认参赛").click()
        expect(a.locator(".seats .locked")).to_have_count(1)
        a.locator("[data-key=edit-settings]").click()
        form = a.locator("dialog")
        form.get_by_label("地图", exact=True).select_option(label="群岛")
        form.get_by_label("海平面", exact=True).select_option(label="低")
        form.get_by_label("地图大小", exact=True).select_option(label="极小")
        form.get_by_label("速度", exact=True).select_option(label="马拉松")
        expect(form.get_by_label("回合计时", exact=True)).to_have_value("120")
        form.get_by_label("回合计时", exact=True).select_option(label="不限时")
        form.get_by_label("城邦", exact=True).select_option(label="3 个")
        form.get_by_label("蛮族", exact=True).select_option(label="蛮族之怒")
        # The Diplomatic Victory needs the World Congress, which starts switched off.
        congress, diplomatic = (form.locator(f"[data-key={key}]") for key in ("GAMEOPTION_NO_LEAGUES", "VICTORY_DIPLOMATIC"))
        expect(congress).to_be_checked()
        expect(diplomatic).to_have_count(0)
        congress.click()
        expect(congress).not_to_be_checked()
        if not diplomatic.is_checked(): diplomatic.click()
        expect(diplomatic).to_be_checked()
        diplomatic.click()
        expect(diplomatic).not_to_be_checked()
        form.get_by_label("孤城死斗").check()
        form.get_by_label("回合上限").fill("5000")
        shot(a, "custom-form", False)
        form.get_by_role("button", name="保存").click()
        expect(form.get_by_role("alert")).to_have_text("回合上限需要在 20 到 1500 之间。")
        form.get_by_label("回合上限").fill("200")
        form.get_by_role("button", name="保存").click()
        expect(form).to_have_count(0)
        for tab in (a, b):
            sheet = tab.locator(".chosen")
            for words in ("群岛", "低", "极小", "马拉松", "不限时", "3 个", "蛮族之怒", "200 回合", "孤城死斗", "天神"):
                expect(sheet).to_contain_text(words)
            expect(tab.locator(".seats .locked")).to_have_count(0)
        assert "外交" not in b.locator(".chosen").inner_text()
        shot(a, "custom-room")

        a.locator("[data-key=save-settings]").click()
        a.get_by_label("方案名称").fill("群岛慢速")
        shot(a, "custom-save", False)
        a.locator("dialog").get_by_role("button", name="保存").click()
        expect(a.get_by_text("方案已保存。")).to_be_visible()

        a.locator("[data-key=edit-draft]").click()
        form.get_by_role("button", name="全部恢复").click()
        form.locator("[data-key=ban-ROME]").click()
        shot(a, "custom-bans", False)
        form.get_by_role("button", name="自由选择").click()
        form.get_by_role("button", name="保存").click()
        expect(b.locator(".bans > span")).to_have_count(1)
        a.set_viewport_size(PHONE)
        a.locator("[data-key=edit-settings]").click()
        shot(a, "custom-form-phone", False)
        form.get_by_role("button", name="取消").click()
        a.locator("[data-key=edit-draft]").click()
        shot(a, "custom-bans-phone", False)
        form.get_by_role("button", name="取消").click()
        a.locator("[data-key=load-settings]").click()
        expect(form.get_by_text("群岛慢速")).to_be_visible()
        shot(a, "custom-load-phone", False)
        form.get_by_role("button", name="载入").click()
        expect(form).to_have_count(0)
        a.set_viewport_size(COMPUTER)

        for tab in (a, b):
            tab.get_by_role("button", name="确认参赛").click()
        for tab in (a, b):
            expect(tab.locator(".own .civ")).to_have_count(42)
        assert a.get_by_role("button", name="交换文明池").count() == 0
        shot(b, "free-pick-phone")
        a.locator(".own .civ").first.click()
        a.locator(".own button.primary").click()
        expect(b.locator(".own .civ")).to_have_count(41)
        shot(a, "free-pick")
        b.locator(".own .civ").first.click()
        b.locator(".own button.primary").click()
        for tab in (a, b):
            expect(tab.get_by_text("文明已全部锁定")).to_be_visible()
        a.get_by_role("button", name="English").click()
        expect(a.locator(".chosen")).to_contain_text("Archipelago")
        text = a.locator("body").inner_text().replace("海克斯队长", "").replace("中文", "")
        assert not re.search("[\u4e00-\u9fff]", text), text
        shot(a, "custom-ready-en")
        a.get_by_role("button", name="中文").click()

        # The match ends. Its room leads to its own page, and no score changes.
        with store.write() as db:
            room = db.execute("SELECT id FROM rooms WHERE state='ready'").fetchone()["id"]
            people = db.execute("SELECT user, civ FROM members WHERE room=? ORDER BY user", (room,)).fetchall()
            match = db.execute("INSERT INTO matches (room,map,state,created,ended,result) VALUES (?,1,'over',0,1798459200,?)",
                               (room, json.dumps(dict(reason="concede", turn=128, sides=[[0], [1]], winner=0)))).lastrowid
            db.executemany("INSERT INTO seats (match,seat,user,civ) VALUES (?,?,?,?)",
                           [(match, i, p["user"], p["civ"]) for i, p in enumerate(people)])
            seat = dict(dict.fromkeys(("cities", "population", "techs", "science", "units", "army", "military", "other",
                                       "upgradeGold", "ruins", *records.ADDED), 3), against={}, augments=[1, 5])
            db.execute("INSERT INTO match_stats VALUES (?,?)",
                       (match, json.dumps(dict(turn=127, whole=True, seats={"0": seat, "1": dict(seat, destroyed=60)}))))
            db.execute("UPDATE rooms SET state='over' WHERE id=?", (room,))
        expect(a.get_by_role("link", name="对局数据")).to_be_visible(timeout=8000)
        shot(a, "custom-over")
        a.get_by_role("link", name="对局数据").click()
        expect(a.locator("h1")).to_have_text("1v1")
        expect(a.locator(".tag")).to_have_text("自定义")
        expect(a.get_by_text("自定义对局不计入积分和统计。")).to_be_visible()
        assert a.locator(".game .after").count() == 0
        shot(a, "custom-match")
        a.set_viewport_size(PHONE)
        shot(a, "custom-match-phone")
        a.set_viewport_size(COMPUTER)
        a.goto(f"http://127.0.0.1:{site.server_port}/#/scores")
        expect(a.locator(".empty").first).to_be_visible()
        assert a.locator(".game").count() == 0
        assert not problems, problems
        site.shutdown()
        site.server_close()
    print("Custom room pages passed: creation, settings, bans, presets, free pick, English and phone layout.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--browser", help="Path to a Chromium executable")
    parser.add_argument("--shots", type=Path, help="Folder for screenshots")
    parser.add_argument("--art", type=Path, help="Folder from build_art.py")
    args = parser.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    expect.set_options(timeout=5000)
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(executable_path=args.browser)
        run(chromium, args.shots, args.art)
        chromium.close()
