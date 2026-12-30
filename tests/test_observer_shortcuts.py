"""Audit installed BNW/EUI map handlers and command bindings for observer keys.

Run alongside Observer.lua, which exercises the HUD's own input routing.
"""
from argparse import ArgumentParser
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile


def check_bindings(path):
    # Only unmodified presses and Shift+Space/number-row are claimed by the HUD.
    shifted = {"SPACE", *"12345678"}
    keys = set("ACDRBTQE") | shifted
    keys.update(("BACKSPACE", "TAB", "ESCAPE"))
    found = set()
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for table in ("Controls", "InterfaceModes", "Commands", "Missions", "Automates", "Builds", "UnitPromotions"):
            for suffix in ("", "Alt"):
                sql = (f"SELECT Type, HotKey{suffix}, ShiftDown{suffix} FROM {table} "
                       f"WHERE NOT CtrlDown{suffix} AND NOT AltDown{suffix} AND HotKey{suffix} IS NOT NULL")
                for action, code, shift in db.execute(sql):
                    key = code.removeprefix("KB_")
                    if key not in keys or (shift and key not in shifted):
                        continue
                    found.add((key, bool(shift)))
                    if table == "Controls":
                        assert action == "CONTROL_CENTERONSELECTION", (action, code)
    assert found == {(key, False) for key in (*"ACDRBTQE", "BACKSPACE", "SPACE")}, found
    print("BNW primary/alternate overlaps (unmodified):", ", ".join(sorted(key for key, _ in found)))


def block(path, start, end):
    source = path.read_text(encoding="utf-8-sig")
    first = source.index(start)
    return source[first:source.index(end, first)]


# Compile and call the actual map key tables, including the chat handler which
# must retain Tab outside the cast. Esc and arrow keys serve as positive controls.
LUA = """
local function noop() end
local shift=false
Keys=setmetatable({VK_BACK=8,VK_TAB=9,VK_ESCAPE=27,VK_SPACE=32,VK_LEFT=37},
  {__index=function(_,k) return #k==1 and k:byte() or k end})
KeyEvents={KeyDown=256,KeyUp=257}
UI={ShiftKeyDown=function() return shift end,ToggleGridVisibleMode=noop}
UIManager={QueuePopup=noop}
Controls={ChatEntry={TakeFocus=noop}}
Events=setmetatable({}, {__index=function() return setmetatable({Call=noop},{__call=noop}) end})
PopupPriority={}
GetInterfaceMode=noop
InStrategicView=function() return false end
local function test(name,down,up)
    for _,mod in ipairs({false,true}) do
        shift=mod
        local chars=shift and '12345678 ' or '12345678 ACDRBTQE\\b\\t'
        for i=1,#chars do
            local k=chars:byte(i)
            assert(not down(k) and not up(k),name..' conflict on key '..k)
        end
    end
    shift=false
    assert(down(name=='WorldView' and Keys.VK_LEFT or Keys.VK_ESCAPE),name)
end
"""


def check_lua(game, lua):
    dlc = game / "Assets/DLC"
    stock = dlc / "Expansion2/UI/InGame"
    eui = dlc / "UI_bc1"
    code = LUA
    for name, file, end in (("BNW", "InGame.lua", "-- add all of the Interface Mode"),
                            ("WorldView", "WorldView/WorldView.lua", "-- Emergency key up")):
        code += block(stock / file, "local DefaultMessageHandler", end)
        code += f'test("{name}",DefaultMessageHandler[KeyEvents.KeyDown],DefaultMessageHandler[KeyEvents.KeyUp])\n'
    code += block(stock / "WorldView/DiploCorner.lua", "function InputHandler(", "ContextPtr:SetInputHandler(")
    code += """
m_bChatOpen=true
assert(InputHandler(KeyEvents.KeyUp, Keys.VK_TAB))
m_bChatOpen=false
assert(not InputHandler(KeyEvents.KeyUp, Keys.VK_TAB))
"""
    code += block(eui / "InGame/InGame.lua", "local DefaultKeyDownFunction", "-- Emergency key up")
    code += 'test("EUI", DefaultKeyDownHandler, DefaultKeyUpHandler)\n'
    with tempfile.TemporaryDirectory() as temp:
        script = Path(temp) / "check.lua"
        script.write_text(code, encoding="utf-8")
        env = dict(os.environ, PATH=str(game) + os.pathsep + os.environ["PATH"])
        subprocess.run([lua, script], env=env, check=True)
    print("BNW and EUI default map key handlers passed. Chat consumes Tab on release while open.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--lua", type=Path, required=True)
    args = parser.parse_args()
    check_bindings(args.db)
    check_lua(args.game, args.lua)
