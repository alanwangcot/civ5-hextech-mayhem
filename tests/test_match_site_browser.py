# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Walk two players through sign-up, a room and a draft in real browser pages. Requires Playwright."""
from argparse import ArgumentParser
from datetime import datetime, timedelta
import time
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from test_live_view import World
from test_match_site import Browser, accounts, panel_server, site_server
import records
from store import Store


def manage(admin, store, code, shots, matches):
    """The administrator's settings, orders and score changes. A database row stands in for the running match."""
    def shot(name):
        if shots:
            admin.wait_for_timeout(250)
            admin.screenshot(path=shots / f"{name}.png", full_page=True)

    def read(sql, *values):
        with store.read() as db:
            return db.execute(sql, values).fetchall()

    def orders():
        return [(r["kind"], json.loads(r["data"])) for r in read("SELECT * FROM controls ORDER BY id")]

    def status(**values):
        with store.write() as db:
            db.execute("UPDATE matches SET status=?", (json.dumps(dict(
                dict(turn=12, seats=[0, 1], paused=False, sides=[[0], [1]], over=None, regents=[0, 0], barred=[], controlled=0), **values)),))

    row, form = admin.locator(".room"), admin.locator("dialog")
    # Before the map, everything can change.
    row.get_by_role("button", name="对局设置", exact=True).click()
    form.locator("[data-key=map]").select_option("Pangaea")
    form.locator("[data-key=difficulty]").select_option("HANDICAP_KING")
    shot("panel-settings")
    form.get_by_role("button", name="保存").click()
    expect(form).to_have_count(0)
    row.get_by_text("全部设置").click()
    expect(row.locator(".chosen")).to_contain_text("盘古大陆")
    row.get_by_role("button", name="选文明方式").click()
    form.get_by_role("button", name="自由选择").click()
    shot("panel-draft")
    form.get_by_role("button", name="保存").click()
    expect(form).to_have_count(0)
    row.locator("[data-key^=size]").select_option("4")
    expect(row.locator("b").first).to_have_text("2v2")
    row.locator("[data-key^=size]").select_option("2")
    expect(row.locator("b").first).to_have_text("1v1")

    # During a match the timer changes at once and the settings wait for the next map.
    with store.write() as db:
        room = db.execute("SELECT * FROM rooms WHERE code=?", (code,)).fetchone()
        db.execute("UPDATE rooms SET state='playing' WHERE id=?", (room["id"],))
        match = db.execute("INSERT INTO matches (room,map,state,created) VALUES (?,1,'open',0)", (room["id"],)).lastrowid
        people = [r["user"] for r in db.execute("SELECT user FROM members WHERE room=? ORDER BY joined", (room["id"],))]
        db.executemany("INSERT INTO seats (match,seat,user,civ) VALUES (?,?,?,?)", [(match, i, user, civ) for i, (user, civ) in enumerate(zip(people, ("ROME", "CHINA")))])
        db.executemany("UPDATE members SET civ=? WHERE room=? AND user=?", [(civ, room["id"], user) for user, civ in zip(people, ("ROME", "CHINA"))])
    status()
    expect(row.get_by_text("第 12 回合")).to_be_visible()
    expect(row.get_by_text("回合计时立即生效。对局设置只用于下一张地图")).to_be_visible()
    expect(row.get_by_text("下一张地图的设置已修改")).to_have_count(0)
    row.get_by_role("button", name="下一张地图的设置").click()
    expect(form.get_by_text("这些设置只用于下一张地图")).to_be_visible()
    form.locator("[data-key=map]").select_option("Highlands")
    form.get_by_role("button", name="保存").click()
    expect(row.get_by_text("下一张地图的设置已修改")).to_be_visible()
    # The browser then asks whether to open the launcher, which would cover this page.
    other = admin.context.new_page()
    other.goto(admin.url)
    with other.expect_request("chm://join/*") as opened:
        other.locator(".room", has_text=code).get_by_role("button", name="进入游戏观战").click()
    assert re.fullmatch("chm://join/[0-9A-Z]{10}", opened.value.url), opened.value.url
    other.close()
    row.locator("[data-key^=timer]").select_option("90")
    expect(row.locator(".orders li")).to_have_count(1)
    row.get_by_role("button", name="暂停", exact=True).click()
    expect(row.locator(".orders li")).to_have_count(2)
    status(paused=True, controlled=2)
    row.get_by_role("button", name="继续对局").click()
    row.get_by_role("button", name="电脑接管").last.click()
    form.get_by_role("button", name="确定").click()
    expect(row.locator(".orders li")).to_have_count(4)
    status(controlled=3, barred=[1], seats=[0], regents=[0, 1])
    expect(row.get_by_text("电脑接管", exact=False).nth(1)).to_be_visible()
    shot("panel-match")
    row.get_by_role("button", name="恢复席位").click()
    expect(row.locator(".orders li")).to_have_count(5)
    status(controlled=5)
    # Augments, in a match that allows it.
    expect(row.get_by_role("button", name="修改海克斯…")).to_have_count(0)
    status(controlled=5, tools=True, refused=[], turn=45)
    # The server's game reports what everyone holds.
    world = World(matches / str(match) / "live")
    held = [[121], [753, 85]]
    world.frame(initial=True, players=[dict(p, augments=held[p["id"]]) for p in world.players() if p["id"] < 2])
    row.get_by_role("button", name="修改海克斯…").click()
    expect(form.get_by_role("button", name=re.compile("移除 .* 的 S60 护林员"))).to_have_count(1)
    expect(form.get_by_label("效果")).to_have_value("4")
    form.get_by_label("玩家").select_option("1")
    form.get_by_label("查找海克斯").fill("g16")
    expected = sum(len(card) == 4 and card[3].startswith("G16") for card in records.CARDS.values())
    expect(form.get_by_label("海克斯", exact=True).locator("option")).to_have_count(expected)
    form.get_by_label("查找海克斯").fill("一铲")
    expect(form.get_by_label("海克斯", exact=True)).to_have_value("753")
    shot("panel-augments")
    form.get_by_role("button", name="加入", exact=True).click()
    expect(form.locator(".orders li")).to_have_count(1)
    form.get_by_role("button", name=re.compile("移除 .* 的 S60 护林员")).click()
    form.last.get_by_role("button", name="确定").click()
    expect(form.locator(".orders li")).to_have_count(2)
    status(controlled=7, tools=True, refused=[7], turn=45)
    expect(form.locator(".orders li").first).to_contain_text("游戏没有接受")
    expect(form.locator(".orders li").last).to_contain_text("已执行")
    shot("panel-augments-done")
    form.get_by_role("button", name="关闭").click()
    expect(form).to_have_count(0)
    row.get_by_role("button", name="重开").click()
    expect(form.get_by_text("修改后的设置")).to_be_visible()
    form.get_by_role("button", name="取消").click()
    row.get_by_role("button", name="判定胜负 / 结束对局…").click()
    # The result has no default.
    expect(form.get_by_role("button", name="结束对局")).to_be_disabled()
    form.get_by_role("radio").first.click()
    shot("panel-end")
    form.get_by_role("button", name="结束对局").click()
    # The list shows the last six.
    expect(row.locator(".orders li").first).to_contain_text("结束，")
    assert orders() == [("timer", dict(seconds=90)), ("pause", {}), ("unpause", {}), ("computer", dict(seat=1)), ("restore", dict(seat=1)),
                        ("augment", dict(seat=1, card=753, power=4)), ("augment", dict(seat=0, card=121, power=0)), ("end", dict(winner=0))], orders()
    with store.write() as db:
        for table in ("controls", "seats", "matches"):
            db.execute(f"DELETE FROM {table}")
        db.execute("UPDATE rooms SET state='open' WHERE code=?", (code,))

    # The tournament's own settings, for one size.
    admin.locator("summary").filter(has_text="2v2").click()
    admin.locator("[data-key=house4]").click()
    form.locator("[data-key=map]").select_option("Oval")
    form.get_by_role("button", name="保存").click()
    expect(admin.locator("summary").filter(has_text="2v2")).to_contain_text("椭圆")
    expect(admin.locator("summary").filter(has_text="1v1")).not_to_contain_text("椭圆")

    # A score change, its undo and the change once more.
    scores = admin.locator("section").filter(has=admin.get_by_role("heading", name="积分", exact=True))
    scores.get_by_label("玩家").select_option(index=1)
    scores.get_by_label("加减分数").fill("-25.5")
    scores.get_by_label("原因").fill("迟到")
    scores.get_by_role("button", name="调整", exact=True).click()
    expect(scores.get_by_text("−25.5")).to_be_visible()
    expect(scores.get_by_label("玩家")).to_contain_text("974.5")
    scores.get_by_role("button", name="撤销").click()
    expect(scores.locator(".undone")).to_be_visible()
    expect(scores.get_by_label("玩家")).not_to_contain_text("974.5")
    scores.get_by_role("button", name="重新计入").click()
    expect(scores.locator(".undone")).to_have_count(0)
    shot("panel-scores")
    scores.get_by_role("button", name="撤销").click()
    expect(scores.locator(".undone")).to_be_visible()


