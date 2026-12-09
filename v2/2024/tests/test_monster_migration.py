"""
Completeness tests for the 2024 SRD -> v2-JSON migration of *monsters*
(2024/data/monsters.json), mirroring the approach of test_migration.py.

These assert the *contract* the finished migration must satisfy. The
concrete facts -- names, armor class, ability scores -- are verified
against the 2024 source PDF itself (SRD_CC_v5.2.1.pdf.txt), NOT against
the legacy files, because the 2024 SRD deliberately changed many monster
statistics (e.g. Pit Fiend AC 19 -> 21, Lich AC 17 -> 20). Descriptions
use the 2024 wording, so they get structure + artifact + spot-check
coverage rather than text equality.

The section of the flat extraction "Monsters A-Z" (line 25358 through
the Wolf block at ~35321) contains exactly 330 stat blocks; each block
starts with a name line followed by a size/type/alignment line and
contains an "AC n" line and a "MOD SAVE" two-row ability grid. The
source-oracle parser below re-derives that from the PDF text on every
run, independently of scripts/, so a build that fabricates or mangles a
stat is caught here.

Run with::

    python3 2024/tests/test_monster_migration.py
    pytest 2024/tests/test_monster_migration.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2_DIR = HERE.parent / "data"
V1_DIR = HERE.parent.parent / "SRD"           # v2/SRD -- the v2-format reference
V2_MONSTERS = V2_DIR / "monsters.json"
V1_MONSTERS = V1_DIR / "monsters.json"
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"

# The exact per-record key set the v2-format reference monsters carry.
# A migrated 2024 record must match this *exactly* (no missing, no extra).
EXPECTED_KEYS = {
    "abilityScores", "alignment", "armorClass", "challenge",
    "conditionImmunities", "damageImmunities", "damageResistances",
    "damageVulnerabilities", "description", "experience", "hitPoints",
    "languages", "maxHitPoints", "name", "savingThrows", "senses",
    "size", "skills", "speed", "type",
}
ABILITIES = {"strength", "dexterity", "constitution",
             "intelligence", "wisdom", "charisma"}
SIZES = {"Tiny", "Small", "Medium", "Large", "Huge", "Gargantuan"}
TYPES = {"Aberration", "Beast", "Celestial", "Construct", "Dragon",
         "Elemental", "Fey", "Fiend", "Giant", "Humanoid", "Monstrosity",
         "Ooze", "Plant", "Undead"}
ALIGNMENTS = {
    "Unaligned", "Neutral", "Neutral Good", "Neutral Evil",
    "Lawful Good", "Lawful Neutral", "Lawful Evil",
    "Chaotic Good", "Chaotic Neutral", "Chaotic Evil",
    "Any Alignment", "Any Evil Alignment", "Any Good Alignment",
    "Any Non-Good Alignment", "Any Non-Lawful Alignment",
    "Any Chaotic Alignment", "Any Lawful Alignment",
    "Any Neutral Alignment", "Any Non-Evil Alignment",
    "Any Non-Chaotic Alignment", "Any Non-Neutral Alignment",
}
CHALLENGE_RE = re.compile(r"^\d+(\.\d+)?/\d+$|^\d+$")
HP_RE = re.compile(r"^(\d+) \((\d+d\d+)(?: ([+-] \d+))?\)$")
SAVE_RE = re.compile(r"^(?: (?:Str|Dex|Con|Int|Wis|Cha) [+-]\d+)+$")
NAME_RE = re.compile(r"^[A-Z][A-Za-z0-9 /'’&\-]*$")

# The 2024 SRD "Monsters A-Z" section spans these physical lines of the
# flat extraction (verified: 'Monsters A–Z' heading .. end of Wolf block).
SRC_START, SRC_END = 25358, 35322
SRC_BLOCK_COUNT = 330   # count of stat blocks in that section


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

_cache: dict[str, object] = {}


def load(name: str):
    if name not in _cache:
        with open(
            {"v2": V2_MONSTERS, "v1": V1_MONSTERS}[name], encoding="utf-8"
        ) as f:
            _cache[name] = json.load(f)
    return _cache[name]


def v2_values() -> dict:
    return load("v2")["values"]


def _norm_space(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


# ---------------------------------------------------------------------------
# Independent source PDF oracle
# ---------------------------------------------------------------------------

_SIZE_RE = re.compile(r"^(Tiny|Small|Medium|Large|Huge|Gargantuan)\b")
_AB_CELL = re.compile(
    r"([sS]tr|[dD]ex|[cC]on|[iI]nt|[wW][iI][sS]|[cC][hH][aA])"
    r"[\s\t]*(\d{1,2})\s*([+−-])\s*(\d+)(?:\s+([+−-])\s*(\d+))?"
)
_AB_KEY = {"str": "Str", "dex": "Dex", "con": "Con", "int": "Int",
           "wis": "Wis", "cha": "Cha"}

# A block is a name line (Title-case word run) immediately followed by a
# size line ("Medium Beast, Unaligned" / "Small Swarm of Tiny Beasts, ...").
_HEADER_RE = re.compile(r"^[A-Z][A-Za-z0-9 /'’\-]*$")


def _source_lines() -> list:
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    return lines[SRC_START:SRC_END]


def parse_source_oracle() -> dict:
    """Re-derive {name: {ac, scores, saves}} from the flat PDF text.

    `saves` maps ability -> saving-throw modifier for the cells whose
    third column (save mod) differs from the second column (ability mod),
    i.e. the proficient saves in the 2024 grid.
    """
    sec = _source_lines()
    headers = [
        n for n in range(len(sec) - 1)
        if _HEADER_RE.match(sec[n].strip())
        and _SIZE_RE.match(sec[n + 1].strip())
    ]
    if len(headers) != SRC_BLOCK_COUNT:
        raise AssertionError(
            f"source oracle found {len(headers)} stat blocks, expected "
            f"{SRC_BLOCK_COUNT} -- the flat PDF extraction changed; re-pin "
            f"SRC_START/SRC_END/SRC_BLOCK_COUNT"
        )
    out: dict = {}
    for i, h in enumerate(headers):
        end = headers[i + 1] if i + 1 < len(headers) else len(sec)
        blk = sec[h:end]
        name = sec[h].strip()
        if name in out:
            raise AssertionError(f"duplicate stat block name {name!r}")

        ac = None
        for line in blk[:5]:
            m = re.match(r"AC (\d+)", line.strip())
            if m:
                ac = int(m.group(1))
                break

        scores: dict = {}
        saves: dict = {}
        for j, line in enumerate(blk):
            if line.strip().startswith("MOD SAVE"):
                for nxt in blk[j + 1:j + 3]:
                    for m in _AB_CELL.finditer(nxt):
                        key = _AB_KEY[m.group(1).lower()]
                        sign = "-" if m.group(3) == "−" else "+"
                        modifier = int(sign + str(m.group(4)))
                        scores.setdefault(key, int(m.group(2)))
                        if m.group(5) is not None:
                            ssign = "-" if m.group(5) == "−" else "+"
                            save = int(ssign + str(m.group(6)))
                            # proficient iff save mod differs from ability mod
                            if save != modifier:
                                saves.setdefault(key, save)
                break
        out[name] = {"ac": ac, "scores": scores, "saves": saves}
    return out


def oracle() -> dict:
    if "oracle" not in _cache:
        _cache["oracle"] = parse_source_oracle()
    return _cache["oracle"]


# ---------------------------------------------------------------------------
# The tests
# ---------------------------------------------------------------------------

def test_01_top_level_shape_matches_v2():
    """Same {'license','values'} envelope as the v2 reference, and the
    license is the CC-BY 5.2.1 text, not a copy of older boilerplate."""
    data = load("v2")
    assert set(data.keys()) == {"license", "values"}, \
        f"top-level keys are {sorted(data.keys())}"
    paras = data["license"]["license"]
    assert isinstance(paras, list) and paras
    joined = " ".join(paras)
    assert "5.2.1" in joined and "CC-BY" in joined.upper().replace("LICENSE", "")


def test_02_every_record_has_exact_v2_key_set():
    """Every record carries exactly the v2 reference key set (18 keys incl.
    maxHitPoints)."""
    bad = []
    for name, rec in v2_values().items():
        missing = EXPECTED_KEYS - set(rec)
        extra = set(rec) - EXPECTED_KEYS
        if missing or extra:
            bad.append(f"{name!r} missing={sorted(missing)} extra={sorted(extra)}")
    assert not bad, \
        f"{len(bad)}/record(s) deviate from the v2 key set:\n  " + "\n  ".join(bad[:10])


def test_03_records_use_valid_enums_and_invariants():
    """Enums, invariants, and formatting rules hold per record:"""
    problems = []
    for name, rec in v2_values().items():
        if rec["alignment"] not in ALIGNMENTS:
            problems.append(f"{name}: bad alignment {rec['alignment']!r}")
        if rec["size"] not in SIZES:
            problems.append(f"{name}: bad size {rec['size']!r}")
        t = rec["type"]
        if not (t in TYPES or t.startswith("Swarm Of ")):
            problems.append(f"{name}: bad type {t!r}")
        if not (isinstance(rec["armorClass"], int) and 1 <= rec["armorClass"] <= 30):
            problems.append(f"{name}: bad armorClass {rec['armorClass']!r}")
        if not CHALLENGE_RE.fullmatch(rec["challenge"]):
            problems.append(f"{name}: bad challenge {rec['challenge']!r}")
        if not (isinstance(rec["experience"], int) and rec["experience"] >= 0):
            problems.append(f"{name}: bad experience {rec['experience']!r}")
        # ability scores: exactly the six names, ints in 1..30, fixed order
        abs_ = rec["abilityScores"]
        want = ["strength", "dexterity", "constitution", "intelligence",
                "wisdom", "charisma"]
        gotnames = [a.get("name") for a in abs_]
        if gotnames != want:
            problems.append(f"{name}: abilityScores names {gotnames}")
        else:
            for a in abs_:
                if not isinstance(a.get("value"), int) or not (1 <= a["value"] <= 30):
                    problems.append(f"{name}: bad {a['name']} {a.get('value')!r}")
        # hitPoints string + maxHitPoints: "19 (3d8 + 6)" / 19
        m = HP_RE.fullmatch(rec["hitPoints"])
        if not m:
            problems.append(f"{name}: bad hitPoints {rec['hitPoints']!r}")
        elif rec["maxHitPoints"] != int(m.group(1)):
            problems.append(
                f"{name}: maxHitPoints {rec['maxHitPoints']} != "
                f"hitPoints lead {m.group(1)}")
        # derived fields must be strings; savingThrows '' or 'Abbr +n' list
        for f in ("savingThrows", "skills", "senses", "languages", "speed",
                  "damageImmunities", "damageResistances",
                  "damageVulnerabilities", "conditionImmunities"):
            if not isinstance(rec[f], str):
                problems.append(f"{name}: {f} not a string")
        st = rec["savingThrows"].strip()
        if st and not (SAVE_RE.match(" " + st.replace(", ", " "))):
            problems.append(f"{name}: bad savingThrows {st!r}")
        if rec["name"] != name:
            problems.append(f"{name}: name field mismatch {rec['name']!r}")
    assert not problems, \
        f"{len(problems)} field/enum problems:\n  " + "\n  ".join(problems[:10])


def test_04_all_source_stat_blocks_built_and_named_well():
    """Exactly the 2024 source's 330 stat blocks are built, each keyed by
    a clean name (no dash/quote extraction byproducts), and the key set
    equals the source's name set (in both directions via test_05/06)."""
    v2 = v2_values()
    src = oracle()
    assert len(v2) == len(src) == SRC_BLOCK_COUNT, \
        f"built {len(v2)} monsters but source has {len(src)} stat blocks"
    bad = [n for n in v2 if not NAME_RE.fullmatch(n)]
    assert not bad, f"{len(bad)} malformed name key(s): {bad[:10]}"
    missing = sorted(set(src) - set(v2))
    assert not missing, \
        f"{len(missing)} source stat block(s) missing from build: {missing[:10]}"


