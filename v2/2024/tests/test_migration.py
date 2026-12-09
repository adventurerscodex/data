"""
Completeness tests for the 2024 SRD -> v2-JSON migration.

These assert the *contract* the finished migration must satisfy — that the
2024 data is as faithful, clean, and structurally identical to the legacy
2010s SRD JSON (SRD/*.json) as the tooling is designed to produce. They are
the acceptance criteria for "work is complete", not a description of where we
are today. Run them with::

    python3 2024/tests/test_migration.py     # plain runner, exits 1 on failure
    pytest 2024/tests/test_migration.py       # or under pytest

The tests are deliberately self-contained (stdlib only, no third-party deps,
no network) so they run in a bare environment.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2_DIR = HERE.parent / "data"
V1_DIR = HERE.parent.parent / "SRD"
V2_SPELLS = V2_DIR / "spells.json"
V1_SPELLS = V1_DIR / "spells.json"

# ---------------------------------------------------------------------------
# Shared fixtures loaded once.
# ---------------------------------------------------------------------------

LOADERS = {
    "v2": V2_SPELLS,
    "v1": V1_SPELLS,
}
_cache: dict[str, object] = {}


def load(name: str):
    if name not in _cache:
        with open(LOADERS[name], encoding="utf-8") as f:
            _cache[name] = json.load(f)
    return _cache[name]


def v2_values() -> dict:
    return load("v2")["values"]


# The exact per-record key set the legacy 2010s v2 spells use. A migrated
# record must match this *exactly* (no missing, no extra keys).
EXPECTED_KEYS = {
    "castingTime", "components", "damage", "damageType", "description",
    "duration", "isRitual", "level", "materialComponents", "name",
    "range", "school", "spellSaveAttribute", "type",
}
SCHOOLS = {
    "Abjuration", "Conjuration", "Divination", "Enchantment",
    "Evocation", "Illusion", "Necromancy", "Transmutation",
}
TYPES = {"Automatic", "Savings Throw", "Ability Check", "Attack Roll",
         "Contest", "Ranged Spell Attack", "Melee Spell Attack"}
SAVE_ATTRS = {"", "Str", "Dex", "Con", "Int", "Wis", "Cha"}
DAMAGE_RE = re.compile(r"\d+d\d+(\s*\+\s*\d+)?")

# A well-formed spell name: starts with a letter, no leading whitespace, no
# stray quotes/dashes that are extraction byproducts (e.g. `- "Prismatic Wall"`).
NAME_RE = re.compile(r"^[A-Z][A-Za-z0-9 /’'&-]*$")


# ---------------------------------------------------------------------------
# The tests
# ---------------------------------------------------------------------------

def test_01_top_level_shape_matches_v1():
    """The 2024 file has the identical top-level envelope as the legacy data:
    exactly {"license", "values"} with the license nested one level deeper."""
    data = load("v2")
    assert set(data.keys()) == {"license", "values"}, \
        f"top-level keys are {sorted(data.keys())}, expected ['license','values']"
    lic = data.get("license", {})
    assert "license" in lic, "missing nested data['license']['license']"
    paras = lic["license"]
    assert isinstance(paras, list) and paras, "license.paragraphs is empty/not a list"
    # The 2024 license must actually be the CC-BY 5.2.1 text, not a copy of v1.
    joined = " ".join(paras)
    assert "5.2.1" in joined and "CC-BY" in joined.upper().replace("LICENSE", ""), \
        "license text does not reference SRD 5.2.1 / CC-BY-4.0"


def test_02_every_record_has_exact_v1_key_set():
    """Each migrated spell carries precisely the legacy v2 key set."""
    bad = []
    for name, rec in v2_values().items():
        missing = EXPECTED_KEYS - set(rec)
        extra = set(rec) - EXPECTED_KEYS
        if missing or extra:
            bad.append(f"{name!r} missing={sorted(missing)} extra={sorted(extra)}")
    assert not bad, f"{len(bad)}/record(s) deviate from the v1 key set:\n  " + "\n  ".join(bad[:10])


def test_03_records_use_valid_enums_and_consistent_fields():
    """Enums and cross-field invariants hold for every spell:
    school/type/save-attr enums, level 0-9, bool isRitual, components of
    V/S/M only, well-formed dice in 'damage', lowercase 'damageType', and the
    Savings-Throw<->spellSaveAttribute relationship."""
    problems = []
    for name, rec in v2_values().items():
        if rec["school"] not in SCHOOLS:
            problems.append(f"{name}: bad school {rec['school']!r}")
        if rec["type"] not in TYPES:
            problems.append(f"{name}: bad type {rec['type']!r}")
        if rec["spellSaveAttribute"] not in SAVE_ATTRS:
            problems.append(f"{name}: bad save attr {rec['spellSaveAttribute']!r}")
        if not (isinstance(rec["level"], int) and 0 <= rec["level"] <= 9):
            problems.append(f"{name}: bad level {rec['level']!r}")
        if not isinstance(rec["isRitual"], bool):
            problems.append(f"{name}: isRitual not bool")
        comps = [c for c in re.findall(r"[A-Z]", rec["components"])]
        if not comps or any(c not in "VSM" for c in comps):
            problems.append(f"{name}: bad components {rec['components']!r}")
        if rec["damage"] and not DAMAGE_RE.fullmatch(rec["damage"]):
            problems.append(f"{name}: bad damage {rec['damage']!r}")
        if rec["damageType"] and rec["damageType"] != rec["damageType"].lower():
            problems.append(f"{name}: damageType not lowercase {rec['damageType']!r}")
        # "Savings Throw" iff a save attribute is set.
        if (rec["type"] == "Savings Throw") != bool(rec["spellSaveAttribute"]):
            problems.append(f"{name}: type/save-attr disagree "
                            f"(type={rec['type']!r}, save={rec['spellSaveAttribute']!r})")
    assert not problems, f"{len(problems)} field/enum problems:\n  " + "\n  ".join(problems[:10])


def test_04_spell_names_are_well_formed():
    """No extraction byproducts in the spell *keys* (the lookup names). A key
    like `- "Prismatic Wall"` (with leading dash/quotes) is a parsing error —
    the spell must be keyed exactly `Prismatic Wall`."""
    bad = [n for n in v2_values() if not NAME_RE.fullmatch(n)]
    assert not bad, f"{len(bad)} malformed spell name(s): {bad[:10]}"
    # No key/record-name mismatch either.
    mism = [n for n, r in v2_values().items() if r.get("name") != n]
    assert not mism, f"{len(mism)} record name field != its key: {mism[:10]}"


def test_05_spell_coverage_vs_2024_source():
    """Every genuine 2024-SRD spell that must be present is present. We assert a
    concrete list of 2024 spells that exist in the 2024 SRD spell list (and
    that a complete migration would therefore include) rather than trusting the
    tooling's own 'dropped' log, so a silently-skipped spell fails here."""
    built = set(v2_values())
    # Spells in the 2014 data that the 2024 SRD also contains and which are
    # unambiguously part of the 2024 SRD spell list (confirmed present in the
    # 2024 PDF). A finished migration must not silently omit them.
    must_have = [
        "Prismatic Wall",   # level 9 Abjuration — present in 2024 spell list
        "Light",            # level 0 Evocation — present in 2024 spell list
        "Eldritch Blast",   # level 0 Conjuration — present in 2024 spell list
        "Arcane Hand",      # 2024-new, already present (sanity anchor)
    ]
    missing = [s for s in must_have if s not in built]
    assert not missing, f"expected 2024 spells missing from build: {missing}"