def add_match(admin, shots):
    """A match played elsewhere is shown with everyone's new score first, then added and taken out again."""
    admin.get_by_role("button", name="补录一场对局").click()
    form = admin.locator("dialog")
    form.get_by_label("规模").select_option("2")
    expect(form.locator(".pick")).to_have_count(4)
    form.get_by_label("规模").select_option("1")
    expect(form.locator(".pick")).to_have_count(2)
    form.get_by_label("胜方玩家").select_option(label="Bella")
    form.get_by_label("胜方文明").select_option("ROME")
    form.get_by_label("负方玩家").select_option(label="Bella")
    form.get_by_role("button", name="查看变化").click()
    expect(form.get_by_role("alert")).to_have_text("同一名玩家选了两次。")
    form.get_by_label("负方玩家").select_option(label="海克斯队长")
    form.get_by_role("button", name="查看变化").click()
    expect(form.locator("tbody tr").filter(has_text="Bella")).to_contain_text("1010.0")
    expect(form).not_to_contain_text("false")
    if shots:
        admin.screenshot(path=shots / "panel-add-match.png")
    # Any change asks for another look before it can be added.
    form.get_by_label("负方文明").select_option("CHINA")
    expect(form.locator("tbody tr")).to_have_count(0)
    form.get_by_role("button", name="查看变化").click()
    form.get_by_role("button", name="确认添加").click()
    expect(form).to_have_count(0)
    admin.locator("summary").filter(has_text="对局，最近 1 场").click()
    row = admin.get_by_role("row").filter(has_text="补录").filter(has_text="Bella")
    expect(row).to_contain_text("海克斯队长")
    row.get_by_role("button", name="不计分").click()
    expect(row.get_by_role("button", name="恢复计分")).to_be_visible()


