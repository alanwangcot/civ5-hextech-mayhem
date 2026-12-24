"""Add a treasury row to the local BNW economic overview and stock Gold tooltip."""


def write_income_ui(source, dest):
    def insert(text, anchor, replacement):
        if text.count(anchor) != 1:
            raise ValueError("Unrecognized BNW income layout at " + anchor)
        return text.replace(anchor, replacement)

    top = (source / "TopPanel.lua").read_text(encoding="utf-8-sig")
    top = insert(top, "local fTotalIncome = ", "local tolls = Game.ChmGetTollGold()\n\tlocal fTotalIncome = tolls + ")
    religion = "if (iGoldPerTurnFromReligion > 0) then"
    top = insert(top, religion, "strText = strText .. CHMTollLine(tolls)\n\t" + religion)
    (dest / "CHMStockTopPanel.lua").write_text(top, encoding="utf8")

    popup = source / "Popups"
    name = "EconomicGeneralInfo"
    text = (popup / (name + ".lua")).read_text(encoding="utf-8-sig")
    religion = "local religionGPT = pPlayer:GetGoldPerTurnFromReligion();"
    text = insert(text, religion, """local tolls = Game.ChmGetTollGold()
    Controls.CHMTollIncome:SetHide(tolls <= 0)
    Controls.CHMTollName:SetText(CHMTollLabel)
    Controls.CHMTollValue:SetText(tolls)
    """ + religion)
    (dest / (name + ".lua")).write_text('include("CHMTollIncome")\n' + text, encoding="utf8")

    xml = (popup / (name + ".xml")).read_text(encoding="utf-8-sig")
    marker = '<Box Size="215,24" Anchor="c,c" Color="0.0.0.0" ID="ReligionIncome"'
    xml = insert(xml, marker, """<Box Size="215,24" Anchor="c,c" Color="0.0.0.0" ID="CHMTollIncome" Hidden="1">
                    <Label Offset="10,0" Font="TwCenMT18" Anchor="L,C" ID="CHMTollName"/>
                    <Label Offset="10,0" Font="TwCenMT18" Anchor="R,C" ID="CHMTollValue"/>
                </Box>
                """ + marker)
    (dest / (name + ".xml")).write_text(xml, encoding="utf8")