def test_05_monster_name_coverage_vs_2010s():
    """Spot-check per the request: most 2010s monster names should
    survive into the 2024 build (modulo 2024's deliberate roster changes
    and apostrophe style); a concrete list of v1 anchors that the 2024
    SRD still contains must be present, and a list of monsters the 2024
    SRD genuinely dropped (verified absent from the PDF) must NOT
    appear -- their absence is correct, not a loss."""
    v1 = load("v1")["values"]
    v2 = v2_values()
    ap = lambda s: s.replace("’", "'").replace("‘", "'")
    v1n = {ap(n) for n in v1}
    v2n = {ap(n) for n in v2}
    shared = v1n & v2n
    assert len(shared) >= 280, \
        f"only {len(shared)} v1 names shared with 2024 build -- suspicious"
    must_have = [
        # v1 staples still in the 2024 SRD (present in the source PDF)
        "Aboleth", "Tarrasque", "Pit Fiend", "Ape", "Wolf", "Hill Giant",
        "Troll", "Behir", "Black Pudding", "Sphinx of Lore",
        # 2024-new monsters with no v1 counterpart
        "Axe Beak", "Will-o’-Wisp" if "Will-o’-Wisp" in v2 else "Will-o'-Wisp",
    ]
    missing = [m for m in must_have if ap(m) not in v2n]
    assert not missing, f"expected monsters missing from build: {missing}"
    # Genuinely dropped by the 2024 SRD (0 occurrences as stat blocks in
    # the source) -- a 'complete' build must not resurrect them.
    dropped = ["Goblin", "Orc", "Minotaur", "Centaur", "Azer", "Bugbear"]
    assert not (set(dropped) & v2n), f"dropped-in-2024 monsters present: " \
        f"{sorted(set(dropped) & v2n)}"


