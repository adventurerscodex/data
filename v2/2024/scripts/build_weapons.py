"""
Build 2024/data/weapons.json (v2-format) from the flat 2024 SRD PDF text
extraction (SRD_CC_v5.2.1.pdf.txt), the "Weapons" table.

The v2-format reference (data/v2/SRD/weapons.json) is a
{"license","values"} envelope mapping each weapon name to
{currencyDenomination, damage, damageType, handedness, name, price,
 proficiency, property, range, type, weight} (11 fields). The 2024 SRD has
38 weapons (the 2010s file has 37); its roster CHANGES vs the 2010s:
Musket and Pistol are added, Net is dropped, and the three crossbows are
renamed (the 2024 table prints "Light Crossbow"/"Hand Crossbow"/"Heavy
Crossbow"; v2case -> "Light crossbow"/"Hand crossbow"/"Heavy crossbow",
whereas the 2010s keys were "Crossbow light"/"Crossbow hand"/"Crossbow
heavy"). All VALUES still come from the 2024 source -- e.g. the 2024
Trident does "1d8 or 1d10", the War Pick is "1d8 or 1d10" Versatile, and
the Warhammer weighs 5 lb (2010s 2).

Source shape (flat table, columns "Name Damage Properties Mastery Weight
Cost"), grouped under four headings:

    Simple Melee Weapons      Simple Ranged Weapons
    Martial Melee Weapons     Martial Ranged Weapons

One row per weapon. Four rows wrap to two flat lines (Light Crossbow,
Heavy Crossbow, Longbow, Musket -- the second line is the bare
"Two-Handed"); the Pistol's tail has the running header fused onto it. A
standalone numeric line is a page number (dropped).

KEY DOCUMENTED DECISION (no v2 field exists): the 2024 table carries a
"Mastery" column (Slow/Vex/Nick/Sap/Topple/Push/Graze/Cleave) that has no
v2 counterpart -- it is DROPPED (recorded in the build report), as is the
Lance's "(unless mounted)" usage note (which has no v2 field either).

Field mapping:
  * v2 key / name: v2case of the 2024 table name (first word cap, rest
    lower) -- "Light Hammer" -> "Light hammer", "War Pick" -> "War pick".
  * type / proficiency: from the group heading
    (Simple-Melee, Simple-Ranged, Martial-Melee, Martial-Ranged).
  * handedness: "Two-Handed" (property lists two-handed) /
    "One or Two Handed" (Versatile, not two-handed) / "One-Handed".
    "Two-Handed" is consumed into handedness, NOT repeated in `property`.
  * property: source tokens in their printed order (parenthetical notes
    stripped), joined "X" / "X and Y" / "X, Y and Z"; "—" -> "".
  * damage: source dice, + " or <d>" when Versatile; range from the
    "Ammunition (Range N/N)"/"Thrown (Range N/N)" token (else "").
  * weight: float ("1/4" -> 0.25, "—" -> 0.0). price: float; currency from
    the unit (GP/SP/CP).

Emit data/weapons.json + data/weapons.build-report.json.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from build_spells import LICENSE_PARAGRAPHS  # same SRD 5.2.1 CC-BY text

HERE = Path(__file__).resolve().parent
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"
OUT_JSON = HERE.parent / "data" / "weapons.json"
OUT_REPORT = HERE.parent / "data" / "weapons.build-report.json"

SRC_START, SRC_END = 8308, 8360      # group headings .. "Armor" heading

GROUPS = {
    "Simple Melee Weapons": ("Simple", "Melee"),
    "Simple Ranged Weapons": ("Simple", "Ranged"),
    "Martial Melee Weapons": ("Martial", "Melee"),
    "Martial Ranged Weapons": ("Martial", "Ranged"),
}
EXPECTED_GROUPS = {"Simple-Melee": 10, "Simple-Ranged": 4,
                   "Martial-Melee": 18, "Martial-Ranged": 6}

# a wrapped row ends with (mastery, weight|—, cost, unit); the only
# legitimate standalone continuation lines are "Two-Handed" or such a tail.
TAIL = re.compile(
    r"^(?P<m>[A-Z][A-Za-z]*) (?P<w>\d+(?:/\d+)?)(?: lb\.)? "
    r"(\d[\d,]*) (GP|SP|CP)$")
ROW = re.compile(
    r"^(?P<name>.+?) (?P<dmg>\d+d\d+|\d+) (?P<dmgtype>Bludgeoning|Piercing|Slashing) "
    r"(?P<props>.*?) (?P<mastery>[A-Za-z]+) (?P<w>\d+(?:/\d+)?|—)(?: lb\.)? "
    r"(?P<cost>\d[\d,]*) (?P<cur>GP|SP|CP)$")
RANGE_T = re.compile(r"Thrown \(Range (\d+/\d+)[^)]*\)")
RANGE_A = re.compile(r"Ammunition \(Range (\d+/\d+)[^)]*\)")
VERS = re.compile(r"Versatile \((\d+d\d+)\)")


def v2case(s: str) -> str:
    w = s.strip().split(" ")
    return " ".join([w[0]] + [x.lower() for x in w[1:]])


def _collect_rows(lines: list) -> list:
    """Return [(row_text, proficiency, type), ...] in table order."""
    rows: list = []
    cur = None
    prof = typ = None

    def flush():
        nonlocal cur
        if cur is not None:
            rows.append((cur, prof, typ))
            cur = None

    for raw in lines[SRC_START:SRC_END]:
        ln = re.sub(r"System Reference[\s\S]*$", "", raw).rstrip().strip()
        if not ln or re.fullmatch(r"\d{1,3}", ln):
            continue
        if ln == "Armor":
            break
        if ln in GROUPS:
            flush()
            prof, typ = GROUPS[ln]
            continue
        if (ln == "Two-Handed") or (cur is not None and TAIL.match(ln)):
            cur += " " + ln
        else:
            flush()
            cur = ln
    flush()
    return rows


def _derive(row: str, prof: str, typ: str):
    g = ROW.match(row)
    if g is None:
        raise ValueError(f"unparsed weapons table row: {row!r}")
    g = g.groupdict()
    props_raw = g["props"]
    toks = []
    if props_raw != "—":
        for p in props_raw.split(","):
            # strip a trailing parenthetical usage note (e.g. "(unless
            # mounted)") -- there is no v2 field for it
            toks.append(re.sub(r"\s*\(.*?\)\s*$", "", p).strip())
    two = any(t.startswith("Two-Handed") for t in toks)
    ver = VERS.search(props_raw)
    handed = ("Two-Handed" if two
              else "One or Two Handed" if ver else "One-Handed")
    out = [t for t in toks if not t.startswith("Two-Handed")]
    rt = RANGE_T.search(props_raw)
    ra = RANGE_A.search(props_raw)
    rng = (rt or ra).group(1) if (rt or ra) else ""
    dmg = g["dmg"] + (f" or {ver.group(1)}" if ver else "")
    n = len(out)
    prop = ("" if n == 0 else
            out[0] if n == 1 else
            f"{out[0]} and {out[1]}" if n == 2 else
            ", ".join(out[:-1]) + " and " + out[-1])
    w = g["w"]
    wp = w.split("/")
    weight = 0.0 if w == "—" else (int(wp[0]) / int(wp[1]) if len(wp) == 2
                                   else float(wp[0]))
    record = {
        "currencyDenomination": g["cur"],
        "damage": dmg,
        "damageType": g["dmgtype"],
        "handedness": handed,
        "name": v2case(g["name"]),
        "price": float(g["cost"].replace(",", "")),
        "proficiency": prof,
        "property": prop,
        "range": rng,
        "type": typ,
        "weight": weight,
    }
    return record, g["mastery"]


def main() -> None:
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    raw_rows = _collect_rows(lines)
    if len(raw_rows) != 38:
        raise ValueError(
            f"expected 38 weapon rows, found {len(raw_rows)}: "
            f"{[r.split()[0] for r, _, _ in raw_rows]}")
    cnt = Counter(f"{p}-{t}" for _, p, t in raw_rows)
    for key, n in EXPECTED_GROUPS.items():
        if cnt.get(key, 0) != n:
            raise ValueError(f"group {key}: {cnt.get(key)} != {n}: {dict(cnt)}")

    values: dict = {}
    log: list = []
    for row, prof, typ in raw_rows:
        rec, mastery = _derive(row, prof, typ)
        name = rec["name"]
        if name in values:
            raise ValueError(f"duplicate weapon {name!r}")
        values[name] = rec
        log.append(f"{name} [{prof}/{typ}]: {row!r} -> mastery-dropped "
                   f"{mastery!r}")

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"license": {"license": LICENSE_PARAGRAPHS},
                   "values": dict(sorted(values.items()))},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump({
            "weapon_count": len(values),
            "mastery_column_dropped":
                "The 2024 Weapons table has a 'Mastery' column "
                "(Slow/Vex/Nick/Sap/Topple/Push/Graze/Cleave) with no v2 "
                "field -- it is dropped (recorded per weapon in the log). "
                "The Lance's '(unless mounted)' usage note is likewise "
                "dropped (no v2 field).",
            "roster_delta_vs_2010s":
                "2024 has 38 weapons vs the 2010s' 37: adds Musket and "
                "Pistol, drops Net, and renames the three crossbows to "
                "'Light crossbow'/'Hand crossbow'/'Heavy crossbow' (2010s: "
                "'Crossbow light'/'Crossbow hand'/'Crossbow heavy'). "
                "Values come from the 2024 source (e.g. 2024 Trident '1d8 "
                "or 1d10', Warhammer 5 lb).",
            "log": log,
        }, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {len(values)} weapons to {OUT_JSON}")
    print(f"Log ({len(log)}) -> {OUT_REPORT}")


if __name__ == "__main__":
    main()