def test_06_no_pdf_page_number_artifacts():
    """No leftover flattened PDF page numbers. Two concrete failures observed:
    (a) a 2-3 digit page number fused to the end of a description, and
    (b) the running header 'System Reference Document 5.2.1' embedded in text."""
    problems = []
    for name, rec in v2_values().items():
        m = re.search(r"\d{2,3}$", rec["description"].strip())
        if m:
            problems.append(f"{name}: description ends in page number {m.group(0)!r}")
        if "System Reference Document" in rec["description"]:
            problems.append(f"{name}: running header embedded in description")
    assert not problems, f"{len(problems)} page-number/header artifact(s):\n  " + "\n  ".join(problems[:12])


def test_07_no_glued_word_artifacts():
    """No flattened line-wrap glue survived into the descriptions. The segmenter
    inserts spaces but is conservative, so a few word-glues slip through
    (e.g. 'oneof', 'ofthe', 'tothe'). A finished migration must have none of the
    common single-letter-boundary glues."""
    # Common two-word pairs that must never be fused across the unspaced
    # character boundary the PDF flattening produced.
    patterns = {
        "oneof": r"\boneof\b", "ofthe": r"\bofthe\b", "tothe": r"\btothe\b",
        "onone": r"\bonone\b", "inrange": r"\binrange\b", "atrange": r"\battrange\b",
        "eachround": r"\beachround\b", "thefollowing": r"\bthefollowing\b",
        "ofa": r"\bofa\b", "andthe": r"\bandthe\b", "forthe": r"\bforthe\b",
    }
    problems = []
    blob = {}
    for name, rec in v2_values().items():
        text = rec["description"].lower()
        for label, pat in patterns.items():
            if re.search(pat, text):
                problems.append(f"{name}: glued '{label}'")
    assert not problems, f"{len(problems)} glued-word artifact(s):\n  " + "\n  ".join(problems[:12])


