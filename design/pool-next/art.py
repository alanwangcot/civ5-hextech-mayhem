def art_for(proposals):
    # Use existing illustrated cards as review art for designs awaiting their own icons.
    # Each line follows a consecutive range of proposal IDs, starting at S61/G62/P61.
    artwork = {
        "S": """G06 P29 P44 S07 G47 P23 G26 S53 P05
                S02 G21 S06 S11 S01 G03 G04 S02 S26 S29 P03
                S26 P03 G19 P155 S15 P24 S29 S27 S09 P18
                G16 P10 G14 G22 S02 G16 S54 S20 P02 G03
                G16 S15 G15 S05 S17 G24 S02 S25 P02 G14
                G59 S01 G28 G29 G06 P52 S26 S10 S24""",
        "G": """P23 S60 P02 P03 G18 G36 G19 G16 P22 P58
                P27 S27 S29 G26 G12 G10 P02
                S17 G51 G08 G01 S26 S08 G17 S30 P03 G14
                S44 P14 G14 S26 S22 P22 S30 G26 G21 P17
                P05 G06 G03 P10 G14 P24 G59 S05 G21 S17
                S29 P23 S20 G12 P58 G16 S23 S10 G06 G48
                P15 S46 P155 S23 P23 S02 G04 S25 G23""",
        "P": """P04 P20 G21 P14 G06 G26 G26 P21 S25 S25 G05
                P08 G10 P20 P155 G14 G24 P02 S15 P14 P24
                P11 P17 P14 P22 P25 S11 P10 P06 S25 G17
                G16 G03 P13 G08 G12 S49 G14 G15 G37 G21
                P24 G11 P25 P39 S09 P57 P47 G02 P10 S30
                G13 P05 G51 S03 P155 G26 G04 G24 G19 G12
                G02 P52 G16 P17 P24 G06 P18 P49 G58 G15
                P05 P25 P21""",
    }
    refs = {}
    for prefix, icons in artwork.items():
        for number, ref in enumerate(icons.split(), start=62 if prefix=="G" else 61):
            refs[f"{prefix}{number}"] = ref
    for p in proposals:
        if p["review"]!=p["code"] and "art" not in p: refs[p["code"]]=refs.pop(p["review"])
    refs.update({p["code"]:p["art"] for p in proposals if "art" in p})
    assert refs.keys() == {p["code"] for p in proposals}
    # A reused illustration can depict the right object but belong to an unrelated
    # category in the live pool (for example, a library book on a culture card).
    family_codes = {
        0: "G152 S83 S89 S91 S107 P92 P111",
        1: "G155 G162 S71 G97",
        2: "G157 S63 S90 S98 S102 G112 P128",
        3: "G164 S88 S101 S110 P65",
        4: "S132 G161",
        5: "G149 P145 S111 S119 G93 G108 G114 G124 P83 P107",
        6: "G159 G163 S62 G64 G66 G70 G81 S125 G94 P78 P93 P95",
        7: "G158 G151 P146 S66 S122 G122 P99 P117",
        8: "G147 G150 P152 G68 G83 G92 G119 P72 P102 P120",
        9: "G146 G148 G156 P149 P150 P151 S81 S93 P139",
        10: "P154 G145 P74",
        11: "S134 G154 G126",
        12: "S115",
        13: "P147 P148 S103 P123",
        15: "G153 G160",
    }
    families = {code: family for family, codes in family_codes.items() for code in codes.split()}
    return refs, families
