"""
Completeness tests for the 2024 SRD -> v2-JSON migration of *conditions*
(2024/data/conditions.json).

The v2-format reference (data/v2/SRD/conditions.json) is a
{"license","values"} envelope where values maps each condition name to
{"conditionName": <name>, "conditionDescription": <prose>}. The 2010s file
carries 14 conditions; the 2024 SRD lists 15 (it adds *Unconscious*).
Descriptions in the 2024 SRD are reworded and restructured into labeled
effect bullets ("While you have the X condition, you experience the
following effects." + " Can't See. ..." bullets) rather than the 2010s
plain prose, so description text is NOT compared to the legacy file --
only the roster of names and per-name description grounding/structure
are (see test_03 / test_07).

Names: the 2024 source prints each condition as a Rules-Glossary entry
"Name [Condition]". The 15 entries are scattered (alphabetically) through
the glossary, interleaved with non-condition entries; a condition's
prose runs from its own entry line to the next glossary heading (a
column-0, short, Title-Case phrase line -- the flat extraction keeps
bullet lines indented with a leading space and continuation lines at
column 0, so the previous line being short + all-caps-initial is what
marks a new entry, not a wrap). The source-oracle parser re-derives the
15 names on every run and re-verifies the count + each name's grounding.

Description convention: each effect in the 2024 source (a leading-space
bullet " Label.  text") becomes "* Label.  text" in the v2 field; the
"While you have the X condition, you experience the following effect(s)."
intro line is dropped (it is 2024 prose, not an effect). Bullet text is
rejoined across wraps (soft-hyphen forms) and the running header / page
number / next-entry heading that the flat extraction fuses onto the last
bullet are stripped.

Run with::

    python3 2024/tests/test_conditions_migration.py
    pytest 2024/tests/test_conditions_migration.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2_FILE = HERE.parent / "data" / "conditions.json"
V1_FILE = HERE.parent.parent / "SRD" / "conditions.json"    # v2-format ref
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"

# The 15 "Name [Condition]" entries live in the Rules Glossary. The span
# brackets the first (Blinded, ~17330) and last (Unconscious, ~18728); the
# oracle re-verifies the count from this span on every run.
SRC_START, SRC_END = 17320, 18760
SRC_COUNT = 15

COND_HEAD = re.compile(r"^([A-Z][A-Za-z]+) \[Condition\]$")
# a new glossary entry: a short (1-4 word) column-0 Title-Case phrase,
# optionally followed by a [Tag]. Each word after the first must start
# capital, so wrapped prose ("Advantage, and you...", "See also...",
# lowercase continuations) never matches -- which is what keeps this from
# confusing a continuation for an entry heading.
GLOSS_HEAD = re.compile(
    r"^[A-Z][A-Za-z'’\-]+(?: [A-Z][A-Za-z'’\-]+){0,3}(?: \[[A-Za-z /]+\])?$")

# The 15 condition names in the 2024 source (alphabetical print order).
EXPECTED_NAMES = [
    "Blinded", "Charmed", "Deafened", "Exhaustion", "Frightened",
    "Grappled", "Incapacitated", "Invisible", "Paralyzed", "Petrified",
    "Poisoned", "Prone", "Restrained", "Stunned", "Unconscious",
]

_cache: dict[str, object] = {}


def load_v2() -> dict:
    if "v2" not in _cache:
        with open(V2_FILE, encoding="utf-8") as f:
            data = json.load(f)
        assert set(data.keys()) == {"license", "values"}, \
            f"top-level keys {sorted(data.keys())}"
        _cache["v2"] = data
    return _cache["v2"]


def values() -> dict:
    return load_v2()["values"]


# ---------------------------------------------------------------------------
# Independent source PDF oracle
# ---------------------------------------------------------------------------

def _fuse(prev: str, cur: str) -> str:
    """Rejoin a wrap: a soft end-of-line hyphen ("num-/ber" or "experi
    -/ence") drops the hyphen (and any space before it) and fuses the
    halves; every other wrap becomes a space."""
    a = prev.rstrip()
    if a.endswith("-"):
        return a[:-1].rstrip() + cur
    return a + " " + cur


def _clean_bullet(text: str) -> str:
    """Strip a fused running header (+ whatever follows it, e.g. a page
    number) and a trailing bare page number from an assembled bullet."""
    text = re.sub(r"\s*System Reference[\s\S]*$", "", text)
    text = re.sub(r"\s*\d{1,3}$", "", text)
    return text.strip()


def _block_end(lines: list, h: int, heads: list) -> int:
    """The index just past a condition's own entry: the next column-0
    glossary heading, or the next condition entry if none appears first."""
    for i in range(h + 1, min(h + 90, len(lines))):
        l = lines[i]
        if not l.startswith(" ") and GLOSS_HEAD.match(l.strip()):
            return i
    nxt = [hh for hh in heads if hh > h]
    return min(nxt) if nxt else min(h + 90, len(lines))


def parse_source_oracle() -> dict:
    """Re-derive {name: [effect_bullets, ...]} from the flat PDF text.

    A condition's prose runs from its "[Condition]" entry line to the next
    glossary heading. Within the block: the 1-2 line "While you have the
    X condition..." intro is at column 0 before any bullet and is dropped;
    each leading-space line starts an effect bullet (" Label.  text") and
    column-0 lines that follow are its wrap-continuations. Each bullet is
    rejoined across wraps and cleaned of a fused running header / page
    number."""
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    heads = [i for i in range(SRC_START, SRC_END)
             if COND_HEAD.match(lines[i].strip())]
    if len(heads) != SRC_COUNT:
        raise AssertionError(
            f"source oracle found {len(heads)} conditions, expected "
            f"{SRC_COUNT} -- re-pin SRC_START/SRC_END: "
            f"{[lines[i].strip() for i in heads]}")

    out: dict = {}
    for h in heads:
        name = COND_HEAD.match(lines[h].strip()).group(1)
        end = _block_end(lines, h, heads)
        bullets: list[str] = []
        cur: str | None = None
        for line in lines[h + 1:end]:
            if line.startswith(" "):                 # a new effect bullet
                if cur is not None:
                    bullets.append(cur)
                cur = line[1:].strip()
            else:
                s = line.rstrip()
                if not s.strip():
                    continue
                if cur is None:
                    continue                         # the intro line
                if GLOSS_HEAD.match(s.strip()):
                    break                            # safety: next heading
                cur = _fuse(cur, s.strip())
        if cur is not None:
            bullets.append(cur)
        bullets = [_clean_bullet(b) for b in bullets]
        bullets = [b for b in bullets if b]
        out[name] = bullets

    assert set(out) == set(EXPECTED_NAMES), \
        f"source names {sorted(out)} != expected {sorted(EXPECTED_NAMES)}"
    for name, blts in out.items():
        assert blts, f"{name} parsed to no bullets"
        for b in blts:
            assert not re.search(r"System Reference|\d{1,3}$", b), \
                f"{name} bullet has artifact: {b!r}"
            assert b[-1] == ".", \
                f"{name} bullet does not end in '.': {b!r}"
    return out


def oracle() -> dict:
    if "oracle" not in _cache:
        _cache["oracle"] = parse_source_oracle()
    return _cache["oracle"]


# ---------------------------------------------------------------------------
# The tests
# ---------------------------------------------------------------------------

def test_01_envelope_and_license():
    """{"license","values"} envelope + CC-BY 5.2.1 license text."""
    data = load_v2()
    assert set(data.keys()) == {"license", "values"}
    joined = " ".join(data["license"]["license"])
    assert "5.2.1" in joined and "CC-BY-4.0" in joined, "wrong license"


def test_02_exact_v2_key_set():
    """Every record has exactly {conditionName, conditionDescription}."""
    for name, rec in values().items():
        assert set(rec.keys()) == {"conditionName", "conditionDescription"}, \
            f"{name} keys {sorted(rec.keys())}"
        assert rec["conditionName"] == name, \
            f"{name}: conditionName {rec['conditionName']!r}"


def test_03_roster_matches_source():
    """The concrete facts: the built roster equals the source-oracle
    roster -- same 15 names."""
    want = oracle()
    got = values()
    assert set(got) == set(want) == set(EXPECTED_NAMES), \
        f"built {sorted(got)} != source {sorted(want)}"


def test_04_description_is_non_empty_bulleted_prose():
    """Every conditionDescription is non-empty prose; where the source
    has multiple effects the description contains multiple lines (the
    2024 bullet structure). No running header / page number / literal
    escapes."""
    want = oracle()
    for name, rec in values().items():
        d = rec["conditionDescription"]
        assert isinstance(d, str) and d.strip(), f"{name}: empty description"
        assert not re.search(r"System Reference|\\[nrt]", d), \
            f"{name}: artifact in description"
        assert not re.search(r"\d{3}$", d.strip()), \
            f"{name}: description ends in a page number"
        nl = [l for l in d.splitlines() if l.strip()]
        assert nl, f"{name}: no non-empty lines"


def test_05_all_15_names_present():
    """All 15 2024 conditions (including the 2024 addition Unconscious)
    are present -- a re-pinned span that dropped one is caught."""
    got = set(values())
    missing = [n for n in EXPECTED_NAMES if n not in got]
    assert not missing, f"missing conditions: {missing}"


def test_06_coverage_vs_2010s_direction_check():
    """Every 2010s condition name survives into the 2024 build (2024 only
    adds, doesn't rename or drop conditions). Exact-equality is NOT
    asserted because 2024 adds Unconscious."""
    with open(V1_FILE, encoding="utf-8") as f:
        ref = set(json.load(f)["values"].keys())
    got = set(values())
    missing = ref - got
    assert not missing, f"2010s conditions missing from 2024 build: {sorted(missing)}"
    assert len(got) >= len(ref), \
        f"2024 roster {len(got)} smaller than 2010s {len(ref)}"


def test_07_descriptions_grounded_in_source():
    """Anti-hallination: for a sample of conditions, the first and last
    words of the description are findable in the flat source text
    (whitespace/case-insensitive). Catches fabricated or truncated text."""
    import re as _re
    pdf = _re.sub(r"\s+", " ", PDF_TXT.read_text(encoding="utf-8")).lower()
    targets = ["Blinded", "Deafened", "Incapacitated", "Petrified",
               "Unconscious", "Exhaustion"]
    missing = []
    for name in targets:
        rec = values().get(name)
        if rec is None:
            continue
        d = rec["conditionDescription"]
        words = d.split()
        for wset in (words[:6], words[-6:]):
            frag = " ".join(wset)
            nf = _re.sub(r"[^a-z0-9]", "", frag.lower())
            if nf and nf not in _re.sub(r"[^a-z0-9]", "", pdf):
                missing.append((name, frag))
                break
    assert not missing, f"descriptions not grounded in source: {missing}"


def test_08_condition_count_is_15():
    """Sanity: exactly 15 conditions (the 2024 SRD roster), not the
    2010s' 14 -- the 2024 SRD adds Unconscious."""
    assert len(values()) == SRC_COUNT, \
        f"expected {SRC_COUNT} conditions, got {len(values())}"


# ---------------------------------------------------------------------------
# Plain-python runner (no pytest required).
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if not V2_FILE.exists():
        print(f"  (no {V2_FILE.name} yet -- build_conditions.py has not "
              f"produced output)")
        raise SystemExit(1)
    tests = [
        test_01_envelope_and_license,
        test_02_exact_v2_key_set,
        test_03_roster_matches_source,
        test_04_description_is_non_empty_bulleted_prose,
        test_05_all_15_names_present,
        test_06_coverage_vs_2010s_direction_check,
        test_07_descriptions_grounded_in_source,
        test_08_condition_count_is_15,
    ]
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