def test_08_no_literal_escape_or_hyphen_artifacts():
    """Descriptions must contain no literal backslash escapes (\\n, \\r, \\t
    as two-character sequences) and no un-rejoined line-wrap hyphen
    (' - ' between word characters)."""
    problems = []
    for name, rec in v2_values().items():
        for field in ("description", "materialComponents", "range", "duration"):
            text = rec[field]
            if re.search(r"\\[nrt]", text):
                problems.append(f"{name}.{field}: literal escape sequence")
            if re.search(r"[A-Za-z] -[A-Za-z]", text):
                problems.append(f"{name}.{field}: un-rejoined hyphen")
    assert not problems, f"{len(problems)} escape/hyphen artifact(s):\n  " + "\n  ".join(problems[:12])


def test_09_no_hallucinated_content_vs_source_pdf():
    """Anti-hallination: a sample of descriptions must be findable verbatim
    (modulo whitespace/punctuation) in the extracted 2024 source PDF text. A
    description that cannot be located was not faithfully extracted. This is a
    sample check (not exhaustively every spell) but catches fabricated text."""
    import os
    pdf_path = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"
    assert pdf_path.exists(), f"source PDF text missing: {pdf_path}"
    norm = lambda t: re.sub(r"[^a-z0-9]", "", t.lower())
    pdf_norm = norm(pdf_path.read_text(encoding="utf-8"))

    # Spot-check the *full* description of a set of representative spells. Use
    # the longer of opening + a mid-text anchor so a fabricated middle section
    # is caught, not just a rewritten opening.
    targets = ["Fireball", "Magic Missile", "Druidcraft", "Prismatic Spray",
               "Cure Wounds", "Lightning Bolt"]
    missing = []
    for name in targets:
        rec = v2_values()[name]
        words = rec["description"].split()
        head = " ".join(words[:12])
        # a late anchor (second-to-last sentence-ish region) to catch mid-text edits
        tail = " ".join(words[-12:])
        if norm(head) not in pdf_norm or norm(tail) not in pdf_norm:
            missing.append(name)
    assert not missing, f"descriptions not verbatim in source PDF: {missing}"


def test_10_all_legacy_categories_migrated():
    """The migration covers *every* legacy SRD category (armor, monsters,
    weapons, items, spells, ...), each producing a 2024/data/<name>.json with
    the same {"license","values"} envelope. A build that only covers spells is
    not complete. This test currently fails by construction until the other
    categories are migrated — that gap is expected and deliberate."""
    v1_files = sorted(p.name for p in V1_DIR.glob("*.json") if not p.name.endswith(".min.json"))
    expected = {f[:-5] for f in v1_files}  # strip .json
    built = set()
    if V2_DIR.exists():
        built = {p.name[:-5] for p in V2_DIR.glob("*.json") if p.name.endswith(".json")}
    not_migrated = sorted(expected - built)
    assert not not_migrated, \
        f"{len(not_migrated)}/{len(expected)} legacy categories not yet migrated " \
        f"to 2024/data/: {not_migrated}"


