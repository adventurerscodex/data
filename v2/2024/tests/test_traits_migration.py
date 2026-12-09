"""
Completeness tests for the 2024 SRD -> v2-JSON migration of *traits*
(2024/data/traits.json).

KEY: the 2024 SRD restructured the 2010s 13 races/subraces
(Dwarf/Hill Dwarf, Elf/High Elf, Gnome/Rock Gnome, Halfling/Lightfoot,
Half-Elf, Half-Orc, Human, Dragonborn, Tiefling) into 9 "Character
Species" (Dragonborn, Dwarf, Elf, Gnome, Goliath, Halfling, Human, Orc,
Tiefling). Each species block lists its special traits as labeled
sub-paragraphs ("  <Label>. <body>"); the "As a X, you have these special
traits." intro line and any col-0 "Option." sub-paragraphs (Forest Gnome,
Rock Gnome, the six Giant-ancestry boons) are folded into the trait that
owns them.

v2 shape (per record):  {description, name, race}
    key = "<Name> (<Race>)"   (the 2010s convention; name/race are the
                               fields, the key is a synthesized name)
    race = the 2024 species name (NOT the old 2010s subrace name)
    name = the 2024 trait label

USER DECISION (2026-12-08): "Fold options into the trait" (Recommended).
One record per labeled special trait. A "choose-a-lineage" trait is a
single record whose description includes its option table as plain text
(same convention as magic_items' embedded tables) and, for the two
prose-option cases (Gnomish Lineage Forest/Rock, Giant Ancestry six Giant
boons), the options as labeled sub-paragraphs. No per-option records are
synthesized.

STRUCTURAL HAZARDS (three misplaced tables + two option groups, pinned):
1. The Elven Lineages table (L[7821..7832]) sits physically inside the
   Goliath section (two-column PDF artifact). It belongs to Elven Lineage
   (Elf); the builder EXCLUDES it from the Goliath "Giant Ancestry" range
   (which would otherwise swallow it) and APPENDS it to Elven Lineage.
2. The Fiendish Legacies table (L[7922..7932]) sits at the tail of the
   Tiefling region, AFTER "Otherworldly Presence". The builder EXCLUDES
   it from Otherworldly Presence and APPENDS it to Fiendish Legacy.
3. The Draconic Ancestors table (L[7660..7666]) sits IN-SPAN within
   Draconic Ancestry (Dragonborn); rendered in its physical position.

ROSTER DELTA vs the 2010s file 115 -> 33, pinned on apostrophe-folded
keys (test_07): the 2024 drops the 2010s per-race Size/Speed/Age/
Alignment/Ability Score Increase records AND the 6 subraces (High Elf,
Hill Dwarf, Rock Gnome, Lightfoot Halfling, Half-Elf, Half-Orc) while
adding Goliath + Orc as species.
    2010s 115 = 14 shared + 101 dropped
    2024   33 = 14 shared + 19 added

Run with::

    python3 2024/tests/test_traits_migration.py
    pytest 2024/tests/test_traits_migration.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PDF_TXT = ROOT / "SRD_CC_v5.2.1.pdf.txt"
V2_DIR = ROOT / "data"
V2_FILE = V2_DIR / "traits.json"
REPORT = V2_DIR / "traits.build-report.json"
LEGACY = ROOT.parent / "SRD" / "traits.json"

EXPECTED_KEYS = {"description", "name", "race"}
EXPECTED_TOTAL = 33
SPECIES = {"Dragonborn", "Dwarf", "Elf", "Gnome", "Goliath", "Halfling",
           "Human", "Orc", "Tiefling"}

# Pinned trait label lines (0-based) inside the "Character Species" region
# 7650..7933. Re-validated every run from the PDF by the oracle below.
SPECIES_HDR = {"Dragonborn": 7650, "Dwarf": 7698, "Elf": 7720, "Gnome": 7751,
               "Goliath": 7791, "Halfling": 7850, "Human": 7866, "Orc": 7878,
               "Tiefling": 7896}
FEATS = 7934   # 'Feats' chapter start

# pinned 3 option-table line ranges (0-based, inclusive)
TABLES = {
    "Draconic Ancestry (Dragonborn)": (7660, 7666),
    "Elven Lineage (Elf)":            (7821, 7832),
    "Fiendish Legacy (Tiefling)":     (7922, 7932),
}
# lines a trait must EXCLUDE (foreign tables + their page numbers physically
# inside its body range)
EXCLUDE = {
    "Giant Ancestry (Goliath)":        [(7821, 7833)],
    "Otherworldly Presence (Tiefling)": [(7922, 7933)],
}

# pinned 33 trait records the oracle expects (species, trait-name, line).
EXPECTED_TRAITS = [
    ("Dragonborn", "Draconic Ancestry", 7655),
    ("Dragonborn", "Breath Weapon",     7667),
    ("Dragonborn", "Damage Resistance", 7683),
    ("Dragonborn", "Darkvision",        7686),
    ("Dragonborn", "Draconic Flight",   7688),
    ("Dwarf",      "Darkvision",        7703),
    ("Dwarf",      "Dwarven Resilience",7705),
    ("Dwarf",      "Dwarven Toughness", 7709),
    ("Dwarf",      "Stonecunning",      7712),
    ("Elf",        "Darkvision",        7725),
    ("Elf",        "Elven Lineage",     7727),
    ("Elf",        "Fey Ancestry",      7742),
    ("Elf",        "Keen Senses",       7745),
    ("Elf",        "Trance",            7747),
    ("Gnome",      "Darkvision",        7756),
    ("Gnome",      "Gnomish Cunning",   7758),
    ("Gnome",      "Gnomish Lineage",   7760),
    ("Goliath",    "Giant Ancestry",    7796),
    ("Goliath",    "Large Form",        7838),
    ("Goliath",    "Powerful Build",    7846),
    ("Halfling",   "Brave",             7855),
    ("Halfling",   "Halfling Nimbleness",7857),
    ("Halfling",   "Luck",              7860),
    ("Halfling",   "Naturally Stealthy",7863),
    ("Human",      "Resourceful",       7872),
    ("Human",      "Skillful",          7874),
    ("Human",      "Versatile",         7876),
    ("Orc",        "Adrenaline Rush",   7883),
    ("Orc",        "Darkvision",        7890),
    ("Orc",        "Relentless Endurance",7892),
    ("Tiefling",   "Darkvision",        7902),
    ("Tiefling",   "Fiendish Legacy",   7904),
    ("Tiefling",   "Otherworldly Presence",7918),
]

DROPPED_2010S_ONLY = {
    # 2010s per-race structural rows (all 13 species/subraces)
    *[f"{n} ({s})" for n in
      ("Ability Score Increase","Age","Alignment","Size","Speed")
      for s in ("Dragonborn","Dwarf","Elf","Gnome","Half-Elf","Half-Orc",
                "Halfling","High Elf","Hill Dwarf","Human",
                "Lightfoot Halfling","Rock Gnome","Tiefling")],
    # 2010s subrace-only extra-ability rows
    "Additional Ability Score Increase (High Elf)",
    "Additional Ability Score Increase (Hill Dwarf)",
    "Additional Ability Score Increase (Lightfoot Halfling)",
    "Additional Ability Score Increase (Rock Gnome)",
    # 2010s subrace-specific trait rows no 2024 analog
    "Artificer's Lore (Rock Gnome)",
    "Tinker (Rock Gnome)",
    "Brave (Lightfoot Halfling)",
    "Cantrip (High Elf)",
    "Darkvision (Half-Elf)", "Darkvision (Half-Orc)",
    "Darkvision (High Elf)", "Darkvision (Hill Dwarf)",
    "Darkvision (Rock Gnome)",
    "Dwarven Combat Training (Dwarf)",
    "Dwarven Combat Training (Hill Dwarf)",
    "Dwarven Resilience (Hill Dwarf)",
    "Dwarven Toughness (Hill Dwarf)",
    "Elf Weapon Training (High Elf)",
    "Extra Language (High Elf)",
    "Fey Ancestry (Half-Elf)", "Fey Ancestry (High Elf)",
    "Gnome Cunning (Gnome)", "Gnome Cunning (Rock Gnome)",
    "Halfling Nimbleness (Lightfoot Halfling)",
    "Hellish Resistance (Tiefling)",
    "Infernal Legacy (Tiefling)",
    "Keen Senses (High Elf)",
    "Lucky (Halfling)", "Lucky (Lightfoot Halfling)",
    "Menacing (Half-Orc)",
    "Naturally Stealthy (Lightfoot Halfling)",
    "Relentless Endurance (Half-Orc)",
    "Savage Attacks (Half-Orc)",
    "Skill Versatility (Half-Elf)",
    "Stonecunning (Hill Dwarf)",
    "Trance (High Elf)",
}
ADDED_2024_ONLY = {
    # 2024 new species (Goliath, Orc)
    "Giant Ancestry (Goliath)", "Large Form (Goliath)",
    "Powerful Build (Goliath)",
    "Adrenaline Rush (Orc)", "Darkvision (Orc)",
    "Relentless Endurance (Orc)",
    # 2024 new / renamed traits
    "Draconic Flight (Dragonborn)",
    "Darkvision (Dragonborn)",
    "Dwarven Toughness (Dwarf)",
    "Elven Lineage (Elf)", "Fiendish Legacy (Tiefling)",
    "Gnomish Cunning (Gnome)", "Gnomish Lineage (Gnome)",
    "Luck (Halfling)", "Naturally Stealthy (Halfling)",
    "Otherworldly Presence (Tiefling)",
    "Resourceful (Human)", "Skillful (Human)", "Versatile (Human)",
}

_CACHE: dict = {}


def _lines() -> list:
    if "L" not in _CACHE:
        _CACHE["L"] = PDF_TXT.read_text(encoding="utf-8").split("\n")
    return _CACHE["L"]


def _fold(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("’", "'")).strip()


def _clean(s: str):
    s = re.sub(r"System Reference[\s\S]*$", "", s).strip()
    if re.fullmatch(r"\d{1,3}", s):
        return None
    return s


LABEL = re.compile(
    r"^\s*([A-Z][A-Za-z’'’\-]*(?: [A-Z][A-Za-z’'’\-]*){0,2}(?:\s\([^)]*\))?)\. ")
def _detect() -> list:
    """Return [(species, trait_name, line_idx)] for every leading-space
    trait label line in the Character Species region."""
    L = _lines()
    order = sorted(SPECIES_HDR.items(), key=lambda kv: kv[1])
    def species_of(x):
        for sp, ln in reversed(order):
            if ln <= x: return sp
        return None
    out = []
    for x in range(SPECIES_HDR["Dragonborn"], FEATS):
        if not L[x].startswith(" "):
            continue
        m = LABEL.match(L[x])
        if m:
            out.append((species_of(x), m.group(1), x))
    return out


def oracle() -> list:
    """Cached detected list."""
    if "det" not in _CACHE:
        _CACHE["det"] = _detect()
    return _CACHE["det"]


def v2() -> dict:
    return json.loads(V2_FILE.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
def test_01_envelope_and_count():
    """envelope is {license,values}; 33 records; license is CC-BY"""
    d = v2()
    assert set(d) == {"license", "values"}, f"top-level {set(d)}"
    lic = d["license"]["license"]
    assert isinstance(lic, list) and any(
        "Creative Commons" in p for p in lic), "license not CC-BY"
    assert len(d["values"]) == EXPECTED_TOTAL, \
        f"expected {EXPECTED_TOTAL}, got {len(d['values'])}"


def test_02_exact_v2_key_set_and_shape():
    """every record: {description,name,race}; key=='name (race)'; the
    description starts with the label line's own body text (first 40
    source chars) -- regression guard for the earlier strip()-offset bug
    that dropped the first character of 26 of 33 descriptions"""
    L = _lines()
    # first 20 body chars (folded). The shortest label-line remainder is
    # 21 raw chars, so take the remainder and, if it soft-hyphens, fuse the
    # next line the way the builder does (drop-and-join) before truncating.
    def _first20(nm: str, ln: int) -> str:
        m = re.match(r"\s*" + re.escape(nm) + r"\. ", L[ln])
        t = L[ln][m.end():]
        if t.rstrip().endswith("-") and ln + 1 < len(L):
            t = t.rstrip()[:-1] + L[ln + 1].strip()  # drop-and-fuse, no space
        return _fold(t)[:20]
    assert all(re.match(r"\s*" + re.escape(nm) + r"\. ", L[ln])
               for _, nm, ln in EXPECTED_TRAITS)
    src_body = {(sp, nm): _first20(nm, ln) for sp, nm, ln in EXPECTED_TRAITS}
    assert len(src_body) == EXPECTED_TOTAL, \
        f"label-line re-derivation produced {len(src_body)}/{EXPECTED_TOTAL}"
    d = v2()["values"]
    for k, r in d.items():
        assert set(r) == EXPECTED_KEYS, f"{k} keys {set(r)}"
        assert r["name"] + " (" + r["race"] + ")" == k, \
            f"key {k!r} != {r['name'] + ' (' + r['race'] + ')'}"
        assert r["race"] in SPECIES, \
            f"race {r['race']!r} not in 2024 species"
        assert r["description"].strip(), f"empty description: {k}"
        want = src_body[(r["race"], r["name"])]
        assert _fold(r["description"]).startswith(want), \
            f"{k}: description {r['description'][:30]!r} != source start {want!r} " \
            f"(first character dropped?)"


def test_03_trait_roster_grounds_pdf():
    """the 33 (species,trait) pairs are the 33 leading-space label lines in the PDF
    at the pinned line numbers; the detector found exactly those 33."""
    L = _lines()
    det = oracle()
    assert len(det) == 33, f"detector found {len(det)}, expected 33"
    # each of EXPECTED_TRAITS must be present in the detection, with the
    # pinned line number matching a real leading-space label start.
    det_map = {(sp, nm): li for sp, nm, li in det}
    for sp, nm, pinned in EXPECTED_TRAITS:
        assert (sp, nm) in det_map, \
            f"detector missed {nm} ({sp})"
        got = det_map[(sp, nm)]
        assert got == pinned, \
            f"{nm} ({sp}): detector line {got} != pinned {pinned}"
        assert L[pinned].startswith(" "), \
            f"{nm}@{pinned}: line not leading-space"


def test_04_species_present_in_pdf_text():
    """all 9 species header lines are the pinned col-0 lines"""
    L = _lines()
    for sp, ln in SPECIES_HDR.items():
        assert L[ln].strip() == sp, \
            f"species header at L[{ln}]: {L[ln]!r} != {sp!r}"


def test_05_table_pins_reassign_misplaced_tables():
    """the 3 option tables live at the pinned locations, and their contents
    land in the right trait (not the neighboring species)."""
    L = _lines()
    # Draconic Ancestors table
    lo, hi = TABLES["Draconic Ancestry (Dragonborn)"]
    assert L[lo].strip() == "Draconic Ancestors", \
        f"L[{lo}] = {L[lo]!r}, expected Draconic Ancestors caption"
    # Elven Lineages table (sits physically in Goliath region)
    lo, hi = TABLES["Elven Lineage (Elf)"]
    assert L[lo].strip() == "Elven Lineages"
    assert L[hi].strip().startswith("Longstrider Pass without Trace")
    # Fiendish Legacies table (sits at end of Tiefling region)
    lo, hi = TABLES["Fiendish Legacy (Tiefling)"]
    assert L[lo].strip() == "Fiendish Legacies"
    # the reassigned tables must appear in the right trait descriptions
    d = v2()["values"]
    assert "Draconic Ancestors" in d["Draconic Ancestry (Dragonborn)"]["description"]
    assert "Elven Lineages" in d["Elven Lineage (Elf)"]["description"]
    assert "Fiendish Legacies" in d["Fiendish Legacy (Tiefling)"]["description"]
    # AND the misplaced tables must NOT leak into the trait that physically
    # contains them in the flat text
    goliath_giant = d["Giant Ancestry (Goliath)"]["description"]
    assert "Elven Lineages" not in goliath_giant, \
        "Elven table leaked into Goliath Giant Ancestry"
    assert "Drow" not in goliath_giant and "Faerie Fire" not in goliath_giant
    tiefling_op = d["Otherworldly Presence (Tiefling)"]["description"]
    assert "Fiendish Legacies" not in tiefling_op, \
        "Fiendish table leaked into Tiefling Otherworldly Presence"
    assert "Abyssal" not in tiefling_op and "Chthonic" not in tiefling_op


def test_06_options_folded_into_owners():
    """the two prose-option traits fold their col-0 option-label sub-paragraphs
    (Gnomish Lineage: Forest/Rock Gnome; Giant Ancestry: six Giant boons)."""
    d = v2()["values"]
    gl = d["Gnomish Lineage (Gnome)"]["description"]
    assert "Forest Gnome." in gl and "Rock Gnome." in gl, \
        "Gnomish Lineage missing Forest/Rock Gnome option sub-paragraphs"
    ga = d["Giant Ancestry (Goliath)"]["description"]
    for boon in ("Cloud’s Jaunt", "Fire’s Burn", "Frost’s Chill",
                 "Hill’s Tumble", "Stone’s Endurance", "Storm’s Thunder"):
        assert boon in ga, f"Giant Ancestry missing option {boon!r}"


def test_07_roster_delta_vs_2010s():
    """apostrophe-folded: 115 = 14 shared + 101 dropped; 33 = 14 shared + 19 added"""
    legacy = {_fold(k) for k in
              json.loads(LEGACY.read_text(encoding="utf-8"))["values"]}
    built = {_fold(k) for k in v2()["values"]}
    assert len(legacy) == 115, f"2010s has {len(legacy)} != 115"
    assert len(built) == 33, f"2024 has {len(built)} != 33"
    shared = legacy & built
    dropped = legacy - built
    added = built - legacy
    assert len(shared) + len(dropped) == 115, \
        f"115 unbalanced: {len(shared)}+{len(dropped)}"
    assert len(shared) + len(added) == 33, \
        f"33 unbalanced: {len(shared)}+{len(added)}"
    assert dropped == DROPPED_2010S_ONLY, (
        f"dropped ({len(dropped)}) != pinned 101:\n"
        f"  extra  = {sorted(dropped - DROPPED_2010S_ONLY)}\n"
        f"  missing= {sorted(DROPPED_2010S_ONLY - dropped)}")
    assert added == ADDED_2024_ONLY, (
        f"added ({len(added)}) != pinned 19:\n"
        f"  extra  = {sorted(added - ADDED_2024_ONLY)}\n"
        f"  missing= {sorted(ADDED_2024_ONLY - added)}")


def test_08_no_extraction_artifacts():
    """descriptions are clean: no System Reference header, no bare page
    numbers, no broken soft-hyphen word splits."""
    for k, r in v2()["values"].items():
        d = r["description"]
        assert "System Reference" not in d, f"{k}: header residue"
        assert not re.search(r"\b(8[0-9]|90)\.\s*\n", d), \
            f"{k}: dangling page number"
        assert not re.search(r"\b[a-z]-\s+[a-z]\b", d), \
            f"{k}: broken soft-hyphen split: {d[:200]}"


def test_09_keyed_records_spot_check():
    """three sample records: name/race/description grounded in the 2024 source"""
    d = v2()["values"]
    r = d["Breath Weapon (Dragonborn)"]
    assert r["race"] == "Dragonborn"
    assert "15-foot Cone" in r["description"] or "15-foot line" in r["description"].lower()
    r = d["Brave (Halfling)"]
    assert "Frightened" in r["description"]
    r = d["Resourceful (Human)"]
    assert "Heroic Inspiration" in r["description"]


def test_10_idempotent_second_build():
    """re-running the builder yields a byte-identical file"""
    import subprocess
    cur = V2_FILE.read_bytes()
    script = ROOT / "scripts" / "build_traits.py"
    r = subprocess.run([sys.executable, str(script)],
                       capture_output=True, text=True,
                       cwd=str(ROOT / "scripts"), check=True)
    assert r.returncode == 0, f"builder failed: {r.stderr[-500:]}"
    assert V2_FILE.read_bytes() == cur, "builder is not idempotent"


def test_11_build_report_documents_restructuring():
    """build report: 33 records, documents the 9-species restructure,
    the 2 misplaced tables, and the fold-options decision."""
    assert REPORT.exists(), "build report missing"
    rep = json.loads(REPORT.read_text(encoding="utf-8"))
    assert rep.get("record_count") == 33, \
        f"record_count {rep.get('record_count')} != 33"
    j = json.dumps(rep).lower()
    for token in ("species", "misplaced", "fold", "lineage", "2010s"):
        assert token in j, f"build report missing note about {token!r}"


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    if not V2_FILE.exists():
        print(f"  (no {V2_FILE.name} yet -- build_traits.py has not "
              f"produced output)")
        raise SystemExit(1)
    tests = [
        test_01_envelope_and_count,
        test_02_exact_v2_key_set_and_shape,
        test_03_trait_roster_grounds_pdf,
        test_04_species_present_in_pdf_text,
        test_05_table_pins_reassign_misplaced_tables,
        test_06_options_folded_into_owners,
        test_07_roster_delta_vs_2010s,
        test_08_no_extraction_artifacts,
        test_09_keyed_records_spot_check,
        test_10_idempotent_second_build,
        test_11_build_report_documents_restructuring,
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
