"""
Completeness tests for the 2024 SRD -> v2-JSON migration of *proficiencies*
(2024/data/proficiencies.json).

KEY: proficiencies is a DERIVED CONTROL VOCABULARY, not a section with its
own body text. There is no "Proficiency list" chapter in the 2024 SRD whose
lines we parse -- instead the 114 records are the names of everything a
character can be *proficient in*, each tagged with the `type` of the table
it names (Weapon / Armor / Languages / Tools). Every record's `description`
is "" (the 2010s file has the same, all-empty, convention).

    v2 shape (per record):  {description, name, type}
    type vocabulary:         Weapon (42) | Armor (16) |
                             Languages (19) | Tools (37)  => 114 total

The 2024 roster is DERIVED from the already-migrated 2024 sibling data
(each independently source-grounded in its own test):
  Weapon    (42)  = the 38 weapon names in data/weapons.json
                    + the 4 weapon-group headings grounded in the PDF
                    (lines 8308, 8319, 8326, 8345): Simple Melee Weapons,
                    Simple Ranged Weapons, Martial Melee Weapons,
                    Martial Ranged Weapons
  Armor     (16)  = the 13 armor names in data/armor.json
                    + the 3 armor-category labels grounded in the PDF
                    armor-table region (lines 8400, 8404, 8410):
                    Light Armor, Medium Armor, Heavy Armor
  Languages (19)  = the 19 names in data/languages.json (the 3 rare
                    languages the 2024 SRD added carry over)
  Tools      (37) = the 37 names in data/tools.json (the 2024 tools
                    roster; Gaming set split into Dice / Playing cards /
                    Dragonchess / Three-dragon ante; Musical instrument
                    split into its 2024 instruments; Dice set -> Dice;
                    Artisan's tools, Vehicles (land or water) dropped)

USER DECISION (2026-12-08): "Clean 2024 names" -- the proficiency names
match the 2024 sibling files BYTE-FOR-BYTE (e.g. "Light crossbow", not the
2010s "Crossbows, light"; "Battleaxe", not "Battleaxes"; "Thieves' Cant"
with the 2024 curly apostrophe, not the 2010s straight). The 2010s file's
pluralized control-vocabulary convention (weapons "Battleaxe"->"Battleaxes"
and "Crossbow light"->"Crossbows, light") is a legacy artifact with no 2024
source string behind it and is DROPPED, consistent with how the other 2024
builds keep the source's own names.

ROSTER DELTA vs the 2010s file (112 -> 114), pinned on APOSTROPHE- and
case-normalized names (test_07; most tool names differ only by curly vs
straight apostrophe, so the normalized set is the honest comparison):
    2010s 112 = 69 shared + 43 dropped
    2024   114 = 69 shared + 45 added
  Dropped (43): the 2010s weapon plurals ("Battleaxes", "Clubs", "Daggers",
    ..., 33 weapon names incl. "Crossbows, hand/heavy/light"), "Nets"
    (dropped from the 2024 weapons table), "Dice set", "Gaming set",
    "Playing card", "Musical instrument", "Vehicles (land or water)", and
    "Artisan's tools".
  Added (45): the 2024 weapon singulars (38 incl. new Musket/Pistol, minus
    Net which is simply gone -- see test_06), 3 new languages (Common Sign
    Language, Druidic, Thieves' Cant), and the 3 tool expansions
    (Dragonchess, Three-dragon ante, Dice) as well as the 2024-cased tool
    renames.

NOTE the weapon count moves 41 (2010s) -> 42 (2024): the 2010s has 37
weapon-proficiency names + 4 groups = 41 (its weapons table had 37 rows
incl. Net); the 2024 has 38 weapon names (Musket+Pistol added, Net
dropped -- net +1) + 4 groups = 42.

Run with::

    python3 2024/tests/test_proficiencies_migration.py
    pytest 2024/tests/test_proficiencies_migration.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                                   # .../data/v2/2024
PDF_TXT = ROOT / "SRD_CC_v5.2.1.pdf.txt"
V2_DIR = ROOT / "data"
V2_FILE = V2_DIR / "proficiencies.json"
REPORT = V2_DIR / "proficiencies.build-report.json"
LEGACY = ROOT.parent / "SRD" / "proficiencies.json"    # data/v2/SRD (2010s)

EXPECTED_KEYS = {"description", "name", "type"}
TYPE_VOCAB = {"Weapon", "Armor", "Languages", "Tools"}
EXPECTED_TOTAL = 114

# The 7 DERIVED group/category names. 4 weapon groups (PDF heading lines)
# + 3 armor categories (PDF armor-table labels). These have no sibling-data
# entry, so the test grounds them DIRECTLY against the PDF text.
WEAPON_GROUPS = [
    (8308, "Simple Melee Weapons"),
    (8319, "Simple Ranged Weapons"),
    (8326, "Martial Melee Weapons"),
    (8345, "Martial Ranged Weapons"),
]
ARMOR_CATEGORIES = ["Light Armor", "Medium Armor", "Heavy Armor"]

# Pinned 2010s-only / 2024-only membership facts (apostrophe-folded),
# test_07. The 2010s weapon plurals + the 3 2010s-only non-weapon names.
DROPPED_2010S_ONLY = {
    # 2010s weapon-name plural/reorder forms (41 weapon profs, minus Net
    # which is also not in the 2024 weapons table -> dropped outright)
    "Battleaxes", "Blowguns", "Clubs", "Crossbows, hand", "Crossbows, heavy",
    "Crossbows, light", "Daggers", "Darts", "Flails", "Glaives",
    "Greataxes", "Greatclubs", "Greatswords", "Halberds", "Handaxes",
    "Javelins", "Lances", "Light hammers", "Longbows", "Longswords",
    "Maces", "Mauls", "Morningstars", "Pikes", "Quarterstaffs", "Rapiers",
    "Scimitars", "Shortbows", "Shortswords", "Sickles", "Slings", "Spears",
    "Tridents", "War Picks", "Warhammers", "Whips",
    "Nets",                                  # gone from the 2024 weapons table
    # 2010s-only tools / group names
    "Dice set", "Gaming set", "Playing card", "Musical instrument",
    "Vehicles (land or water)", "Artisan's tools",
}
ADDED_2024_ONLY = {
    # 2024 weapon-name singulars (38); Net is NOT here (dropped)
    "Battleaxe", "Blowgun", "Club", "Dagger", "Dart", "Flail", "Glaive",
    "Greataxe", "Greatclub", "Greatsword", "Halberd", "Hand crossbow",
    "Handaxe", "Heavy crossbow", "Javelin", "Lance", "Light crossbow",
    "Light hammer", "Longbow", "Longsword", "Mace", "Maul", "Morningstar",
    "Musket", "Pike", "Pistol", "Quarterstaff", "Rapier", "Scimitar",
    "Shortbow", "Shortsword", "Sickle", "Sling", "Spear", "Trident",
    "War pick", "Warhammer", "Whip",
    # 2024 new languages
    "Common Sign Language", "Druidic", "Thieves' Cant",
    # 2024 new / renamed tools
    "Dice", "Dragonchess", "Three-dragon ante", "Playing cards",
}

_CACHE: dict = {}


def _lines() -> list:
    if "L" not in _CACHE:
        _CACHE["L"] = PDF_TXT.read_text(encoding="utf-8").split("\n")
    return _CACHE["L"]


def _fold(s: str) -> str:
    """Normalize a name for the roster delta: straighten the 2024 curly
    apostrophe to straight (the legacy file predates the 2024 glyphs), and
    collapse internal whitespace."""
    return re.sub(r"\s+", " ", s.replace("’", "'")).strip()


def _load_sibling(path: Path) -> set:
    d = json.loads(path.read_text(encoding="utf-8"))
    vals = d["values"]
    if isinstance(vals, dict):
        return set(vals)
    raise TypeError(f"{path.name} values is not a dict, got {type(vals)}")


def _tool_names() -> set:
    d = json.loads((V2_DIR / "tools.json").read_text(encoding="utf-8"))
    return set(d["values"]["tools"])


def _lang_names() -> set:
    d = json.loads((V2_DIR / "languages.json").read_text(encoding="utf-8"))
    return set(d["values"]["languages"])


def derive_expected_roster() -> dict:
    """Return {name: type} for the 114 expected 2024 proficiency records,
    derived from the migrated 2024 sibling data + the 7 grounded group
    names. Names match the sibling files byte-for-byte (clean 2024 names)."""
    weapons = _load_sibling(V2_DIR / "weapons.json")
    armors = _load_sibling(V2_DIR / "armor.json")
    tools = _tool_names()
    langs = _lang_names()

    prof: dict = {}
    for n in weapons:
        prof[n] = "Weapon"
    for _, n in WEAPON_GROUPS:
        prof[n] = "Weapon"
    for n in armors:
        prof[n] = "Armor"
    for n in ARMOR_CATEGORIES:
        prof[n] = "Armor"
    for n in langs:
        prof[n] = "Languages"
    for n in tools:
        prof[n] = "Tools"
    return prof


def expected_roster() -> dict:
    if "exp" not in _CACHE:
        _CACHE["exp"] = derive_expected_roster()
    return _CACHE["exp"]


def v2() -> dict:
    return json.loads(V2_FILE.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
def test_01_envelope_and_count():
    """envelope is {license,values}; 114 records; license is CC-BY"""
    d = v2()
    assert set(d) == {"license", "values"}, f"top-level {set(d)}"
    lic = d["license"]["license"]
    assert isinstance(lic, list) and any(
        "Creative Commons" in p for p in lic), "license not a CC-BY list"
    assert len(d["values"]) == EXPECTED_TOTAL, \
        f"expected {EXPECTED_TOTAL} records, got {len(d['values'])}"


def test_02_exact_v2_key_set_and_shape():
    """every record has exactly {description,name,type}; name==key"""
    d = v2()["values"]
    bad = [k for k, r in d.items() if set(r) != EXPECTED_KEYS]
    assert not bad, f"records with wrong key set: {bad[:5]}"
    assert all(r["name"] == k for k, r in d.items()), "name field != key"
    # descriptions are all empty (control-vocabulary convention)
    nonempty = [k for k, r in d.items() if r["description"].strip()]
    assert not nonempty, f"non-empty descriptions: {nonempty[:5]}"


def test_03_type_field_is_source_group():
    """every type is in the 4-value vocab; type matches the roster derivation"""
    d = v2()["values"]
    for name, r in d.items():
        assert r["type"] in TYPE_VOCAB, \
            f"{name} has unexpected type {r['type']!r}"
    exp = expected_roster()
    bad = [n for n, ty in exp.items() if d[n]["type"] != ty]
    assert not bad, f"type mismatches vs derivation: {bad[:6]}"
    # the 4 type counts must match the 2024 sibling rosters exactly
    from collections import Counter
    got = Counter(r["type"] for r in d.values())
    assert got["Weapon"] == 38 + 4, f"Weapon {got['Weapon']} != 42"
    assert got["Armor"] == 13 + 3, f"Armor {got['Armor']} != 16"
    assert got["Languages"] == 19, f"Languages {got['Languages']} != 19"
    assert got["Tools"] == 37, f"Tools {got['Tools']} != 37"


def test_04_weapon_names_match_weapons_json():
    """Weapon profs (minus the 4 groups) are byte-identical to weapons.json"""
    d = v2()["values"]
    weapons = _load_sibling(V2_DIR / "weapons.json")
    groups = {n for _, n in WEAPON_GROUPS}
    got = {n for n, r in d.items() if r["type"] == "Weapon" and n not in groups}
    assert got == weapons, (
        f"weapon profs != weapons.json:\n"
        f"  only-built={sorted(got - weapons)[:6]}\n"
        f"  only-weapons={sorted(weapons - got)[:6]}")
    # the 4 group headings are present and typed Weapon
    for _, n in WEAPON_GROUPS:
        assert d[n]["type"] == "Weapon", f"{n} not a Weapon type"


def test_05_armor_lang_tool_names_match_siblings():
    """Armor/Languages/Tools profs match the 2024 sibling data exactly"""
    d = v2()["values"]
    armors = _load_sibling(V2_DIR / "armor.json")
    langs = _lang_names()
    tools = _tool_names()

    got_armor = {n for n, r in d.items() if r["type"] == "Armor"}
    exp_armor = armors | set(ARMOR_CATEGORIES)
    assert got_armor == exp_armor, \
        f"armor mismatch: +{sorted(got_armor - exp_armor)}" \
        f" -{sorted(exp_armor - got_armor)}"

    got_lang = {n for n, r in d.items() if r["type"] == "Languages"}
    assert got_lang == langs, \
        f"language mismatch: +{sorted(got_lang - langs)}" \
        f" -{sorted(langs - got_lang)}"

    got_tool = {n for n, r in d.items() if r["type"] == "Tools"}
    assert got_tool == tools, \
        f"tool mismatch: +{sorted(got_tool - tools)}" \
        f" -{sorted(tools - got_tool)}"


def test_06_group_names_ground_in_pdf():
    """the 7 derived group/category names appear verbatim in the 2024 PDF"""
    L = _lines()
    for line_no, name in WEAPON_GROUPS:
        assert L[line_no].strip() == name, \
            f"weapon group at L[{line_no}] = {L[line_no]!r}, " \
            f"expected {name!r}"
    # the 3 armor categories appear as armor-table group-label prefixes
    armor_region = [L[i] for i in range(8398, 8418)]
    for name in ARMOR_CATEGORIES:
        assert any(l.startswith(name) for l in armor_region), \
            f"{name} not found as an armor-table group label"


def test_07_roster_delta_vs_2010s():
    """on apostrophe-folded names: 112 = 69 shared + 43 dropped;
    114 = 69 shared + 45 added"""
    legacy = {_fold(r["name"])
              for r in json.loads(LEGACY.read_text(encoding="utf-8"))
              ["values"].values()}
    built = {_fold(n) for n in v2()["values"]}
    assert len(legacy) == 112, f"2010s has {len(legacy)} != 112"
    assert len(built) == 114, f"2024 has {len(built)} != 114"
    shared = legacy & built
    dropped = legacy - built
    added = built - legacy
    assert len(shared) + len(dropped) == 112, \
        f"112 unbalanced: {len(shared)}+{len(dropped)}"
    assert len(shared) + len(added) == 114, \
        f"114 unbalanced: {len(shared)}+{len(added)}"
    assert dropped == DROPPED_2010S_ONLY, (
        f"dropped != pinned 43:\n"
        f"  only-in-2010s={sorted(dropped - DROPPED_2010S_ONLY)}\n"
        f"  pinned-not-dropped={sorted(DROPPED_2010S_ONLY - dropped)}")
    assert len(added) == 45, f"added {len(added)} != 45"
    # Net must not appear (it left the 2024 weapons table)
    assert "net" not in {n.lower() for n in built}, "Net should be dropped"
    # Musket/Pistol (new 2024 weapons) must be present
    for want in ("Musket", "Pistol", "Common Sign Language",
                 "Three-dragon ante"):
        assert _fold(want) in built, f"expected 2024 prof {want!r}"


def test_08_idempotent_second_build():
    """re-running the builder yields a byte-identical file"""
    import subprocess
    cur = V2_FILE.read_bytes()
    script = ROOT / "scripts" / "build_proficiencies.py"
    r = subprocess.run([sys.executable, str(script)],
                       capture_output=True, text=True,
                       cwd=str(ROOT / "scripts"), check=True)
    assert r.returncode == 0, f"builder failed: {r.stderr[-500:]}"
    assert V2_FILE.read_bytes() == cur, "builder is not idempotent"


def test_09_build_report_documents_derivation():
    """build report records the roster size, sourcing, names-clean, delta"""
    assert REPORT.exists(), "build report missing"
    rep = json.loads(REPORT.read_text(encoding="utf-8"))
    assert rep.get("record_count") == 114, \
        f"record_count {rep.get('record_count')} != 114"
    joined = json.dumps(rep).lower()
    for token in ("weapon", "armor", "language", "tool", "derived",
                  "2010s"):
        assert token in joined, f"build report missing note about {token!r}"


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    if not V2_FILE.exists():
        print(f"  (no {V2_FILE.name} yet -- build_proficiencies.py has not "
              f"produced output)")
        raise SystemExit(1)
    tests = [
        test_01_envelope_and_count,
        test_02_exact_v2_key_set_and_shape,
        test_03_type_field_is_source_group,
        test_04_weapon_names_match_weapons_json,
        test_05_armor_lang_tool_names_match_siblings,
        test_06_group_names_ground_in_pdf,
        test_07_roster_delta_vs_2010s,
        test_08_idempotent_second_build,
        test_09_build_report_documents_derivation,
    ]
    passed, failed = [], []
    for fn in tests:
        label = fn.__doc__.splitlines()[0].strip()
        try:
            fn()
            passed.append(fn.__name__)
            print(f"  PASS  {fn.__name__:48} {label}")
        except AssertionError as e:
            failed.append((fn.__name__, str(e)))
            print(f"  FAIL  {fn.__name__:48} {label}")
            print(f"          {str(e).splitlines()[0]}")
    print(f"\n{len(passed)} passed, {len(failed)} failed")
    raise SystemExit(1 if failed else 0)
