def patch_combat_preview(source_text):
    """Keep BNW's combat panel and add CHM sources and final damage adjustments."""
    newline = "\r\n" if "\r\n" in source_text else "\n"

    def replace(old, new, count=1):
        nonlocal source_text
        if source_text.count(old) != count:
            raise ValueError("Unexpected BNW combat preview: " + old)
        source_text = source_text.replace(old, new.replace("\n", newline))

    # The melee damage query needs the actual recipient of each strike.
    changes = (
        ("pMyUnit:GetCombatDamage(iMyStrength, iTheirStrength, pMyUnit:GetDamage() + iTheirFireSupportCombatDamage, false, false, true)", "nil, pCity"),
        ("pMyUnit:GetCombatDamage(iTheirStrength, iMyStrength, pCity:GetDamage(), false, true, false)", "pMyUnit"),
        ("pMyUnit:GetCombatDamage(iMyStrength, iTheirStrength, pMyUnit:GetDamage() + iTheirFireSupportCombatDamage, false, false, false)", "pTheirUnit"),
        ("pTheirUnit:GetCombatDamage(iTheirStrength, iMyStrength, pTheirUnit:GetDamage(), false, false, false)", "pMyUnit, true"),
    )
    for original, victim in changes:
        replace(original, original[:-1] + ", " + victim + ")")

    replace('include( "InstanceManager" );', 'include( "InstanceManager" );\ninclude("CHMCombatPreview");')
    reset = "g_MyCombatDataIM:ResetInstances();"
    replace(reset, "local chmRows;\n\t" + reset, 3)

    for target in ("nil, pCity", "pTheirUnit, nil"):
        ground = f"pMyUnit:GetRangeCombatDamage({target}, false)"
        air = f"pMyUnit:GetAirCombatDamage({target}, false)"
        replace(ground, f"pMyUnit:GetDomainType() == DomainTypes.DOMAIN_AIR and {air} or {ground}")

    # Fire support lands before melee. Its owner and rounding can differ from
    # the defender's, so do not apply a second reduction to the combined amount.
    support = "pFireSupportUnit:GetRangeCombatDamage(pMyUnit, nil, false)"
    replace(support, f"Game.ChmPreviewDamage(pMyUnit, nil, pFireSupportUnit:GetOwner(), {support})", 2)
    replace("iTheirDamageInflicted = iTheirDamageInflicted + iTheirFireSupportCombatDamage;", "", 2)
    # BNW reserves a blank row opposite support. The recycled label can still
    # contain the previous defender's first modifier or augment heading.
    gap = "controlTable = g_TheirCombatDataIM:GetInstance();" + newline + "\t\t\tend"
    replace(gap, 'controlTable = g_TheirCombatDataIM:GetInstance();\n'
            '\t\t\t\tcontrolTable.Text:SetText(""); controlTable.Value:SetText("");\n\t\t\tend', 2)
    for marker, unit, city in (("-- City's max HP", "nil", "pCity"),
                               ("-- Don't give numbers greater than a Unit's max HP", "pTheirUnit", "nil")):
        replace(marker, f"chmRows = Game.ChmCombatPreview(pMyUnit, {unit}, nil, {city}, bRanged);\n"
                f"\t\t\tiMyDamageInflicted = Game.ChmPreviewDamage({unit}, {city}, iMyPlayer, iMyDamageInflicted);\n"
                "\t\t\tiTheirDamageInflicted = Game.ChmPreviewDamage(pMyUnit, nil, iTheirPlayer, iTheirDamageInflicted)"
                " + iTheirFireSupportCombatDamage;\n\t\t\t" + marker)
    strike = "myCity:RangeCombatDamage(theirUnit, nil)"
    replace(strike + ";", f"Game.ChmPreviewDamage(theirUnit, nil, myCity:GetOwner(), {strike});\n"
            "\tchmRows = Game.ChmCombatPreview(nil, theirUnit, myCity, nil, true);")
    replace("myCity:GetStrengthValue()", "myCity:GetStrengthValue(true)")

    # Deduct only the named G122 and P149 contributions from BNW's generic rows.
    for getter, card in (("CityAttackModifier", 522), ("FlankAttackModifier", 749)):
        call = f"pMyUnit:{getter}()"
        replace(call, f"{call} - ChmAttackModifier(chmRows, {card})")
    for unit, side in (("pMyUnit", 0), ("pTheirUnit", 1), ("theirUnit", 1)):
        call = f"{unit}:GetExtraCombatPercent()"
        replace(call, f"{call} - ChmPromotionStrength(chmRows, {side})")
    layout = "Controls.MyCombatResultsStack:CalculateSize();"
    replace(layout, "ChmShowCombatBonuses(chmRows, g_MyCombatDataIM, g_TheirCombatDataIM);\n\t" + layout, 3)
    return source_text


def write_combat_preview(game, directory):
    # Both stock and EUI's WorldView load this panel. Preserve BNW source bytes.
    panel = game / "Assets/DLC/Expansion2/UI/InGame/WorldView/EnemyUnitPanel.lua"
    patched = patch_combat_preview(panel.read_bytes().decode("latin-1"))
    (directory / panel.name).write_bytes(patched.encode("latin-1"))