def test_06_ac_and_ability_scores_match_source_pdf():
    """The concrete facts: for EVERY built monster, armor class and all
    six ability scores must equal what this test's independent parser
    reads off the source PDF. The 2024 SRD re-rolled many stats versus
    the 2010s data (50 shared monsters have a different AC), so v1
    equality would be the WRONG oracle here, and it is not used."""
    src = oracle()
    problems = []
    for name, rec in v2_values().items():
        s = src.get(name)
        if s is None:
            problems.append(f"{name}: not in source oracle")
            continue
        if rec["armorClass"] != s["ac"]:
            problems.append(
                f"{name}: AC {rec['armorClass']} != source {s['ac']}")
        keymap = {"strength": "Str", "dexterity": "Dex",
                  "constitution": "Con", "intelligence": "Int",
                  "wisdom": "Wis", "charisma": "Cha"}
        for a in rec["abilityScores"]:
            key = keymap[a["name"]]
            want = s["scores"].get(key)
            if want != a["value"]:
                problems.append(
                    f"{name}: {key} {a['value']} != source {want}")
    assert not problems, \
        f"{len(problems)} stat mismatch(es) vs source PDF:\n  " \
        + "\n  ".join(problems[:15])


def test_07_monster_count_and_shared_anchors_vs_2010s():
    """Sanity/spot-check on the overall shape of the migration: the 2024
    build must be a plausible roster (a few hundred monsters, not an
    accidental near-empty or bloated set) and must carry the majority of
    the 2010s names. Exact equality-with-v1 is deliberately NOT asserted:
    the 2024 SRD adds ~48 and drops ~41 named monsters, and re-rolls many
    stats, so the 2010s file is context, not an oracle (see test_06)."""
    v1 = load("v1")["values"]
    v2 = v2_values()
    assert 250 <= len(v2) <= 420, \
        f"built {len(v2)} monsters, outside a plausible range"
    ap = lambda s: s.replace("’", "'").replace("‘", "'")
    v1n, v2n = {ap(n) for n in v1}, {ap(n) for n in v2}
    shared = v1n & v2n
    # The 2024 SRD shares most of the 2010s roster; a migration that
    # dropped most legacy names has clearly gone wrong.
    assert len(shared) >= 0.8 * min(len(v1n), len(v2n)), \
        f"only {len(shared)}/{min(len(v1n), len(v2n))} 2010s names carried " \
        f"forward -- check for a parsing/collation failure"


