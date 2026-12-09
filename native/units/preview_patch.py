def patch_combat_preview(source_text):
    """Pass the melee damage recipient to BNW's numeric combat preview query."""
    changes = (
        ("pMyUnit:GetCombatDamage(iMyStrength, iTheirStrength, pMyUnit:GetDamage() + iTheirFireSupportCombatDamage, false, false, true)", "nil, pCity"),
        ("pMyUnit:GetCombatDamage(iTheirStrength, iMyStrength, pCity:GetDamage(), false, true, false)", "pMyUnit"),
        ("pMyUnit:GetCombatDamage(iMyStrength, iTheirStrength, pMyUnit:GetDamage() + iTheirFireSupportCombatDamage, false, false, false)", "pTheirUnit"),
        ("pTheirUnit:GetCombatDamage(iTheirStrength, iMyStrength, pTheirUnit:GetDamage(), false, false, false)", "pMyUnit, true"),
    )
    for original, victim in changes:
        if source_text.count(original) != 1:
            raise ValueError("Unexpected BNW combat preview: " + original)
        source_text = source_text.replace(original, original[:-1] + ", " + victim + ")")
    return source_text
