"""
Completeness tests for the 2024 SRD -> v2-JSON migration of *tools*
(2024/data/tools.json).

The v2-format reference (data/v2/SRD/tools.json) stores
values["tools"] as a list of 36 plain strings. The 2024 SRD changed the
roster and some names, so -- as with monsters/spells/languages -- the
concrete facts are verified against the 2024 source PDF itself: the
"Tools" section, which is 25 top-level "Name (price)" entries of which two
(Gaming Set, Musical Instrument) are *parent* categories carrying a
"Variants:" list. The 2024 roster therefore expands to 37 tools:
23 direct entries + 4 gaming-set variants + 10 musical-instrument variants.

2024-vs-2010s deltas (all asserted in test_04, logged to the build report):
  * The 17 artisan crafts and the kits keep the 2024 nouns as printed
    ("Alchemist's Supplies", "Carpenter's Tools", "Cook's Utensils",
    "Forgery Kit", ...) -- after the v2 first-word-cap/rest-lower case
    normalization these reproduce the 2010s spellings exactly.
  * Gaming Set and Musical Instrument are 2024 parent categories; the
    individual variants (Dice, dragonchess, playing cards, three-dragon
    ante; bagpipes, drum, dulcimer, flute, horn, lute, lyre, pan flute,
    shawm, viol) are what the 2010s file listed directly.
  * 2024 uses "Dice" where the 2010s used "Dice set".
  * 2024 drops the legacy "Vehicles (land or water)" tools entry
    (vehicles now live under "Mounts and Vehicles", not Tools).

Casing convention (matches the v2 file): the FIRST space-separated word is
capitalized, every other character is lower-cased, apostrophe/hyphen
preserved in place. This is a pure case transform of the printed names --
it never changes a word -- and it reproduces the 2010s casing for every
shared tool, which is what makes it a safe anti-drift choice (see test_04
reproducing the exact reference spellings).

Apostrophes: the 2024 source prints a soft apostrophe ('); the build
keeps it verbatim (consistent with spells/monsters) and the tests compare
apostrophe-insensitively.

The source-oracle parser re-derives the roster on every run: it reads the
top-level entries, expands the two parents' Variants lists (splitting on
the ")" boundary that precedes each variant name, after unwrapping flat
line-wrap hyphens such as "dul-cimer"), and verifies each derived name is
grounded in the section text.

Run with::

    python3 2024/tests/test_tools_migration.py
    pytest 2024/tests/test_tools_migration.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2_FILE = HERE.parent / "data" / "tools.json"
V1_FILE = HERE.parent.parent / "SRD" / "tools.json"     # v2-format reference
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"

# "Tools" section (0-based slice indices): heading "Tools" at 8418 .. just
# before the "Adventuring Gear" heading at 8581. Pinned by inspection; the
# oracle re-verifies the top-level entry count from this span every run.
SRC_START, SRC_END = 8418, 8581
SRC_TOP_COUNT = 25      # top-level "Name (price)" entries
SRC_TOOL_COUNT = 37     # 23 direct + 4 gaming + 10 musical (2 parents expand)

# A top-level tool entry, e.g. "Cartographer’s Tools (15 GP)".
ENTRY_RE = re.compile(r"^([A-Z][A-Za-z’' \-]*?) \((\d+\s*(?:SP|GP)|Varies)\)$")
# A variant name in a "Variants:  A (price), B (price), ..." line: a run of
# name chars (letters/hyphen/space, no parens) immediately preceding "(".
VARIANT_RE = re.compile(r"([A-Za-z][A-Za-z\- ]*?)\s*\(")


def _ap(s: str) -> str:
    """Fold the soft/hard apostrophes to a straight apostrophe and drop
    curly-lookalikes so name comparisons are apostrophe-agnostic."""
    return (s.replace("’", "'").replace("‘", "'").replace("`", "'"))


def v2case(name: str) -> str:
    """First space-separated word capitalized, remaining chars lower-cased;
    apostrophe/hyphen preserved. Pure case transform of `name`."""
    words = name.split(" ")
    out = []
    for i, w in enumerate(words):
        if not w:
            out.append(w)
        elif i == 0:
            out.append(w[0].upper() + w[1:].lower())
        else:
            out.append(w.lower())
    return " ".join(out)


_cache: dict[str, object] = {}


def load_v2() -> list:
    if "v2" not in _cache:
        with open(V2_FILE, encoding="utf-8") as f:
            data = json.load(f)
        assert set(data.keys()) == {"license", "values"}, \
            f"top-level keys are {sorted(data.keys())}"
        assert set(data["values"].keys()) == {"tools"}, \
            f"values keys are {sorted(data['values'].keys())}"
        out = data["values"]["tools"]
        assert isinstance(out, list), "tools is not a list"
        _cache["v2"] = out
    return _cache["v2"]


# ---------------------------------------------------------------------------
# Independent source PDF oracle
# ---------------------------------------------------------------------------

def _join_wraps(chunk: list) -> str:
    """Rejoin flat-extraction line wraps: a soft end-of-line hyphen
    ("dul-\\ncimer") is dropped and the halves fused; every other wrap
    becomes a space. Also skips a running header / bare page number that
    can interleave a wrap."""
    out = []
    for raw in chunk:
        s = raw.strip()
        if not s:
            continue
        if re.fullmatch(r"System Reference Document 5\.2\.1", s):
            continue
        if re.fullmatch(r"\d{1,3}", s):
            continue
        if out and out[-1].endswith("-"):
            out[-1] = out[-1][:-1] + s   # fuse halves of a wrapped word
            continue
        if out:
            out.append(" ")
        out.append(s)
    return "".join(out)


def _variant_names(variants_line: str) -> list:
    """Extract the variant *names* (not prices) from a joined
    "Variants:  A (…), B (…)" line. Each name is the run of name chars
    immediately before its "("; price tokens like "1 SP" never appear
    directly before a "(", so they are excluded for free."""
    body = variants_line.split(":", 1)[1]
    names = [m.group(1).strip() for m in VARIANT_RE.finditer(body)]
    return [n for n in names if n]


def parse_source_oracle() -> list:
    """Re-derive the 2024 tools roster from the flat PDF text, in source
    print order. The two parent entries (Gaming Set, Musical Instrument)
    contribute their Variants lists (expanded, parent dropped) rather
    than themselves -- matching how the 2010s file listed the variants."""
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    sec = lines[SRC_START:SRC_END]
    if sec[0].strip() != "Tools":
        raise AssertionError(f"section start is not 'Tools': {sec[0]!r} -- re-pin")

    tops = [i for i in range(len(sec)) if ENTRY_RE.match(sec[i].strip())]
    if len(tops) != SRC_TOP_COUNT:
        raise AssertionError(
            f"source oracle found {len(tops)} top-level entries, expected "
            f"{SRC_TOP_COUNT} -- re-pin SRC_START/SRC_END: "
            f"{[sec[i].strip() for i in tops]}")

    out: list = []
    for k, i in enumerate(tops):
        name = ENTRY_RE.match(sec[i].strip()).group(1)
        block_end = tops[k + 1] if k + 1 < len(tops) else len(sec)
        block = sec[i + 1:block_end]

        if name in ("Gaming Set", "Musical Instrument"):
            for j, line in enumerate(block):
                stripped = line.strip()
                if stripped.startswith("Variants:"):
                    chunk = [line]
                    for l2 in block[j + 1:]:
                        s2 = l2.strip()
                        if not s2 or ENTRY_RE.match(s2) or s2.startswith("Variants:"):
                            break
                        chunk.append(l2)
                    out.extend(_variant_names(_join_wraps(chunk)))
                    break
            else:
                raise AssertionError(f"{name!r} block has no Variants line")
        else:
            out.append(name)

    if len(out) != SRC_TOOL_COUNT:
        raise AssertionError(
            f"source oracle derived {len(out)} tools, expected "
            f"{SRC_TOOL_COUNT} -- roster changed: {out}")
    if len(set(map(_ap, map(str.lower, out)))) != len(out):
        dup = {n for n in set(out) if list(out).count(n) > 1}
        raise AssertionError(f"duplicate tool in source: {dup}")

    # anti-hallination: every derived name (apostrophe-normalized, in the
    # v2-cased or source-cased form) appears verbatim in a wrap-joined
    # copy of the section -- so a name the parser "found" but that is not
    # really printed there (or a re-pinned span that dropped a row) fails.
    joined = _join_wraps(sec)
    sec_l = _ap(joined).lower()
    for n in out:
        if _ap(n).lower() not in sec_l:
            raise AssertionError(f"derived tool {n!r} not grounded in source")
    return out


def oracle() -> list:
    if "oracle" not in _cache:
        _cache["oracle"] = parse_source_oracle()
    return _cache["oracle"]


# The exact expected 2024 roster, in v2-cased form and source print order,
# used in test_04 to pin the output loudly (a set of the 37 tools).
EXPECTED_TOOLS = {
    # artisans (2024 nouns, v2-cased)
    "Alchemist's supplies", "Brewer's supplies", "Calligrapher's supplies",
    "Carpenter's tools", "Cartographer's tools", "Cobbler's tools",
    "Cook's utensils", "Glassblower's tools", "Jeweler's tools",
    "Leatherworker's tools", "Mason's tools", "Painter's supplies",
    "Potter's tools", "Smith's tools", "Tinker's tools", "Weaver's tools",
    "Woodcarver's tools",
    # other tools
    "Disguise kit", "Forgery kit",
    # gaming-set variants
    "Dice", "Dragonchess", "Playing cards", "Three-dragon ante",
    "Herbalism kit",
    # musical-instrument variants
    "Bagpipes", "Drum", "Dulcimer", "Flute", "Horn", "Lute", "Lyre",
    "Pan flute", "Shawm", "Viol",
    # remaining other tools
    "Navigator's tools", "Poisoner's kit", "Thieves' tools",
}


# ---------------------------------------------------------------------------
# The tests
# ---------------------------------------------------------------------------

def test_01_top_level_shape_and_license():
    """Same {'license','values'} envelope as the other categories and the
    CC-BY 5.2.1 license text."""
    with open(V2_FILE, encoding="utf-8") as f:
        data = json.load(f)
    assert set(data.keys()) == {"license", "values"}, \
        f"top-level keys are {sorted(data.keys())}"
    joined = " ".join(data["license"]["license"])
    assert "5.2.1" in joined and "CC-BY-4.0" in joined, "wrong license text"


def test_02_values_shape_is_tools_list_of_wellformed_names():
    """values == {"tools": [37 well-formed name strings]} -- no table
    residue (digits, GP/SP, parentheses, commas, dots), no double
    spacing, no escape/header/page artifacts, no duplicates."""
    out = load_v2()
    assert len(out) == SRC_TOOL_COUNT, \
        f"expected {SRC_TOOL_COUNT} tools, got {len(out)}"
    for a in out:
        assert isinstance(a, str) and a.strip(), f"bad entry {a!r}"
        assert not re.search(r"\d|GP|SP|\(|\)|,|\.|\\[nrt]|System Reference", a), \
            f"table residue / artifact in {a!r}"
        assert a == re.sub(r"\s+", " ", a).strip(), f"bad spacing in {a!r}"
    ap = {_ap(a).lower() for a in out}
    assert len(ap) == len(out), f"duplicate names: {out}"


def test_03_entries_match_source_roster():
    """The concrete facts: the built roster (apostrophe- and case-
    insensitive) equals the source-oracle roster exactly -- same
    membership and same (source) order."""
    want = oracle()
    out = load_v2()
    assert len(out) == len(want), \
        f"built {len(out)}, source has {len(want)}"
    diff = [(g, w) for g, w in zip(out, want)
            if _ap(g).lower() != _ap(w).lower()]
    assert not diff, f"order/membership differs from source: {diff[:5]}"


def test_04_expected_2024_roster_in_v2_casing():
    """The exact 37-tool 2024 roster, each in v2 casing (first word cap,
    rest lower), is what gets built -- so a silent source regression or a
    wrongly re-pinned span is caught loudly. Also asserts the documented
    2024-vs-2010s deltas (parent expanded to variants, 'Dice' not 'Dice
    set', 'Vehicles (land or water)' dropped)."""
    out = load_v2()
    got = {_ap(a).lower(): a for a in out}
    for name in EXPECTED_TOOLS:
        key = name.lower()
        assert key in got, f"expected 2024 tool missing from build: {name!r}"
        b = got[key]
        words = b.split(" ")
        assert words[0][0].isupper() and words[0][1:].islower(), \
            f"bad v2 casing on {b!r}"
        for w in words[1:]:
            assert w == w.lower(), f"bad v2 casing (rest not lower) on {b!r}"
    # documented 2024 deltas
    assert "gaming set" not in {k for k in got}, \
        "2024 Gaming Set parent must be expanded to its variants"
    assert "musical instrument" not in got, \
        "2024 Musical Instrument parent must be expanded to its variants"
    assert "vehicles (land or water)" not in got, \
        "legacy 'Vehicles (land or water)' must be dropped"
    assert "dice set" not in got, "2024 uses 'Dice', not 'Dice set'"
    assert "dice" in got, "'Dice' must be present"


def test_05_coverage_vs_2010s_direction_check():
    """Direction check against the v2-format reference list: every 2010s
    tool the 2024 SRD still carries must be present. Exact equality is
    deliberately NOT asserted (the 2024 roster has 37 vs the 2010s' 36,
    with the documented renames/expansions). A migration that silently
    drops most legacy tools fails here."""
    with open(V1_FILE, encoding="utf-8") as f:
        ref = json.load(f)["values"]["tools"]
    built = {_ap(a).lower() for a in load_v2()}
    known_deltas = {
        "vehicles (land or water)": "moved out of Tools in 2024",
        "dice set": "2024 renames to 'Dice'",
        "playing card set": "2024 renames to 'Playing cards'",
    }
    missing = [r for r in ref
               if _ap(r).lower() not in built
               and _ap(r).lower() not in known_deltas]
    assert not missing, f"2010s tools missing from 2024 build: {missing}"


def test_06_no_extraction_artifacts():
    """No soft-hyphen line-wrap residue (e.g. 'dul-cimer'), no running
    header, no flattened page numbers, no glued words in any name."""
    patterns = {
        "dulcimer": r"dul-cimer", "three-dragon": r"three-dragon\s+ante\s+ante",
        "panflute": r"\bpanflute\b", "dragonchess": r"dragon-chess",
    }
    problems = []
    for a in load_v2():
        low = a.lower()
        for label, pat in patterns.items():
            if re.search(pat, low):
                problems.append(f"{a!r}: artifact '{label}'")
    assert not problems, f"{len(problems)} artifact(s): {problems}"


# ---------------------------------------------------------------------------
# Plain-python runner (no pytest required).
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if not V2_FILE.exists():
        print(f"  (no {V2_FILE.name} yet -- build_tools.py has not produced "
              f"output)")
        raise SystemExit(1)
    tests = [
        test_01_top_level_shape_and_license,
        test_02_values_shape_is_tools_list_of_wellformed_names,
        test_03_entries_match_source_roster,
        test_04_expected_2024_roster_in_v2_casing,
        test_05_coverage_vs_2010s_direction_check,
        test_06_no_extraction_artifacts,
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