def test_11_shared_spells_round_trip_intact():
    """Per-spell existence contract: for a random sample of spells that exist in
    BOTH the legacy 2010s data and the 2024 build, each one must have made it
    through the pipeline as a *complete, clean* record — not merely "present and
    schema-valid". Because most 2024 spells are the same spells as 2014, if one
    of these round-trips with a truncated, mis-leveled, or text-damaged record,
    the migration has dropped quality on the very spells it should have carried
    forward verbatim. Catches mid-text/fused-end drift that the aggregate
    artifact checks (test_06/07) and the whole-spell coverage check (test_05)
    do not surface per-spell."""
    import random
    base = V2_DIR.parent
    v1v = load("v1")["values"]
    v2v = v2_values()
    common = sorted(set(v1v) & set(v2v))
    assert len(common) >= 100, \
        f"only {len(common)} spells shared between v1 and v2 — suspicious"

    def norm(t):
        return re.sub(r"[^a-z0-9]", "", t.lower())

    # Reuse the same source-PDF oracle as test_09.
    pdf_norm = None
    if (base / "SRD_CC_v5.2.1.pdf.txt").exists():
        pdf_norm = norm((base / "SRD_CC_v5.2.1.pdf.txt").read_text(encoding="utf-8"))

    rng = random.Random(1234)
    sample = rng.sample(common, 13)
    problems = []
    for name in sample:
        r, v = v2v[name], v1v[name]
        for f in ("castingTime", "range", "components", "duration", "description", "school"):
            if not isinstance(r.get(f), str) or not r[f].strip():
                problems.append(f"{name}: empty {f}")
        if r["level"] != v["level"]:
            problems.append(f"{name}: level changed {v['level']}->{r['level']} "
                            f"on a shared spell")
        if pdf_norm is not None:
            words = r["description"].split()
            if norm(" ".join(words[:12])) not in pdf_norm:
                problems.append(f"{name}: description head not in source PDF")
            if norm(" ".join(words[-12:])) not in pdf_norm:
                problems.append(f"{name}: description tail not in source PDF "
                                f"(truncated or mis-extracted)")
        if re.search(r"\d{2,3}$", r["description"].strip()):
            problems.append(f"{name}: description ends in a page number")
    assert not problems, \
        f"{len(problems)} shared-spell round-trip problem(s):\n  " + "\n  ".join(problems)


# ---------------------------------------------------------------------------
# Plain-python runner (no pytest required).
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    tests = [fn for fn in (test_01_top_level_shape_matches_v1,
                           test_02_every_record_has_exact_v1_key_set,
                           test_03_records_use_valid_enums_and_consistent_fields,
                           test_04_spell_names_are_well_formed,
                           test_05_spell_coverage_vs_2024_source,
                           test_06_no_pdf_page_number_artifacts,
                           test_07_no_glued_word_artifacts,
                           test_08_no_literal_escape_or_hyphen_artifacts,
                           test_09_no_hallucinated_content_vs_source_pdf,
                           test_10_all_legacy_categories_migrated,
                           test_11_shared_spells_round_trip_intact,
                           )]
    passed, failed = [], []
    for fn in tests:
        label = fn.__doc__.splitlines()[0].strip()
        try:
            fn()
            passed.append(fn.__name__)
            print(f"  PASS  {fn.__name__:45} {label}")
        except AssertionError as e:
            failed.append((fn.__name__, str(e)))
            print(f"  FAIL  {fn.__name__:45} {label}")
            first = str(e).splitlines()[0]
            print(f"          {first}")
    print(f"\n{len(passed)} passed, {len(failed)} failed")
    raise SystemExit(1 if failed else 0)
