"""
Build 2024/data/items.json (v2-format) from the flat 2024 SRD PDF text
extraction (SRD_CC_v5.2.1.pdf.txt), the "Adventuring Gear" section.

The v2-format reference (data/v2/SRD/items.json) is a
{"license","values"} envelope mapping each item name to
{cost, currencyDenomination, description, name, weight}. `cost` is the
NATIVE-denomination amount with the unit as `currencyDenomination`
(same convention as the 2010s file and the 2024 weapons build).

The 2024 SRD splits Adventuring Gear across FOUR source structures:

  1. weight/cost table (8614..8696): "Name  Wt  Cost" rows, 82 of them
     = 71 items + 7 travel Packs (own category, data/backpacks.json) +
     4 "Varies" parent rows (Ammunition / Arcane Focus / Druidic Focus /
     Holy Symbol). No descriptions here.
  2. Ammunition table (8700..8704): 5 rows -> "Arrows (20)" .. "Needles
     (50)" (key = name + amount).
  3. three sub-tables: Arcane Focuses (8716..8720, 5), Druidic Focuses
     (8835..8837, 3), Holy Symbols (8875..8877, 3) -> 11 keys in the
     2010s "Arcane focus crystal" style: v2case("Parent Name");
     parenthetical usage notes "(worn or held)" etc. are NOT part of the
     2024 table names.
  4. prose glossary (8586..9132): 80 column-0 "Name (NN GP)" /
     "(Varies)" headings each followed by the item's rule text -- the
     DESCRIPTION source. 78 of the 80 correspond to output items (the 7
     pack paragraphs feed backpacks' own build; the parent paragraphs
     are shared by their expansions). The 2024-new "Spell Scroll
     (Cantrip)"/"Spell Scroll (Level 1)" rows exist ONLY in table (1)
     with no glossary text -> description "" (source gap documented in
     the build report, nothing fabricated).

KEY DECISIONS (all documented in the build report):
  * 2024 RENAMED most items by dropping the unit parenthetical: the
    2010s "Acid (vial)" is the 2024 "Acid", "Flask or tankard" is the
    2024 "Flask", etc. (30 rename pairs; the 2010s "Rope hempen
    (50 feet)" and "Rope silk (50 feet)" both become the single 2024
    "Rope"). v2 key = v2case(2024 name) (commas -> spaces, first word
    cap, rest lower).
  * 2024 RELOCATED 35 items to the Tools category (artisan kits,
    instruments, dice/cards, ...; see data/tools.json) and DROPPED 23
    (Abacus, Spellbook, Whetstone, ...). Net: 2010s 141 -> 2024
    87 = 53 shared + 29 renames + 5 new (Bullets firearm (10), Map, Net,
    Spell scroll (cantrip), Spell scroll (level 1)).
  * Descriptions = the item's own glossary paragraph verbatim after
    wrap-fusion. Ammunition items share the "Ammunition" paragraph; each
    focus/holy symbol shares its parent's paragraph.
  * Wrap-fusion: 38 of the 40 end-of-line hyphens in the glossary are
    soft mid-word wraps (drop hyphen, fuse: "Al -"+"chemist's" ->
    "Alchemist's"); 2 are real numeric-compound hyphens that must be
    kept ("10-foot-"+"square" -> "10-foot-square"; "15-"+"foot" ->
    "15-foot") -- PROSE_REPAIR maps the naive-fuse artifacts back, the
    only 2 occurrences in the range (scanned).
  * Fused "System Reference Document 5.2.1" headers and bare page-number
    lines are dropped; table-data rows inside the glossary span are
    skipped (parsed elsewhere).

Emit data/items.json + data/items.build-report.json.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from build_spells import LICENSE_PARAGRAPHS  # same SRD 5.2.1 CC-BY text

HERE = Path(__file__).resolve().parent
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"
OUT_JSON = HERE.parent / "data" / "items.json"
OUT_REPORT = HERE.parent / "data" / "items.build-report.json"

GEAR_A, GEAR_B = 8614, 8697
AMMO_A, AMMO_B = 8700, 8705
SUBTABLES = [("Arcane Focus", 8716, 8721),
             ("Druidic Focus", 8835, 8838),
             ("Holy Symbol", 8875, 8878)]
GLOSSARY_A, GLOSSARY_B = 8586, 9132

GEAR_COUNT, AMMO_COUNT, SUB_COUNT, GLOSS_COUNT = 71, 5, 11, 80

PKGS = {"Burglar’s Pack", "Diplomat’s Pack", "Dungeoneer’s Pack",
        "Entertainer’s Pack", "Explorer’s Pack", "Priest’s Pack",
        "Scholar’s Pack"}
VARIES_PARENTS = {"Ammunition", "Arcane Focus", "Druidic Focus",
                  "Holy Symbol"}

PROSE_REPAIR = {"10-footsquare": "10-foot-square",
                "15foot": "15-foot"}

WTRE = r"(?:^|\s)(?P<w>—|\d+[½]?(?:/\d+)?(?: lb\.)?(?: \(full\))?)$"
G_HEAD = re.compile(r"^([A-Za-z][A-Za-z’’, \-]*?)\s*\(([^)]*)\)\s*$")
G_ISHEAD = re.compile(r"(\bGP|\bSP|\bCP|Varies)\)$")
G_DATA_SKIP = (set(range(8612, 8705)) | set(range(8716, 8721))
               | set(range(8835, 8838)) | set(range(8875, 8878)))
G_STOP = {"Ammunition", "Arcane Focuses", "Druidic Focuses", "Holy Symbols",
          "Focus Weight Cost", "Symbol Weight Cost",
          "Type Amount Storage Weight Cost", "Mounts and Vehicles",
          "Item Weight Cost"}


def v2case(s: str) -> str:
    s = re.sub(r",", " ", s)
    s = re.sub(r"\s+", " ", s.strip())
    w = s.split(" ")
    return " ".join([w[0]] + [x.lower() for x in w[1:]])


def _clean(s: str) -> str:
    return re.sub(r"System Reference[\s\S]*$", "", s).rstrip().strip()


def _wt(raw: str) -> float:
    if raw == "—":
        return 0.0
    r = raw.replace("½", ".5").replace(" lb.", "").replace(" lb", "")
    r = re.sub(r"\(.*?\)", "", r).strip()
    if "/" in r:
        a, b = r.split("/")
        f = int(a) / int(b)
    else:
        f = float(r)
    return int(f) if f == int(f) else f


def _tail(row: str):
    m = re.search(r"^(.*?) (?P<cost>\d[\d,]*) (?P<cur>GP|SP|CP)$", row)
    if not m:
        return None
    return m.group(1), float(m.group("cost").replace(",", "")), m.group("cur")


def _parse_gear(lines: list) -> dict:
    out = {}
    for i in range(GEAR_A, GEAR_B):
        s = _clean(lines[i])
        if not s or re.fullmatch(r"\d{1,3}", s) or s == "Item Weight Cost":
            continue
        if s.endswith(" Varies Varies"):
            continue
        t = _tail(s)
        if t is None:
            raise ValueError(f"unparsed gear row {i}: {s!r}")
        prefix, cost, cur = t
        wm = re.search(WTRE, prefix)
        if wm is None:
            raise ValueError(f"gear row no weight {i}: {s!r}")
        name = prefix[: wm.start() + 1].strip()
        if name in PKGS or name in VARIES_PARENTS:
            continue
        out[name] = {"weight": _wt(wm.group("w")), "cost": cost, "cur": cur}
    if len(out) != GEAR_COUNT:
        raise ValueError(
            f"expected {GEAR_COUNT} gear items, got {len(out)}: "
            f"{sorted(out)}")
    return out


def _parse_ammo(lines: list) -> dict:
    out = {}
    for i in range(AMMO_A, AMMO_B):
        s = _clean(lines[i])
        t = _tail(s)
        if t is None:
            raise ValueError(f"unparsed ammo row {i}: {s!r}")
        prefix, cost, cur = t
        m = re.match(r"^(?P<name>.+?) (?P<amt>\d+) (?:Quiver|Case|Pouch)"
                     r"(?:^|\s)(?P<w>—|\d+[½]?(?:/\d+)? lb\.)$", prefix)
        if m is None:
            raise ValueError(f"unparsed ammo row {i}: {s!r}")
        key = v2case(f"{m.group('name')} ({m.group('amt')})")
        out[key] = {"weight": _wt(m.group("w")), "cost": cost, "cur": cur}
    if len(out) != AMMO_COUNT:
        raise ValueError(f"expected {AMMO_COUNT} ammo rows, got {len(out)}")
    return out


def _parse_subtables(lines: list) -> dict:
    out = {}
    for parent, a, b in SUBTABLES:
        for i in range(a, b):
            s = _clean(lines[i])
            t = _tail(s)
            if t is None:
                raise ValueError(f"unparsed sub row {parent} {i}: {s!r}")
            prefix, cost, cur = t
            m = re.match(r"^(?P<name>.+?)(?:\s*\([^)]*\))?" + WTRE, prefix)
            if m is None:
                raise ValueError(f"unparsed sub row {parent} {i}: {s!r}")
            key = v2case(f"{parent} {m.group('name')}")
            out[key] = {"weight": _wt(m.group("w")), "cost": cost,
                        "cur": cur, "parent": parent}
    if len(out) != SUB_COUNT:
        raise ValueError(f"expected {SUB_COUNT} sub rows, got {len(out)}")
    return out


def _fuse_para(lines: list) -> str:
    out: list = []
    for ln in lines:
        ln = ln.rstrip()
        if not ln:
            continue
        if out and out[-1].endswith("-"):
            out[-1] = out[-1][:-1].rstrip() + ln
        elif out:
            out[-1] = out[-1] + " " + ln
        else:
            out.append(ln)
    t = re.sub(r"\s+", " ", " ".join(out)).strip()
    for bad, good in PROSE_REPAIR.items():
        t = t.replace(bad, good)
    return t


def _parse_glossary(lines: list) -> dict:
    out = {}
    cur = None
    buf: list = []

    def emit():
        nonlocal cur, buf
        if cur is not None:
            if cur in out:
                raise ValueError(f"duplicate glossary entry {cur!r}")
            out[cur] = _fuse_para(buf)
            cur, buf = None, []

    for i in range(GLOSSARY_A, GLOSSARY_B):
        if i in G_DATA_SKIP:
            continue
        s = _clean(lines[i])
        if not s or re.fullmatch(r"\d{1,3}", s):
            continue
        if s in G_STOP:
            emit()
            continue
        m = G_HEAD.match(s)
        if m and G_ISHEAD.search(s):
            emit()
            cur = m.group(1).strip()
            continue
        if cur is not None:
            buf.append(s)
    emit()
    if len(out) != GLOSS_COUNT:
        raise ValueError(
            f"expected {GLOSS_COUNT} glossary entries, got {len(out)}")
    for name, p in out.items():
        if not p.endswith("."):
            raise ValueError(f"glossary {name!r} not a complete sentence: "
                             f"{p[-40:]!r}")
    return out


def main() -> None:
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    gear = _parse_gear(lines)
    ammo = _parse_ammo(lines)
    subs = _parse_subtables(lines)
    gloss = _parse_glossary(lines)

    values: dict = {}
    log: list = []
    for name, g in gear.items():
        d = gloss.get(name)
        if d is None:
            if not name.startswith("Spell Scroll"):
                raise ValueError(f"gear item {name!r} has no glossary "
                                 f"paragraph -- source moved?")
            d = ""
            log.append(f"{name}: 2024-new, no glossary paragraph -> "
                       f"description \"\" (source gap, NOT fabricated)")
        key = v2case(name)
        values[key] = {"cost": g["cost"],
                       "currencyDenomination": g["cur"],
                       "description": d,
                       "name": key,
                       "weight": g["weight"]}
    for key, a in ammo.items():
        values[key] = {"cost": a["cost"],
                       "currencyDenomination": a["cur"],
                       "description": gloss["Ammunition"],
                       "name": key,
                       "weight": a["weight"]}
        log.append(f"{key}: Ammunition-table row (shared parent text)")
    for key, a in subs.items():
        values[key] = {"cost": a["cost"],
                       "currencyDenomination": a["cur"],
                       "description": gloss[a["parent"]],
                       "name": key,
                       "weight": a["weight"]}
        log.append(f"{key}: {a['parent']} sub-table row (shared parent "
                   f"text)")
    if len(values) != 87:
        raise ValueError(f"expected 87 items, got {len(values)}")

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"license": {"license": LICENSE_PARAGRAPHS},
                   "values": dict(sorted(values.items()))},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump({
            "item_count": len(values),
            "source_structures": {
                "gear_table": "lines 8614..8696 (71 items + 7 packs -> "
                              "backpacks.json + 4 Varies parents)",
                "ammunition_table": "lines 8700..8704 (5 items: Arrows "
                                    "(20), Bolts (20), Bullets firearm "
                                    "(10), Bullets sling (20), Needles "
                                    "(50))",
                "sub_tables": "Arcane Focuses 8716..8720 (5), Druidic "
                              "Focuses 8835..8837 (3), Holy Symbols "
                              "8875..8877 (3): parenthetical usage notes "
                              "'(worn or held)'/... are not part of the "
                              "2024 table names",
                "glossary": "lines 8586..9132 (80 entries: 4 parent "
                            "intros + 7 packs + 69 gear)"},
            "varies_expansions":
                "Ammunition/Arcane Focus/Druidic Focus/Holy Symbol are "
                "'Varies' parents in the 2024 table; the 2010s file "
                "EXPANDED them into concrete items, so this build emits "
                "the sub-table rows as their own keys and each carries "
                "its PARENT's glossary paragraph (the 2024 wording), not "
                "any per-form text.",
            "roster_delta_vs_2010s":
                "141 (2010s) -> 87 (2024). 2024 renamed items by "
                "dropping unit parentheticals (30 pairs; e.g. 'Acid "
                "(vial)'->'Acid', 'Flask or tankard'->'Flask'; 'Rope "
                "hempen (50 feet)'+ 'Rope silk (50 feet)' -> one 'Rope', "
                "30 sources -> 29 targets); 35 moved to the 2024 Tools "
                "category (artisan kits, instruments, dice/cards, etc. -- "
                "replaced by tools.json); 23 dropped (Abacus, Alms box, "
                "Spellbook, Whetstone, ...); 5 added (Bullets firearm "
                "(10), Map, Net, Spell scroll (cantrip), Spell scroll "
                "(level 1)). 53 names shared verbatim.",
            "spell_scrolls_gap":
                "Spell Scroll (Cantrip)/(Level 1) exist only as "
                "table rows with no glossary paragraph in the 2024 "
                "source -> description \"\" (source gap, not invented).",
            "prose_cleaning":
                "38/40 end-of-line glossary hyphens are soft mid-word "
                "wraps (drop+fuse); 2 are real numeric-compound hyphens "
                "('10-foot-'/Lamp '15-') repaired via PROSE_REPAIR "
                '{"10-footsquare":"10-foot-square","15foot":"15-foot"}'
                " (only hits in the range, scanned). fused running "
                "headers and bare page-number lines dropped.",
            "log": log,
        }, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"Wrote {len(values)} items to {OUT_JSON}")
    print(f"Log ({len(log)}) -> {OUT_REPORT}")


if __name__ == "__main__":
    main()
