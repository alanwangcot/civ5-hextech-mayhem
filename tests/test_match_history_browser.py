# Copyright (c) 2027 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the finished match report in the real site layout with a recorded duel on loopback."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import zlib

from playwright.sync_api import expect, sync_playwright

WEB = Path(__file__).resolve().parents[1] / "server/web"
sys.path.insert(0, str(WEB))
from pages import Attachment, load, Page, serve
import stats


def duel(folder):
    events = []
    for i in range(13):
        players = [dict(id=n, cities=[dict(id=2, name="Rome", population=4 + i, capital=True, production=7,
                                              kind="unit", item=3, surplus=1, cost=20, progress=i)] if i else [],
                        units=[dict(type=3, hp=70, maxHp=100, value=40)], techs=[1], science=i * (n + 1),
                        militaryProduction=n + 1, otherProduction=3, ruins=n, research=3, researchCost=98, researchProgress=i,
                        gold=5, gpt=n, faith=4, fpt=2) for n in range(2)]
        if not i:
            events.append(dict(turn=i, initial=True, players=players))
        events.append(dict(turn=i, player=0, event="gold", kind="upgrade", amount=50, city=-1, item=3))
        events.append(dict(turn=i, initial=False, players=players))
    events += [dict(turn=13, event="damage", player=0, target=1, kill=True, fullValue=40, damage=55),
               dict(turn=13, event="deficit", player=0, unit=3, fullValue=10)]
    (folder / stats.LEDGER).write_text("".join(json.dumps(row) + "\n" for row in events))
    (folder / stats.WORLD).write_text(json.dumps(dict(turn=13, players=[dict(id=n, minor=False, augments=[77]) for n in range(2)])))
    history = stats.History()
    summary = stats.summary(folder, history=history)
    report = json.loads(zlib.decompress(history.pack()))
    report["players"] = {"0": "u1", "1": "u2"}
    summary["players"] = {report["players"][i]: seat for i, seat in summary.pop("seats").items()}
    return dict(id="m1", time="2026-12-20T12:00", turn=13, winner=0, reason="concede", numbers=summary,
                report=report, cards={"77": [1, "测试", "Test pick"]}, effects={"77": ["测试效果", "Test effect"]}, duration=840,
                sides=[[dict(id="u1", name="Ada", civ="ROME")], [dict(id="u2", name="Max", civ="CHINA")]])


def fixture(match):
    pending = None

    class HistorySite(Page):
        files = load(WEB / "static")
        for code, name in (("en", "Test army"), ("zh", "测试部队")):
            files[f"/live/names-{code}.json"] = ("application/json", json.dumps(dict(names={"unit": {"3": name}})).encode())

        def get(self, path):
            if path == "save":
                return Attachment("Test.Civ5Save", b"CIV5 fixture")
            return {"civs": {}, "me": dict(id=1, name="Ada"), "match": match}[path]

        def post(self, path, body):
            nonlocal pending
            assert path == "save" and body["id"] == "m1"
            if "turn" in body:
                if not body.get("check"):
                    pending = dict(turn=body["turn"], state="queued")
                    return pending
                assert pending and pending["turn"] == body["turn"]
                pending = None
                return dict(state="ready")
            return dict(first=0, last=13, checkpoint=10, replay=True, build="1.0.25-abcdef123456-mp-probe", export=pending)

    return serve(HistorySite, 0)


def check(browser, port, shots):
    for width, language in ((390, "zh"), (1360, "en")):
        page = browser.new_page(viewport=dict(width=width, height=905))
        page.set_default_timeout(3500)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.add_init_script(f"localStorage.setItem('language','{language}')")
        page.goto(f"http://127.0.0.1:{port}/#/match/m1")
        tab = lambda name: page.locator(f"[data-report={name}]")
        panel = page.locator(".match-report")
        fits = lambda: page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        expect(tab("overview")).to_be_visible()
        expect(panel).to_contain_text("4.00×")
        saves = page.locator(".match-exports")
        link = saves.locator("a[download]")
        expect(link).to_have_attribute("href", "/api/save?id=m1&turn=0")
        expect(saves).to_contain_text("Beta 1.0.25")
        expect(saves.locator('a[href^="chm:"]')).to_have_attribute("href", "chm://package/1.0.25-abcdef123456-mp-probe")
        expect(saves.locator("button")).to_be_hidden()
        saves.locator("select").select_option("select")
        expect(link).to_be_hidden()
        saves.locator("input").fill("7")
        assert fits()
        with page.expect_response(lambda res: res.url.endswith("/api/save")):
            saves.locator("button").click()
        page.reload()
        expect(saves.locator("input")).to_have_value("7")
        expect(link).to_have_attribute("href", "/api/save?id=m1&turn=7")
        with page.expect_download() as event:
            link.click()
        assert event.value.suggested_filename == "Test.Civ5Save"
        assert event.value.path().read_bytes() == b"CIV5 fixture"
        assert fits()
        tab("production").click()
        expect(panel).to_contain_text("25%")
        if shots:
            page.screenshot(path=shots / f"production-{width}.png", full_page=True)
        panel.locator(".report-filter select").select_option("u1")
        expect(panel.locator("progress")).to_have_count(1)
        tab("economy").click()
        expect(panel).to_contain_text("650")
        panel.locator("[data-period='10']").click()
        expect(panel).to_contain_text("450")  # Turns 4 through 13, and no upgrade on the open turn.
        tab("combat").click()
        expect(panel).to_contain_text("4.00×")
        expect(panel).to_contain_text("55 / 0")
        panel.locator("input[type=range]").fill("0")
        expect(panel).not_to_contain_text("4.00×")
        tab("empire").click()
        expect(panel).to_contain_text("测试部队" if language == "zh" else "Test army")
        assert fits()
        panel.locator("input[type=range]").fill("8")
        expect(panel).to_contain_text("Rome")
        tab("graphs").click()
        panel.locator(".report-filter select").select_option("")
        panel.locator(".report-section select").select_option("share")
        expect(panel.locator(".report-plot>svg path")).to_have_count(2)
        expect(panel.locator(".report-legend")).to_contain_text("25%")
        if shots:
            page.screenshot(path=shots / f"graphs-{width}.png", full_page=True)
        assert fits()
        tab("augments").click()
        expect(panel).to_contain_text("测试" if language == "zh" else "Test pick")
        panel.locator("summary").first.click()
        expect(panel.locator("details[open]")).to_contain_text("测试效果" if language == "zh" else "Test effect")
        assert fits()
        assert not errors, errors
        page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser")
    parser.add_argument("--shots", type=Path)
    args = parser.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as temp, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.browser)
        with fixture(duel(Path(temp))) as site:
            Thread(target=site.serve_forever, daemon=True).start()
            try:
                check(browser, site.server_port, args.shots)
            finally:
                site.shutdown()
        browser.close()
    print("Match history passed on phone and desktop in Chinese and English.")