def test_08_no_extraction_artifacts():
    """No flattened page numbers (description ending in a 3-digit number),
    no running header embedded in text, no literal escape sequences, and
    no common single-boundary word glues, in any string field."""
    patterns = {
        "oneof": r"\boneof\b", "ofthe": r"\bofthe\b", "tothe": r"\btothe\b",
        "inthe": r"\binthe\b", "ofa": r"\bofa\b", "andthe": r"\bandthe\b",
        "forthe": r"\bforthe\b", "acreature": r"\bacreature\b",
        "thefollowing": r"\bthefollowing\b", "eachround": r"\beachround\b",
    }
    fields = ("description", "damageImmunities", "damageResistances",
              "damageVulnerabilities", "conditionImmunities", "senses",
              "languages", "savingThrows", "skills", "speed")
    problems = []
    for name, rec in v2_values().items():
        desc = rec["description"].strip()
        m = re.search(r"\d{2,3}$", desc)
        if m:
            problems.append(f"{name}: description ends in '{m.group(0)}'")
        if "System Reference Document" in desc:
            problems.append(f"{name}: running header in description")
        for f in fields:
            text = rec[f]
            if re.search(r"\\[nrt]", text):
                problems.append(f"{name}.{f}: literal escape sequence")
            for label, pat in patterns.items():
                if re.search(pat, text.lower()):
                    problems.append(f"{name}.{f}: glued '{label}'")
    assert not problems, \
        f"{len(problems)} artifact(s):\n  " + "\n  ".join(problems[:12])


