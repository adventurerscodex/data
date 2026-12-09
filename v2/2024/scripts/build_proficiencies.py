"""
Build 2024/data/proficiencies.json (v2-format) from the already-migrated
2024 sibling data files (weapons / armor / tools / languages in
2024/data/), which are each independently source-grounded in their own
test suites.

PROFICENCIES is a DERIVED CONTROL VOCABULARY: there is no
"Proficiency list" chapter in the 2024 SRD to parse. The records are the
names of everything a character can be *proficient in*, each tagged with
the `type` of the 2024 table it comes from. v2 shape (per record):

    {description: "", name: <2024 name>, type: Weapon|Armor|Languages|Tools}

Every description is "" (matches the 2010s file, which is also all-empty).

ROSTER (114 = 42 Weapon + 16 Armor + 19 Languages + 37 Tools):
  Weapon   (42)  the 38 weapon names in data/weapons.json  + the 4
                 weapon-group headings (grounded in the PDF at lines 8308,
                 8319, 8326, 8345): Simple Melee Weapons, Simple Ranged
                 Weapons, Martial Melee Weapons, Martial Ranged Weapons
  Armor    (16)  the 13 armor names in data/armor.json  + the 3
                 armor-category labels (grounded in the PDF armor-table
                 region lines 8400/8404/8410): Light Armor, Medium Armor,
                 Heavy Armor
  Languages (19) the 19 names in data/languages.json
  Tools     (37) the 37 names in data/tools.json

NAMES (clean 2024 names, user decision 2026-12-08): each proficiency name
is taken VERBATIM (byte-for-byte) from the matching 2024 sibling file, so
"Light crossbow" (not the 2010s "Crossbows, light"), "Battleaxe" (not
"Battleaxes"), "Thieves' Cant" (2024 curly apostrophe, not the 2010s
straight). The 2010s file's pluralized control-vocabulary convention is a
legacy artifact with no 2024 source string behind it and is dropped.

The 7 derived group/category names have no sibling-data entry, so they are
declared here (and grounded directly against the PDF by the test).

Emit data/proficiencies.json + data/proficiencies.build-report.json.
"""
from __future__ import annotations
import json
from collections import Counter
from pathlib import Path

from build_spells import LICENSE_PARAGRAPHS  # same SRD 5.2.1 CC-BY text

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
OUT_JSON = DATA / "proficiencies.json"
OUT_REPORT = DATA / "proficiencies.build-report.json"
LEGACY = HERE.parent.parent / "SRD" / "proficiencies.json"  # data/v2/SRD

# The 4 weapon-group headings and 3 armor-category labels. Grounded against
# the 2024 PDF (lines 8308/8319/8326/8345 and 8400/8404/8410) by the test.
WEAPON_GROUPS = ["Simple Melee Weapons", "Simple Ranged Weapons",
                 "Martial Melee Weapons", "Martial Ranged Weapons"]
ARMOR_CATEGORIES = ["Light Armor", "Medium Armor", "Heavy Armor"]


def _fold(s: str) -> str:
    return s.replace("’", "'").strip()


def _names(path: Path) -> set:
    return set(json.loads(path.read_text(encoding="utf-8"))["values"])


def _list(path: Path, key: str) -> set:
    return set(json.loads(path.read_text(encoding="utf-8"))
               ["values"][key])


def build() -> dict:
    weapons = _names(DATA / "weapons.json")
    armors = _names(DATA / "armor.json")
    tools = _list(DATA / "tools.json", "tools")
    langs = _list(DATA / "languages.json", "languages")

    prof: dict = {}
    for n in weapons:
        prof[n] = "Weapon"
    for n in WEAPON_GROUPS:
        prof[n] = "Weapon"
    for n in armors:
        prof[n] = "Armor"
    for n in ARMOR_CATEGORIES:
        prof[n] = "Armor"
    for n in langs:
        prof[n] = "Languages"
    for n in tools:
        prof[n] = "Tools"

    if len(prof) != 114:
        raise ValueError(f"expected 114 records, got {len(prof)}: "
                         f"{Counter(v for v in prof.values())}")
    # no name should collide across types (would indicate a source overlap)
    values = {n: {"description": "", "name": n, "type": t}
              for n, t in sorted(prof.items(),
                                 key=lambda kv: (kv[1], kv[0]))}
    return values


def main() -> None:
    values = build()
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"license": {"license": LICENSE_PARAGRAPHS},
                   "values": values},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")

    # roster delta vs 2010s (apostrophe-folded), for the build report
    legacy = {_fold(r["name"]) for r in
              json.loads(LEGACY.read_text(encoding="utf-8"))["values"].values()}
    built = {_fold(n) for n in values}
    shared = legacy & built
    dropped = sorted(legacy - built)
    added = sorted(built - legacy)

    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump({
            "record_count": len(values),
            "derivation":
                "PROFICENCIES is a derived control vocabulary (no 2024 "
                "source chapter of its own). The 114 records are derived "
                "from the already-migrated 2024 sibling data, each typed "
                "by the source table: Weapon = 38 weapon names "
                "(data/weapons.json) + 4 weapon-group headings; Armor = "
                "13 armor names (data/armor.json) + 3 armor-category "
                "labels; Languages = 19 (data/languages.json); Tools = 37 "
                "(data/tools.json). Every description is '' (matches the "
                "2010s all-empty convention).",
            "names_clean_2024":
                "USER DECISION 2026-12-08: clean 2024 names -- every "
                "proficiency name is taken verbatim from its 2024 sibling "
                "file (Light crossbow, Battleaxe, Thieves' Cant with the "
                "2024 curly apostrophe). The 2010s file's pluralized "
                "control-vocabulary convention (Battleaxe->Battleaxes, "
                "Crossbow light->'Crossbows, light') is a legacy artifact "
                "with no 2024 source string and is dropped.",
            "group_names":
                "The 4 weapon groups (Simple/Martial Melee/Ranged "
                "Weapons) and 3 armor categories (Light/Medium/Heavy "
                "Armor) have no sibling-data entry; they are grounded "
                "directly against the 2024 PDF (lines 8308/8319/8326/"
                "8345 and 8400/8404/8410) by the test.",
            "roster_delta_vs_2010s":
                f"112 (2010s) -> 114 (2024), on apostrophe-folded names: "
                f"{len(shared)} shared + {len(dropped)} dropped = 112; "
                f"{len(shared)} shared + {len(added)} added = 114. "
                f"weapon 41->42 (Musket+Pistol added, Net dropped); "
                f"armor 16 (unchanged); language 16->19 (+Common Sign "
                f"Language, Druidic, Thieves' Cant); tool 39->37 (Gaming "
                f"set split into Dice/Playing cards/Dragonchess/"
                f"Three-dragon ante, Musical instrument split into its "
                f"instruments, Dice set->Dice; Artisan's tools, Vehicles "
                f"(land or water) dropped).",
            "dropped": dropped,
            "added": added,
        }, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {len(values)} proficiencies to {OUT_JSON}")
    print(f"delta: {len(shared)} shared, {len(dropped)} dropped, "
          f"{len(added)} added")


if __name__ == "__main__":
    main()