def run(browser, shots, art):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        store = Store(root / "site.sqlite3")
        site = site_server.build(store.path, 0, art=art)
        # Traffic of 40 days, most of it downloads. A busy day costs a few yuan.
        today = datetime.now(panel_server.CHINA).date()
        counted = {str(today - timedelta(days=n)): dict(game=(n % 5) * 2 * 10 ** 8, download=(1 + n * 7 % 11) * 10 ** 8, workflow=(n % 3) * 9 * 10 ** 7,
                                                        site=3 * 10 ** 7, other=10 ** 7) for n in range(40)}
        counts = root / "traffic.json"
        counts.write_text(json.dumps(dict(since=time.time() - 40 * 86400, updated=time.time() - 60, days=counted)))
        panel = panel_server.build(store.path, root, 0, traffic=counts, matches=root / "matches")
        for server in (site, panel):
            Thread(target=server.serve_forever, daemon=True).start()
        problems = []

        def page(**options):
            context = browser.new_context(viewport=dict(width=1280, height=860), locale="en-GB", **options)
            context.set_default_timeout(6000)
            tab = context.new_page()
            tab.on("console", lambda m: m.type == "error" and "status of" not in m.text and problems.append(m.text))
            tab.on("pageerror", lambda e: problems.append(str(e)))
            return tab

        def shot(tab, name):
            if shots:
                tab.wait_for_timeout(250)
                tab.screenshot(path=shots / f"{name}.png", full_page=True)

        def join(name):
            tab = page()
            tab.goto(f"http://127.0.0.1:{site.server_port}/")
            tab.get_by_role("button", name="注册").first.click()
            tab.get_by_label("邀请码").fill(accounts.create_invites(store, 1, "")[0].lower())
            tab.get_by_label("用户名").fill(name)
            tab.get_by_label("密码").fill("12345678")
            tab.locator("form button").click()
            expect(tab.get_by_role("alert")).to_have_text("这个密码太容易猜到，请换一个。")
            tab.get_by_label("密码").fill("harbour-Lantern")
            shot(tab, "register")
            # The launcher's window is low. None of these pages may scroll in it.
            low = page()
            low.add_init_script("window.chrome = {webview:{postMessage() {}, addEventListener() {}}}")
            for size in (dict(width=984, height=467), dict(width=1280, height=656)):
                low.set_viewport_size(size)
                low.goto(f"http://127.0.0.1:{site.server_port}/")
                for i in range(3):
                    low.locator(".tabs button").nth(i).click()
                    low.locator(".error").evaluate("e => { e.textContent = '用户名或重置码不正确，或重置码已过期。'; }")
                    assert low.evaluate("document.documentElement.scrollHeight <= innerHeight"), (size, i)
            low.close()
            tab.locator("form button").click()
            expect(tab.get_by_role("heading", name="当前房间")).to_be_visible()
            return tab

        # Simplified Chinese is the default even in an English browser.
        a, b = join("海克斯队长"), join("Bella")
        assert a.evaluate("document.documentElement.lang") == "zh-CN"
        # Both names change from the menu. The bar shows the new one at once.
        a.locator(".menu summary").click()
        a.get_by_role("button", name="修改显示名字").click()
        expect(a.get_by_label("显示名字")).to_have_value("海克斯队长")
        a.get_by_label("显示名字").fill("bella")
        shot(a, "change-name")
        a.locator("dialog").get_by_role("button", name="保存").click()
        expect(a.locator("dialog").get_by_role("alert")).to_have_text("这个名字已被使用。")
        a.get_by_label("显示名字").fill("新队长")
        a.locator("dialog").get_by_role("button", name="保存").click()
        expect(a.locator("dialog")).to_have_count(0)
        expect(a.locator(".menu summary")).to_have_text("新队长")
        a.locator(".menu summary").click()
        a.get_by_role("button", name="修改用户名").click()
        expect(a.get_by_label("用户名")).to_have_value("海克斯队长")
        a.get_by_label("用户名").fill("captain")
        a.get_by_label("当前密码").fill("harbour-Lantern")
        shot(a, "change-username")
        a.locator("dialog").get_by_role("button", name="保存").click()
        expect(a.get_by_text("用户名已修改")).to_be_visible()
        a.get_by_role("button", name="2v2").click()
        a.get_by_role("button", name="创建房间").click()
        code = a.locator(".ticket .code").inner_text()
        expect(b.get_by_text(code)).to_be_visible(timeout=8000)
        shot(b, "lobby")
        b.get_by_label("房间码").fill(code.lower())
        b.locator("form button").click()
        expect(b.get_by_role("button", name="确认参赛")).to_be_visible()
        b.get_by_role("button", name="确认参赛").click()
        expect(a.get_by_text("还差 2 人")).to_be_visible()
        # Every setting shows, but only its creator's timer switch works. A switch asks for everyone's agreement again.
        for tab in (a, b):
            for words in ("高地", "战略平衡", "山脊", "稠密", "海洋", "天神", "快速", "无城邦", "移除蛮族", "赶尽杀绝"):
                expect(tab.locator(".fixed .chosen")).to_contain_text(words)
            assert tab.get_by_role("button", name="修改").count() + tab.get_by_role("button", name="存为方案").count() == 0
            expect(tab.locator(".timer")).to_contain_text("自动")
        assert b.get_by_role("switch").count() == 0
        shot(b, "room-guest")
        a.get_by_role("switch", name="回合计时").click()
        for tab in (a, b):
            expect(tab.locator(".timer")).to_contain_text("不限时")
            expect(tab.locator(".seats .locked")).to_have_count(0)
        shot(a, "room")
        a.set_viewport_size(dict(width=390, height=844))
        shot(a, "room-phone")
        a.set_viewport_size(dict(width=1280, height=860))
        a.get_by_role("switch", name="回合计时").click()
        expect(b.locator(".timer")).to_contain_text("自动")
        a.get_by_role("button", name="1v1").click()
        expect(b.locator(".big")).to_have_text("1v1")
        a.get_by_role("button", name="确认参赛").click()
        b.get_by_role("button", name="确认参赛").click()
        for tab in (a, b):
            expect(tab.get_by_role("heading", name="我的文明池")).to_be_visible()
            expect(tab.locator(".own .civ")).to_have_count(5)
            expect(tab.locator(".pool .civ")).to_have_count(10)
        assert "●" in a.title()

        mine = a.locator(".own .civ").all_inner_texts()
        a.get_by_role("button", name="交换文明池").click()
        expect(b.get_by_text("想和你交换整个文明池")).to_be_visible()
        shot(b, "offer")
        b.get_by_role("button", name="同意交换").click()
        traded = [re.compile(re.escape(x.split()[-1])) for x in mine]
        expect(b.locator(".own .civ")).to_have_text(traded)
        expect(a.locator(".pool:not(.own) .civ")).to_have_text(traded)
        a.locator(".own .civ").nth(2).click()
        a.wait_for_timeout(1800)  # A refresh must not drop the selection.
        assert not re.search("false|null|undefined", a.locator("body").inner_text())
        shot(a, "choosing")
        a.locator(".own button.primary").click()
        expect(a.locator(".own .taken")).to_have_count(1)
        b.locator(".own .civ").first.click()
        b.locator(".own button.primary").click()
        for tab in (a, b):
            expect(tab.get_by_text("文明已全部锁定")).to_be_visible()
        shot(a, "ready")
        a.get_by_role("button", name="English").click()
        expect(a.get_by_text("Every civilization is locked")).to_be_visible()
        assert a.evaluate("document.documentElement.lang") == "en"
        assert not re.search("[\u4e00-\u9fff]", a.locator("body").inner_text().replace("新队长", "").replace("中文", ""))
        shot(a, "ready-en")

        # The administrator's page opens from the one-time link and sees the same room.
        admin = page()
        admin.goto(panel_server.ticket(root, panel.server_port))
        expect(admin.get_by_text(code)).to_be_visible()
        assert "#" not in admin.url
        admin.get_by_role("button", name="生成邀请码").click()
        expect(admin.locator(".fresh .code")).to_have_count(5)
        shot(admin, "panel")
        person = admin.get_by_role("row").filter(has_text="captain")
        person.get_by_role("button", name="改名").click()
        admin.get_by_label("用户名").fill("Bella")
        admin.locator("dialog").get_by_role("button", name="保存").click()
        expect(admin.locator("dialog").get_by_role("alert")).to_have_text("这个名字已被使用。")
        admin.get_by_label("显示名字").fill("海克斯队长")
        admin.get_by_label("用户名").fill("captain7")
        shot(admin, "panel-names")
        admin.locator("dialog").get_by_role("button", name="保存").click()
        expect(admin.get_by_role("row").filter(has_text="captain7")).to_contain_text("海克斯队长")
        costs = admin.locator("section.traffic")
        month = sum(sum(day.values()) for name, day in counted.items() if name[:7] == str(today)[:7])
        expect(costs.locator(".cost strong")).to_have_text(f"¥{month * .8 / 10 ** 9:.2f}")
        expect(costs.locator(".day")).to_have_count(30)
        costs.locator(".day").last.hover()
        expect(costs.locator(".tip")).to_contain_text(f"¥{sum(counted[str(today)].values()) * .8 / 10 ** 9:.2f}")
        shot(admin, "panel-traffic")
        costs.locator(".day").first.focus()
        assert costs.locator(".tip").evaluate("e => e.getBoundingClientRect().left >= e.parentNode.getBoundingClientRect().left - 1")
        costs.locator("summary").click()
        expect(costs.locator("details tbody tr")).to_have_count(30)
        manage(admin, store, code, shots, root / "matches")
        add_match(admin, shots)
        admin.locator(".room").get_by_role("button", name="关闭房间").click()
        admin.get_by_role("button", name="确定").click()
        expect(admin.get_by_text("目前没有房间")).to_be_visible()
        # A page asks less often during a match, when its player is in Civ V.
        expect(b.get_by_role("heading", name="当前房间")).to_be_visible(timeout=20000)

        # A full 4v4 draft and a phone-sized screen.
        crowd = []
        for i in range(8):
            player = Browser(site.server_port)
            invite, = accounts.create_invites(store, 1, "")
            assert player.post("register", invite=invite, name=f"选手{i + 1}", password="harbour-Lantern")[0] == 200
            crowd.append(player)
        code = crowd[0].post("rooms", size=8)[1]["code"]
        for player in crowd:
            player.post("room/join", code=code)
        for player in crowd:
            assert player.post("room/lock", code=code, locked=True, size=8, revision=0)[0] == 200
        viewer = page()
        viewer.context.add_cookies([dict(name="chm", value=crowd[2].jar["chm"], domain="127.0.0.1", path="/")])
        viewer.goto(f"http://127.0.0.1:{site.server_port}/#/room/{code}")
        expect(viewer.locator(".pool .civ")).to_have_count(32)
        shot(viewer, "draft-4v4")
        viewer.set_viewport_size(dict(width=390, height=844))
        assert viewer.evaluate("document.documentElement.scrollWidth <= innerWidth")
        shot(viewer, "draft-phone")

        # A finished match on the same phone. Old records can hold any text as a name.
        trick = "<img src=x onerror=1>"
        records.bring_in(store, dict(players=[dict(id=n, name=n, host=False, removed=False) for n in (trick, "旧乙")], resets=[], matches=[
            dict(id="a/b", time="2026-12-28T19:00", winner="left", left=[trick], right=["旧乙"])]), True)
        seats = {str(i): dict(dict.fromkeys(("damage", "received", "kills", "lost", "gold", "faith", "cities", "population", "techs", "science",
                 "units", "army", "military", "other", "upgradeGold", "ruins"), 3), destroyed=d, losses=l, against={str(1 - i): [3, 3, d]},
                 augments=[1, 5]) for i, (d, l) in enumerate(((90, 40), (40, 90)))}
        with store.write() as db:
            room = db.execute("INSERT INTO rooms (code,owner,size,state,created) VALUES ('OVER22',3,2,'over',0)").lastrowid
            match = db.execute("INSERT INTO matches (room,map,state,created,ended,result) VALUES (?,1,'over',0,1798459200,?)",
                               (room, json.dumps(dict(reason="concede", turn=52, sides=[[1], [0]], winner=1)))).lastrowid
            db.executemany("INSERT INTO seats (match,seat,user,civ) VALUES (?,?,?,?)", [(match, 0, 3, "ROME"), (match, 1, 4, "CHINA")])
            db.execute("INSERT INTO match_stats VALUES (?,?)", (match, json.dumps(dict(turn=51, whole=True, seats=seats))))
        viewer.goto(f"http://127.0.0.1:{site.server_port}/#/scores")
        fits = lambda: viewer.evaluate("document.documentElement.scrollWidth <= innerWidth")
        expect(viewer.get_by_text(trick).first).to_be_visible()
        assert fits() and not viewer.locator("img[src=x]").count()
        shot(viewer, "scores-phone")
        viewer.locator(".game header a").first.click()
        expect(viewer.get_by_text("战损比 = 摧毁敌方产能 ÷ 己方损失产能")).to_be_visible()
        expect(viewer.get_by_text("2.25×")).to_be_visible()
        expect(viewer.get_by_text("帮我砍一刀").first).to_be_visible()
        assert fits()
        shot(viewer, "match-phone")
        viewer.locator(".sheet .person").first.click()
        expect(viewer.get_by_role("heading", name="最常选的海克斯")).to_be_visible()
        assert fits()
        # A score change and a match without a result, as the player sees them.
        with store.write() as db:
            room = db.execute("INSERT INTO rooms (code,owner,size,state,created) VALUES ('STOP22',3,2,'over',0)").lastrowid
            match = db.execute("INSERT INTO matches (room,map,state,created,ended,result) VALUES (?,1,'over',0,1798462800,?)",
                               (room, json.dumps(dict(reason="stopped", turn=9, sides=None, winner=None)))).lastrowid
            db.executemany("INSERT INTO seats (match,seat,user,civ) VALUES (?,?,?,?)", [(match, 0, 3, "ROME"), (match, 1, 4, "CHINA")])
            match = db.execute("INSERT INTO matches (room,map,state,created,ended,result) VALUES (?,2,'over',0,1798462860,?)",
                               (room, json.dumps(dict(reason="draw", turn=31, sides=[[0], [1]], winner=None)))).lastrowid
            db.executemany("INSERT INTO seats (match,seat,user,civ) VALUES (?,?,?,?)", [(match, 0, 3, "ROME"), (match, 1, 4, "CHINA")])
        records.change(store, "u3", -30.5, "第二局迟到")
        viewer.goto(f"http://127.0.0.1:{site.server_port}/#/player/u3")
        expect(viewer.get_by_text("第二局迟到")).to_be_visible()
        expect(viewer.get_by_text("−30.5")).to_be_visible()
        expect(viewer.get_by_text("双方同意平局，不计分 · 第 31 回合")).to_be_visible()
        expect(viewer.get_by_text("平局", exact=True)).to_have_count(2)
        assert fits()
        shot(viewer, "history-phone")
        viewer.get_by_role("link", name="← 积分榜").click()
        viewer.locator(".game header a").last.click()
        expect(viewer.get_by_text("旧记分台只记录了胜负")).to_be_visible()
        expect(viewer.get_by_text(trick)).to_be_visible()
        viewer.goto(f"http://127.0.0.1:{site.server_port}/#/stats")
        expect(viewer.get_by_text("2.25×").first).to_be_visible()
        viewer.get_by_role("button", name="English").click()
        expect(viewer.get_by_text("Loss ratio = enemy production destroyed")).to_be_visible()
        assert fits() and not re.search("[\u4e00-\u9fff]", viewer.locator("main").inner_text().replace("选手", ""))
        shot(viewer, "stats-phone-en")

        # The administrator closes the tournament statistics. The link goes, and an old link leads back to the scores.
        link = viewer.get_by_role("link", name="Tournament statistics")
        viewer.get_by_role("link", name="← Scores").click()
        expect(link).to_be_visible()
        assert fits()
        shot(viewer, "scores-phone-en")
        admin.reload()
        section = admin.locator("section").filter(has=admin.get_by_role("heading", name="赛事统计"))
        if shots:
            section.screenshot(path=shots / "panel-stats-open.png")
        section.get_by_role("button", name="关闭赛事统计").click()
        expect(section.get_by_text("已关闭，网站上没有入口")).to_be_visible()
        if shots:
            section.screenshot(path=shots / "panel-stats-closed.png")
        viewer.reload()
        expect(viewer.get_by_role("heading", name="Scores")).to_be_visible()
        expect(viewer.locator(".game header a").first).to_be_visible()
        expect(link).to_have_count(0)
        viewer.goto(f"http://127.0.0.1:{site.server_port}/#/stats")
        expect(viewer.get_by_text("Tournament statistics are closed.")).to_be_visible()
        expect(viewer).to_have_url(re.compile("#/scores$"))
        expect(link).to_have_count(0)
        section.get_by_role("button", name="重新开放").click()
        expect(section.get_by_role("button", name="关闭赛事统计")).to_be_visible()
        viewer.reload()
        link.click()
        expect(viewer.get_by_text("2.25×").first).to_be_visible()
        assert not problems, problems
        for server in (site, panel):
            server.shutdown()
            server.server_close()
    print("Match site pages passed: sign-up, room, resize, draft, trade, lock, English, panel, 4v4, match numbers, closed statistics and phone layout.")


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
