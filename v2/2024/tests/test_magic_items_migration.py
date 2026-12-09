"""
Completeness tests for the 2024 SRD -> v2-JSON migration of *magic items*
(2024/data/magic_items.json).

The v2-format reference (data/v2/SRD/magic_items.json) is a
{"license","values"} envelope; values maps each item name to
    {charges, description, maxCharges, name, rarity, requiresAttunement,
     type, weight}
In the 2010s file charges == maxCharges always and weight is always 0
(no per-item weight in the source); both conventions carry over.

The 2024 SRD's "Magic Items A-Z" section (lines 20324..24969, from
"Adamantine Armor" to "Wings of Flying"; the "Monsters" chapter starts at
24970) is ONE source structure re-parsed by this test's independent
oracle: a column-0 "<Name>" line, then the META line
"<Type>[ (<qualifier>)], <rarity...>", then a prose body.

DETECTION (meta-first, the robust rule). A candidate META line is a
column-0, non-table, non-bare-page-number line matching EITHER
    (a) ^(Type)(?:\\s*\\([^)]*\\))?,          -- type + (closed qualifier)
        + a top-level comma on the same line, e.g. "Weapon (Mace), Rare
        (Requires Attunement)"; OR
    (b) ^(Type)\\s*\\([^)]*$                  -- type + an OPENING qualifier
        paren that does NOT close on this line. This is the wrapping weapon
        qualifier list (no ')' before end-of-line); the META-continuation
        below then consumes the tail. It matches exactly 5 lines: Dancing
        Sword, Frost Brand, Luck Blade, Sword of Life Stealing, and Sword of
        Wounding -- all five begin "Weapon (Glaive, Greatsword, Longsword,
        Rapier," and continue on the next line(s). Shape (b) added because
        the 2010s-era single-line-only META_RE silently dropped all five
        bodies (each got absorbed into the previous item's description),
        under-counting the section as 253.
META_RE = (a)|(b), Type in TYPES = Wondrous Item|Armor|Weapon|Potion|Ring|
Rod|Wand|Staff|Scroll|Tool. The NAME is the line before it (merging the
line before THAT if the near line starts lowercase -- "Amulet of Proof
against Detection" + "and Location"). A reconstructed name is REJECTED if
it is empty, a bare page number, lowercase-first, or ends with '.' or ','.
That drops exactly the two phantoms "Armor, +1, +2, or +3" (whose preceding
line is "Levers table.") and "Weapon, +1, +2, or +3" (preceded by the bare
page number "253") -- those are bonus-item NAMES that also match META_RE.
Yields exactly 258 items.

META CONTINUATION. The rarity tail of the meta may wrap over 0-2 lines.
Consume following lines while the accumulated meta still has an unclosed
'(' (e.g. Nine Lives Stealer: "...Very Rare (Requires " / "Attunement)"),
OR the next line is a standalone "(Requires Attunement ...)" clause, OR it
starts with "or " / is a RARITY word. 45 items wrap; 213 do not.

ROSTER DELTA vs the 2010s file (236 -> 258), pinned both directions in
test_06 on the EXACT name sets (the 2024 magic-item names are verbatim
and unique, so no normalization collapse):
    2010s 236 = 228 shared + 8 dropped
    2024   258 = 228 shared + 30 added
The 8 drops are renames/consolidations of added 2024 names, except one true
addition-free loss: Arrow of Slaying -> Ammunition of Slaying, Deck of Many
Things -> Mysterious Deck, Iron Bands of Binding -> Iron Bands, Potion of
Healing -> Potions of Healing, the three "Wand of the War Mage +1/+2/+3"
tiers -> one "Wand of the War Mage, +1, +2, or +3"; Restorative Ointment is
absent from the 2024 SRD. (Dancing Sword, Frost Brand, Luck Blade, Sword of
Life Stealing, and Sword of Wounding are NOT dropped -- they are present in
both and were only previously missed by the detector bug.)

FIELDS. type/rarity/requiresAttunement come from the 2024 meta line
(verbatim 2024 Title Case -- "Wondrous Item", not the 2010s "wondrous
item"). charges/maxCharges come from the first "has N charges" /
"starts with N charges" in the item's NON-TABLE prose (44 items); die-based
charge items (Lantern of Revealing 1d3, Nine Lives Stealer 1d8+1) have no
fixed integer -> 0. description is the full 2024 body: prose (wrap-fused,
leading-space lines = labeled sub-paragraphs) + every embedded rules TABLE
+ the two inline STAT BLOCKS (Giant Fly, Avatar of Death) as plain text,
blank-line separated; tables rows kept verbatim (no HTML).

Prose cleaning (anti-hallination): soft mid-word hyphen wraps are
drop-and-fused; the ONE genuine compound modifier in the body range is
"50-foot-" + "long" -> "50-foot-long" (Feather Token swan boat), repaired
by the verified PROSE_REPAIR table (exactly 1 hit, scanned). Fused
"System Reference Document 5.2.1" headers and fused trailing page numbers
are dropped. test_08 pins independent verbatim 2024 source fragments so a
shared oracle/builder cleaning bug cannot silently pass.

Run with::

    python3 2024/tests/test_magic_items_migration.py
    pytest 2024/tests/test_magic_items_migration.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                                   # .../data/v2/2024
PDF_TXT = ROOT / "SRD_CC_v5.2.1.pdf.txt"
V2_FILE = ROOT / "data" / "magic_items.json"
REPORT = ROOT / "data" / "magic_items.build-report.json"
LEGACY = ROOT.parent / "SRD" / "magic_items.json"    # data/v2/SRD (2010s)

SRC_START, SRC_END = 20324, 24969
SRC_COUNT = 258
LEGACY_COUNT = 236
EXPECTED_KEYS = {"charges", "description", "maxCharges", "name",
                 "rarity", "requiresAttunement", "type", "weight"}

# Pinned in-section TABLE / STAT-BLOCK ranges (0-based, inclusive). Same
# list the builder pins (they describe the SAME source structure).
TABLES = [
    (20355, 20362), (20384, 20401), (20468, 20473), (20474, 20501),
    (20544, 20601), (20678, 20695), (20753, 20760), (20908, 20916),
    (20939, 20943), (21074, 21081), (21184, 21221), (21293, 21301),
    (21334, 21339), (21435, 21450), (21465, 21469), (21622, 21629),
    (21665, 21675), (21975, 22023), (22139, 22146), (22489, 22493),
    (22627, 22665), (22783, 22807), (22844, 22853), (23114, 23121),
    (23139, 23149), (23203, 23208), (23340, 23351), (23454, 23463),
    (23634, 23658), (24020, 24031), (24076, 24082), (24115, 24124),
    (24139, 24148), (24161, 24166), (24184, 24196), (24246, 24249),
    (24275, 24302), (24353, 24362), (24668, 24671), (24697, 24702),
    (24812, 24910),
]
_TSET = set()
for _a, _b in TABLES:
    _TSET.update(range(_a, _b + 1))

TYPES = ("Wondrous Item", "Armor", "Weapon", "Potion", "Ring", "Rod",
         "Wand", "Staff", "Scroll", "Tool")
# (a) <Type>[ (closed-qualifier)],  -- top-level comma on the same line
# (b) <Type> ( <unclosed-qualifier> -- wrapping weapon list, no ')' on line
# See module docstring DETECTION for why (b) is required (5 weapon items).
META_RE = re.compile(
    r"^(?:" + "|".join(re.escape(t) for t in TYPES) +
    r")(?:\s*\([^)]*\))?,|^(?:" +
    "|".join(re.escape(t) for t in TYPES) + r")\s*\([^)]*$")
RARITY_RE = re.compile(
    r"\b(Common|Uncommon|Rare|Very\s+Rare|Legendary|Varies|Artifact)")
CHARGES_RE = re.compile(r"\b(?:has|starts with)\s+(\d+)\s+charges\b")

# The exact pinned roster partition (test_06). 8 items (the five weapons
# formerly listed here -- Dancing Sword, Frost Brand, Luck Blade, Sword of
# Life Stealing, Sword of Wounding -- are present in the 2024 source and in
# the build; they were only a previous detector false-negative).
DROPPED_2010S_ONLY = {
    "Arrow of Slaying", "Deck of Many Things", "Iron Bands of Binding",
    "Potion of Healing", "Restorative Ointment",
    "Wand of the War Mage +1",
    "Wand of the War Mage +2,", "Wand of the War Mage +3",
}
# (Note: the 2010s file carries the trailing comma on "Wand of the War Mage
#  +2," — a data-entry quirk in the legacy file, kept verbatim here.)

_CACHE = {}


def _lines() -> list:
    if "L" not in _CACHE:
        _CACHE["L"] = PDF_TXT.read_text(encoding="utf-8").split("\n")
    return _CACHE["L"]


def _in_table(i: int) -> bool:
    return i in _TSET


def _clean(s: str) -> str:
    return re.sub(r"System Reference[\s\S]*$", "", s).strip()


def _meta_continues(acc: str, nxt: str) -> bool:
    s = nxt.strip()
    if not s:
        return False
    if acc.count("(") > acc.count(")"):
        return True
    if s.startswith("(") and "Requires Attunement" in (acc + " " + s):
        return True
    if s.lower().startswith("or ") or s.lower() == "or":
        return True
    if RARITY_RE.search(s):
        return True
    return False


def detect(L: list) -> list:
    """Return [(name, meta_start, meta_end, meta_text)] for all 258 items,
    in source (alphabetical) order."""
    items = []
    for i in range(SRC_START, SRC_END):
        s = L[i].rstrip()
        if not s or s != s.lstrip(" ") or _in_table(i):
            continue
        if re.fullmatch(r"\d{1,3}", s.strip()):
            continue
        if not META_RE.match(s.strip()):
            continue
        prev = L[i - 1].strip()
        if re.match(r"^[a-z]", prev):
            name = re.sub(
                r"\s+", " ",
                (L[i - 2].strip() if i - 2 >= SRC_START else "") +
                " " + prev)
        else:
            name = prev
        if (not name or re.fullmatch(r"\d{1,3}", name)
                or name[0].islower()
                or name.endswith(".") or name.endswith(",")):
            continue
        acc = L[i].strip()
        j = i
        while j + 1 < SRC_END and _meta_continues(acc, L[j + 1]):
            j += 1
            acc = acc + " " + L[j].strip()
        items.append((name, i, j, acc))
    return items


def _parse_meta(meta: str) -> tuple:
    depth, idx = 0, -1
    for k, ch in enumerate(meta):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            idx = k
            break
    if idx < 0:
        raise ValueError(f"no top-level comma in meta: {meta!r}")
    typ = re.sub(r"\s+", " ", meta[:idx]).strip()
    rest = meta[idx + 1:].strip()
    requires = "Requires Attunement" in rest
    rar = re.sub(r"\(Requires\s+Attunement[^)]*\)", " ", rest)
    rar = re.sub(r"\s+", " ", rar).strip().rstrip(",")
    return typ, rar, requires


def oracle() -> list:
    """Cached list of (name, meta_start, meta_end, meta_text)."""
    if "items" not in _CACHE:
        _CACHE["items"] = detect(_lines())
    return _CACHE["items"]


def v2() -> dict:
    return json.loads(V2_FILE.read_text(encoding="utf-8"))


def _body_end(items: list, k: int) -> int:
    """Line index where items[k]'s body must end: the NEXT item's NAME line
    (meta_idx-1, or meta_idx-2 if that line is lowercase)."""
    L = _lines()
    if k + 1 < len(items):
        nmi = items[k + 1][1]
        if re.match(r"^[a-z]", L[nmi - 1].strip()):
            return nmi - 2
        return nmi - 1
    return SRC_END


def _oracle_charges(k: int) -> int:
    """Oracle charge count for items[k]: first fixed integer in the item's
    non-table prose, else 0."""
    L = _lines()
    name, mi, meta_end, _ = oracle()[k]
    end = _body_end(oracle(), k)
    for x in range(meta_end + 1, end):
        if _in_table(x):
            continue
        m = CHARGES_RE.search(re.sub(r"\s+", " ", _clean(L[x])))
        if m:
            return int(m.group(1))
    return 0


# ---------------------------------------------------------------------------
def test_01_envelope_and_count():
    """envelope is {license,values}; 258 items; license is CC-BY"""
    d = v2()
    assert set(d) == {"license", "values"}, f"top-level {set(d)}"
    lic = d["license"]["license"]
    assert isinstance(lic, list) and any(
        "Creative Commons" in p for p in lic), "license not CC-BY list"
    assert len(d["values"]) == SRC_COUNT, \
        f"expected {SRC_COUNT} records, got {len(d['values'])}"


def test_02_exact_v2_key_set_and_invariants():
    """every record has exactly the 8 v2 keys; name==key; weight==0; maxCharges==charges"""
    d = v2()["values"]
    bad = [k for k, r in d.items() if set(r) != EXPECTED_KEYS]
    assert not bad, f"records with wrong key set: {bad[:5]}"
    assert all(r["name"] == k for k, r in d.items()), "name field != key"
    assert all(r["weight"] == 0 for r in d.values()), "weight not 0"
    assert all(r["maxCharges"] == r["charges"] for r in d.values()), \
        "maxCharges != charges"
    assert all(isinstance(r["charges"], int) and r["charges"] >= 0
               for r in d.values()), "charges not a non-negative int"


def test_03_names_match_oracle_258():
    """built names == oracle-detected 258 names (incl. 2-line, tiered, wrap-meta)"""
    built = set(v2()["values"])
    oracled = {n for n, _, _, _ in oracle()}
    assert len(oracled) == SRC_COUNT, f"oracle found {len(oracled)}/{SRC_COUNT}"
    assert built == oracled, (
        f"only-in-built={sorted(built - oracled)[:6]} "
        f"only-in-oracle={sorted(oracled - built)[:6]}")
    for want in [
        "Amulet of Proof against Detection and Location",  # 2-line name
        "Ammunition, +1, +2, or +3", "Armor, +1, +2, or +3",
        "Shield, +1, +2, or +3", "Weapon, +1, +2, or +3",
        "Wand of the War Mage, +1, +2, or +3",
        # the five items whose wrapping weapon-qualifier meta the old
        # single-line META_RE dropped (regression guard for the 253->258 fix):
        "Dancing Sword", "Frost Brand", "Luck Blade",
        "Sword of Life Stealing", "Sword of Wounding",
    ]:
        assert want in built, f"missing 2024 name {want!r}"


def test_04_type_rarity_attunement_ground_source_meta():
    """type/rarity/requiresAttunement match the 2024 meta for all 258"""
    d = v2()["values"]
    items = oracle()
    bad = []
    for name, mi, meta_end, meta in items:
        typ, rar, req = _parse_meta(meta)
        r = d.get(name)
        if r is None:
            bad.append((name, "missing")); continue
        if r["type"] != typ:
            bad.append((name, f"type {r['type']!r}!={typ!r}"))
        if r["rarity"] != rar:
            bad.append((name, f"rarity {r['rarity']!r}!={rar!r}"))
        if r["requiresAttunement"] is not req:
            bad.append((name, f"att {r['requiresAttunement']}!={req}"))
    assert not bad, f"meta mismatches: {bad[:6]}"
    # Spot-check the multi-rarity / Artifact / Varies / bare-rarity cases.
    expect_rarity = {
        "Horn of Valhalla":
            "Rare (Silver or Brass), Very Rare (Bronze), or Legendary (Iron)",
        "Ammunition, +1, +2, or +3":
            "Uncommon (+1), Rare (+2), or Very Rare (+3)",
        "Dragon Orb": "Artifact",
        "Figurine of Wondrous Power": "Rarity Varies",
        "Amulet of Health": "Rare",
    }
    for name, want in expect_rarity.items():
        assert d[name]["rarity"] == want, \
            f"{name} rarity {d[name]['rarity']!r} != {want!r}"
    # 2024 Title Case for type (NOT the 2010s lowercasing).
    assert any(r["type"] == "Wondrous Item" for r in d.values()), \
        "expected 2024 'Wondrous Item' (Title Case)"
    assert all(r["type"] not in ("wondrous item", "wand", "armor", "weapon")
               for r in d.values()), "type was lowercased like 2010s"
    # attunement count grounded == metas with the clause
    oracle_att = sum(1 for n, mi, me, meta in items
                     if "Requires Attunement" in meta)
    built_att = sum(1 for r in d.values() if r["requiresAttunement"])
    assert built_att == oracle_att, \
        f"attunement {built_att} != grounded {oracle_att}"


def test_05_charges_ground_source():
    """charges match the source's first fixed-int count (44>0); die->0"""
    d = v2()["values"]
    items = oracle()
    bad = []
    for k, (name, mi, meta_end, meta) in enumerate(items):
        want = _oracle_charges(k)
        if d[name]["charges"] != want:
            bad.append((name, d[name]["charges"], want))
    assert not bad, f"charge mismatches: {bad[:8]}"
    # Die-based charge items have NO fixed integer -> 0.
    for name in ("Lantern of Revealing", "Nine Lives Stealer"):
        assert d[name]["charges"] == 0, \
            f"{name} die-based charges should be 0, got {d[name]['charges']}"
    # A few concrete positive counts grounded in the source.
    for name, want in (("Cloak of Invisibility", 3), ("Cube of Force", 10),
                       ("Horn of Blasting", 0)):
        assert d[name]["charges"] == want, \
            f"{name} charges {d[name]['charges']} != {want}"


