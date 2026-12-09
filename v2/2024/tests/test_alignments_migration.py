"""
Completeness tests for the 2024 SRD -> v2-JSON migration of *alignments*
(2024/data/alignments.json), mirroring the approach of the monster/spell
suites.

The v2-format reference (v2/SRD/alignments.json) stores the alignments as
values["alignments"] -- a list of 9 short strings like "Lawful good (LG)".
There is no per-record prose in this category, so the concrete facts to
verify are exactly the nine alignment names + two-letter codes, which the
source-oracle parser below re-derives from the flat 2024 PDF text (the
"The Nine Alignments" block in the character-creation chapter) on every
run, independently of scripts/.

The 2024 source prints the entries as "Lawful Good (LG)." (both words
capitalized, trailing period); the v2 convention is "Lawful good (LG)"
(first word capitalized, second lowercased, no period), so the builder
normalizes -- and these tests assert the v2 convention AND that the
underlying name+code pairs equal the source's.

Run with::

    python3 2024/tests/test_alignments_migration.py
    pytest 2024/tests/test_alignments_migration.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2_DIR = HERE.parent / "data"
V1_DIR = HERE.parent.parent / "SRD"           # v2/SRD -- the v2-format reference
V2_FILE = V2_DIR / "alignments.json"
V1_FILE = V1_DIR / "alignments.json"
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"

# The nine alignments, as printed in the 2024 source (canonical name words
# + codes). This is the *source* shape; the v2 convention lowercases the
# second word and drops the period (see the oracle / tests below).
SRC_ALIGNMENTS = [
    ("Lawful Good", "LG"), ("Neutral Good", "NG"), ("Chaotic Good", "CG"),
    ("Lawful Neutral", "LN"), ("Neutral", "N"), ("Chaotic Neutral", "CN"),
    ("Lawful Evil", "LE"), ("Neutral Evil", "NE"), ("Chaotic Evil", "CE"),
]
ALL_CODES = {code for _, code in SRC_ALIGNMENTS}

# "The Nine Alignments" block of the flat extraction: the heading at 2156
# through the final entry "Chaotic Evil (CE). ..."; ends before "Step 5:
# Character Creation Details" at 2211. Pinned by inspection; the oracle
# verifies the entry count from this same span on every run.
SRC_START, SRC_END = 2156, 2211

# A source entry starts with "<Name Words> (CODE). " -- e.g.
# "Lawful Good (LG). Lawful Good creatures ...". The Neutral entry is
# special: single word "Neutral (N).".
ENTRY_RE = re.compile(
    r"^(Lawful Good|Neutral Good|Chaotic Good|Lawful Neutral|Neutral"
    r"|Chaotic Neutral|Lawful Evil|Neutral Evil|Chaotic Evil) \(([A-Z]+)\)\.\s")
# v2 convention: "First second (XX)" -- first word cap, rest lower.
V2_RE = re.compile(r"^[A-Z][a-z]+( [a-z]+)? \([A-Z]{1,2}\)$")


def v2_shape() -> list:
    """The migrated alignments list, or fail with a shape message."""
    with open(V2_FILE, encoding="utf-8") as f:
        data = json.load(f)
    assert set(data.keys()) == {"license", "values"}, \
        f"top-level keys are {sorted(data.keys())}"
    assert set(data["values"].keys()) == {"alignments"}, \
        f"values keys are {sorted(data['values'].keys())}, expected ['alignments']"
    out = data["values"]["alignments"]
    assert isinstance(out, list), f"alignments is {type(out).__name__}, not list"
    return out


_cache: dict[str, object] = {}


# ---------------------------------------------------------------------------
# Independent source PDF oracle
# ---------------------------------------------------------------------------

def parse_source_oracle() -> list:
    """Re-derive [(name, code), ...] in source order from the flat PDF
    text, independent of scripts/."""
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    section = lines[SRC_START:SRC_END]
    found = []
    for line in section:
        m = ENTRY_RE.match(line.strip())
        if m:
            # normalize the name to canonical case ("Lawful Good", etc.)
            canonical = next(n for n, c in SRC_ALIGNMENTS if c == m.group(2))
            found.append((canonical, m.group(2)))
    if len(found) != 9:
        raise AssertionError(
            f"source oracle found {len(found)} alignment entries, expected 9 "
            f"-- the flat PDF extraction changed; re-pin SRC_START/SRC_END")
    if {c for _, c in found} != ALL_CODES:
        raise AssertionError(f"source codes {sorted(c for _, c in found)} "
                             f"!= expected {sorted(ALL_CODES)}")
    return found


def oracle() -> list:
    if "oracle" not in _cache:
        _cache["oracle"] = parse_source_oracle()
    return _cache["oracle"]


def to_v2(name: str, code: str) -> str:
    """v2 convention: first word capitalized, rest lowercase, no period."""
    words = name.split()
    norm = " ".join([words[0]] + [w.lower() for w in words[1:]])
    return f"{norm} ({code})"


# ---------------------------------------------------------------------------
# The tests
# ---------------------------------------------------------------------------

def test_01_top_level_shape_and_license():
    """Same {'license','values'} envelope as the other categories and the
    CC-BY 5.2.1 license text (not a copy of the OGL 5.1 boilerplate other
    v2/SRD files carry)."""
    with open(V2_FILE, encoding="utf-8") as f:
        data = json.load(f)
    assert set(data.keys()) == {"license", "values"}, \
        f"top-level keys are {sorted(data.keys())}"
    paras = data["license"]["license"]
    assert isinstance(paras, list) and paras, "license is empty"
    joined = " ".join(paras)
    assert "5.2.1" in joined, "license does not mention 5.2.1"
    assert "CC-BY-4.0" in joined, "license is not the CC-BY-4.0 text"


def test_02_values_shape_is_alignments_list_of_9():
    """values == {"alignments": [9 strings]} -- exactly the v2 reference
    shape."""
    out = v2_shape()
    assert len(out) == 9, f"expected 9 alignments, got {len(out)}"
    assert all(isinstance(a, str) and a.strip() for a in out), \
        f"non-string or blank entry in {out!r}"
    assert len(set(out)) == 9, f"duplicate alignment entries in {out!r}"


def test_03_entries_match_source_names_and_codes():
    """The concrete facts: the nine (name, code) pairs in the build equal
    what the oracle reads off the 2024 source, in the same order, in the
    v2 string convention."""
    src = oracle()
    out = v2_shape()
    want = [to_v2(n, c) for n, c in src]
    if out != want:
        diff = [(i, a, b) for i, (a, b) in enumerate(zip(out, want)) if a != b]
        raise AssertionError(f"entries differ from source-derived list: {diff}")


def test_04_codes_are_exactly_the_nine_and_order_is_canonical():
    """Codes present are exactly {LG,NG,CG,LN,N,CN,LE,NE,CE} and the list
    follows the v2/2010s canonical order (LG,NG,CG / LN,N,CN / LE,NE,CE)."""
    out = v2_shape()
    codes = [re.search(r"\(([A-Z]{1,2})\)$", a).group(1) for a in out]
    assert set(codes) == ALL_CODES, f"codes {sorted(set(codes))} != {sorted(ALL_CODES)}"
    assert codes == [c for _, c in SRC_ALIGNMENTS], \
        f"order {codes} != canonical order {[c for _, c in SRC_ALIGNMENTS]}"


def test_05_well_formed_v2_style():
    """Every string follows the v2 convention: "First second (XX)" --
    first word capitalized, remaining word lowercase, code in final parens,
    no trailing period, no extraction artifacts."""
    for a in v2_shape():
        assert V2_RE.fullmatch(a), f"not in v2 style: {a!r}"
        assert not re.search(r"\d{2,3}$|System Reference|\\[nrt]", a), \
            f"artifact in {a!r}"
        # no glued-word residue (defensive; these strings are short)
        assert a == re.sub(r"\s+", " ", a).strip(), \
            f"double/malformed spacing in {a!r}"


def test_06_no_divergence_from_v2_reference_convention():
    """The v2 reference (2010s) uses the exact same nine strings; the 2024
    source uses the same names+codes, so the two lists must be identical.
    This is a convention check, not a data oracle -- the *facts* are
    source-verified in test_03."""
    with open(V1_FILE, encoding="utf-8") as f:
        want = json.load(f)["values"]["alignments"]
    out = v2_shape()
    assert out == want, f"2024 build differs from the v2 convention list: {out!r} vs {want!r}"


# ---------------------------------------------------------------------------
# Plain-python runner (no pytest required).
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if not V2_FILE.exists():
        print(f"  (no {V2_FILE.name} yet -- "
              f"build_alignments.py has not produced output)")
        raise SystemExit(1)
    tests = [
        test_01_top_level_shape_and_license,
        test_02_values_shape_is_alignments_list_of_9,
        test_03_entries_match_source_names_and_codes,
        test_04_codes_are_exactly_the_nine_and_order_is_canonical,
        test_05_well_formed_v2_style,
        test_06_no_divergence_from_v2_reference_convention,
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