def test_09_descriptions_grounded_in_source_pdf():
    """Anti-hallination: for a sample of monsters the head and tail of
    the description must be findable verbatim (modulo whitespace) in the
    flat 2024 source text. Catches fabricated or truncated text."""
    pdf_norm = _norm(PDF_TXT.read_text(encoding="utf-8"))
    targets = ["Aboleth", "Wolf", "Hill Giant", "Troll", "Pit Fiend",
               "Tarrasque", "Axe Beak", "Giant Ape", "Balor", "Basilisk"]
    v2 = v2_values()
    missing = []
    for name in targets:
        if name not in v2:
            continue
        words = v2[name]["description"].split()
        head = " ".join(words[:12])
        tail = " ".join(words[-12:])
        if _norm(head) not in pdf_norm or _norm(tail) not in pdf_norm:
            missing.append(name)
    assert not missing, f"descriptions not grounded in source PDF: {missing}"


def test_10_license_and_name_envelope_complete():
    """Every record's name field equals its key and the values dict is
    keyed uniquely (guaranteed by JSON), plus the license block parses --
    the same shape contract build_spells.py establishes for spells."""
    mism = [n for n, r in v2_values().items() if r.get("name") != n]
    assert not mism, f"{len(mism)} record name field != its key: {mism[:10]}"


# ---------------------------------------------------------------------------
# Plain-python runner (no pytest required).
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if not V2_MONSTERS.exists():
        print(f"  (no {V2_MONSTERS.relative_to(HERE.parent)} yet -- "
              f"build_monsters.py has not produced output)")
        raise SystemExit(1)
    tests = [fn for fn in (
        test_01_top_level_shape_matches_v2,
        test_02_every_record_has_exact_v2_key_set,
        test_03_records_use_valid_enums_and_invariants,
        test_04_all_source_stat_blocks_built_and_named_well,
        test_05_monster_name_coverage_vs_2010s,
        test_06_ac_and_ability_scores_match_source_pdf,
        test_07_monster_count_and_shared_anchors_vs_2010s,
        test_08_no_extraction_artifacts,
        test_09_descriptions_grounded_in_source_pdf,
        test_10_license_and_name_envelope_complete,
    )]
    passed, failed = [], []
    for fn in tests:
        label = fn.__doc__.splitlines()[0].strip()
        try:
            fn()
            passed.append(fn.__name__)
            print(f"  PASS  {fn.__name__:50} {label}")
        except AssertionError as e:
            failed.append((fn.__name__, str(e)))
            print(f"  FAIL  {fn.__name__:50} {label}")
            print(f"          {str(e).splitlines()[0]}")
    print(f"\n{len(passed)} passed, {len(failed)} failed")
    raise SystemExit(1 if failed else 0)