def test_06_roster_delta_vs_2010s_balanced():
    """236=228shared+8dropped; 258=228shared+30added (exact name sets)"""
    global LEGACY
    legacy = set(json.loads(LEGACY.read_text(encoding="utf-8"))["values"])
    assert len(legacy) == LEGACY_COUNT, \
        f"2010s reference has {len(legacy)}, expected {LEGACY_COUNT}"
    built = set(v2()["values"])
    assert len(built) == SRC_COUNT
    shared = built & legacy
    added = built - legacy
    dropped = legacy - built
    assert len(shared) + len(dropped) == LEGACY_COUNT, \
        f"236 unbalanced: {len(shared)}+{len(dropped)}"
    assert len(shared) + len(added) == SRC_COUNT, \
        f"258 unbalanced: {len(shared)}+{len(added)}"
    assert dropped == DROPPED_2010S_ONLY, (
        f"dropped {len(dropped)} != pinned 8:\n"
        f"  only-in-2010s={sorted(dropped)}")
    assert len(added) == 30, f"added {len(added)} != 30: {sorted(added)}"
    # rename targets / new 2024 items must be present
    for want in ("Ammunition of Slaying", "Mysterious Deck", "Iron Bands",
                 "Potions of Healing", "Winged Boots", "Dragon Orb",
                 "Hat of Many Spells", "Gloves of Thievery"):
        assert want in built, f"expected 2024 item {want!r}"


def test_07_description_clean_no_artifacts():
    """no fused header / page-number / broken word-split residue; non-empty"""
    d = v2()["values"]
    hdr = [k for k, r in d.items() if "System Reference" in r["description"]]
    assert not hdr, f"fused running-header residue: {hdr[:5]}"
    page = [k for k, r in d.items()
            if re.search(r"[a-z)]\.\d{2,3}\b", r["description"])]
    assert not page, f"fused page-number residue: {page[:5]}"
    empty = [k for k, r in d.items() if not r["description"].strip()]
    assert not empty, f"empty descriptions: {empty[:5]}"
    # a genuine soft-hyphen word split ("word-" + next word on the same
    # fused line) would show "<letter>- <lowercase>" mid-paragraph; none
    # may remain after drop-and-fuse.
    split = [k for k, r in d.items()
             if re.search(r"[a-z]-\s+[a-z]", r["description"])]
    assert not split, f"broken hyphen word splits: {split[:5]}"
    # the one REAL compound hyphen must be present and correctly fused
    ft = d["Feather Token"]["description"]
    assert "50-foot-long" in ft and "50-footlong" not in ft, \
        "Feather Token '50-foot-long' not fused correctly"


def test_08_description_fragments_ground_source():
    """distinctive 2024 phrases present verbatim (case/apostrophe-insensitive)"""
    d = v2()["values"]

    def has(name: str, phrase: str) -> bool:
        h = re.sub(r"\s+", " ", d[name]["description"])
        h = h.lower().replace("’", "'")
        p = phrase.lower().replace("’", "'")
        return p in h

    facts = {
        "Adamantine Armor": "reinforced with adamantine",
        "Bag of Holding": "interior space considerably larger than its outside",
        "Wand of the War Mage, +1, +2, or +3":
            "bonus to spell attack rolls",
        # 2024 re-roll: "Constitution is 19" (2010s used "+2 to Constitution,
        # maximum 20"). Grounded against the 2024 source text.
        "Amulet of Health": "Constitution is 19 while you wear this amulet",
        "Figurine of Wondrous Power": "statuette",
        "Horn of Valhalla": "Berserker stat block",
    }
    for name, phrase in facts.items():
        assert has(name, phrase), \
            f"{name} description missing 2024 phrase {phrase!r}"
    # an embedded table row survives verbatim (plain text, no HTML)
    assert "1d100" in d["Mysterious Deck"]["description"], \
        "Mysterious Deck 1d100 table row missing"
    assert "<table" not in d["Mysterious Deck"]["description"], \
        "table rendered as HTML instead of plain text"


def test_09_idempotent_second_build():
    """re-running the builder yields a byte-identical file"""
    import subprocess
    # read current bytes, re-run builder, compare
    cur = V2_FILE.read_bytes()
    script = ROOT / "scripts" / "build_magic_items.py"
    r = subprocess.run([sys.executable, str(script)],
                       capture_output=True, text=True,
                       cwd=str(ROOT / "scripts"), check=True)
    assert r.returncode == 0, f"builder failed: {r.stderr[-500:]}"
    new = V2_FILE.read_bytes()
    assert cur == new, "builder is not idempotent (output changed)"


def test_10_build_report_documents_decisions():
    """build report documents count, charges, roster delta, prose repair"""
    assert REPORT.exists(), "build report missing"
    rep = json.loads(REPORT.read_text(encoding="utf-8"))
    assert rep.get("item_count") == 258, f"item_count {rep.get('item_count')}"
    joined = json.dumps(rep).lower()
    for token in ("charges", "roster", "attunement", "prose", "2010s"):
        assert token in joined, f"build report missing note about {token!r}"


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    if not V2_FILE.exists():
        print(f"  (no {V2_FILE.name} yet -- build_magic_items.py has not "
              f"produced output)")
        raise SystemExit(1)
    tests = [
        test_01_envelope_and_count,
        test_02_exact_v2_key_set_and_invariants,
        test_03_names_match_oracle_258,
        test_04_type_rarity_attunement_ground_source_meta,
        test_05_charges_ground_source,
        test_06_roster_delta_vs_2010s_balanced,
        test_07_description_clean_no_artifacts,
        test_08_description_fragments_ground_source,
        test_09_idempotent_second_build,
        test_10_build_report_documents_decisions,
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
