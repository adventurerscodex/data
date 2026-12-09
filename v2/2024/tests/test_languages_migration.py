"""
Completeness tests for the 2024 SRD -> v2-JSON migration of *languages*
(2024/data/languages.json).

The v2-format reference (data/v2/SRD/languages.json) stores
values["languages"] as a list of 16 plain strings. The 2024 SRD changed
the roster: it keeps the standard languages but *adds* Draconic to the
rollable Standard Languages table (it was rare in the 2010s SRD) and adds
new rare languages (Common Sign Language, Thieves' Cant, Druidic) -- 19
total. So, again like monsters and spells, the concrete facts are
verified against the 2024 source PDF itself (the "Standard Languages"
and "Rare Languages" tables in the character-creation chapter,
"Choose Languages"), NOT against the legacy 16-item list. The legacy list
is used only for a coverage direction-check (test_05): every 2010s
language must survive.

The source-oracle parser re-derives the roster on every run: it reads the
standard table rows ("1d12 Language" header .. first prose line), strips
the leading roll column ("1", "3-4", "10 –11", ...), splits the two
column lines of the rare table, and verifies each derived name is a real
substring of the section text (anti-hallination).

Run with::

    python3 2024/tests/test_languages_migration.py
    pytest 2024/tests/test_languages_migration.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2_FILE = HERE.parent / "data" / "languages.json"
V1_FILE = HERE.parent.parent / "SRD" / "languages.json"  # v2-format reference
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"

# Pinned section (0-based slice indices into the flat extraction):
# "Standard Languages" heading + rows .. "Rare Languages" heading + rows
# (up to and including the Infernal row), before the Primordial footnote.
STD_START, STD_END = 2041, 2053      # lines[2041:2053]: heading..12 Orc row
RARE_START, RARE_END = 2058, 2065    # lines[2058:2065]: heading..Infernal row
SRC_BLOCK_COUNT = 19                  # 10 standard + 9 rare languages


def _ap(s: str) -> str:
    return s.replace("’", "'").replace("‘", "'")


_cache: dict[str, object] = {}


def load_v2() -> list:
    if "v2" not in _cache:
        with open(V2_FILE, encoding="utf-8") as f:
            data = json.load(f)
        assert set(data.keys()) == {"license", "values"}, \
            f"top-level keys are {sorted(data.keys())}"
        assert set(data["values"].keys()) == {"languages"}, \
            f"values keys are {sorted(data['values'].keys())}"
        out = data["values"]["languages"]
        assert isinstance(out, list), f"languages is not a list"
        _cache["v2"] = out
    return _cache["v2"]


# ---------------------------------------------------------------------------
# Independent source PDF oracle
# ---------------------------------------------------------------------------

def _clean(cell: str) -> str:
    # strip the footnote asterisk the printer appends to Primordial
    return cell.strip().rstrip("*").strip()


def _rare_cells(row: str) -> list:
    """Split a rare-table row into its (up to two) column entries.

    The rare table is two-column and the flat extraction collapses the
    inter-column gap to one space. Every left-column name in this table is
    one word (Abyssal, Celestial, Druidic, Infernal) except Deep Speech,
    which sits on the same line as the two-word right name Thieves'
    Cant -- i.e. the only rows are: 1 token (left only), 2 tokens (two
    one-word names), or 4 tokens (split 2 + 2). Any other token count
    would be ambiguous, so fail loudly rather than guess.
    """
    cells = row.split()
    if not cells:
        return []
    if len(cells) == 1:
        return [" ".join(cells)]
    if len(cells) == 2:
        return [cells[0], cells[1]]
    if len(cells) == 4:
        return [" ".join(cells[:2]), " ".join(cells[2:])]
    raise AssertionError(f"ambiguous rare-table row: {row!r}")


def parse_source_oracle() -> list:
    """Re-derive the 2024 language roster from the flat PDF text:
    standard table rows (drop the leading roll column), then rare table
    rows (two columns, left then right). Each derived name must appear
    verbatim in the section text."""
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")

    out: list = []
    # ---- standard table -----------------------------------------------
    std = lines[STD_START:STD_END]
    assert std[0].strip() == "Standard Languages", f"standard header: {std[0]!r}"
    assert std[1].strip() == "1d12 Language", f"column header: {std[1]!r}"
    for row in std[2:]:
        s = row.strip()
        # a roll cell: "—", "1", "3–4", "10 –11", etc.
        m = re.match(r"^(—|\d+ ?(?:–|[-–]) ?\d+|\d+)\s+(.*)$", s)
        assert m, f"unparseable standard table row: {s!r}"
        name = _clean(m.group(2))
        assert name, f"empty language in row {s!r}"
        out.append(name)
    # ---- rare table ----------------------------------------------------
    rare = lines[RARE_START:RARE_END]
    assert rare[0].strip() == "Rare Languages", f"rare header: {rare[0]!r}"
    assert "Language" in rare[1], f"rare column header: {rare[1]!r}"
    for row in rare[2:]:
        for cell in _rare_cells(row):
            name = _clean(cell)
            assert re.fullmatch(NAME_WORD, name), \
                f"unparseable rare table cell: {cell!r}"
            out.append(name)

    if len(out) != SRC_BLOCK_COUNT:
        raise AssertionError(
            f"source oracle found {len(out)} languages, expected "
            f"{SRC_BLOCK_COUNT} -- the flat PDF extraction changed; re-pin "
            f"the table spans: {out}")
    if len(set(map(_ap, out))) != len(out):
        raise AssertionError(f"duplicate language in source: {out}")

    # anti-hallination: every derived name is really in the section text
    sec = _ap("\n".join(lines[STD_START:RARE_END]))
    for name in out:
        assert _ap(name) in sec, f"derived name {name!r} not found in section"
    return out


# A language name in these tables: one or more Title-cased words, where a
# word may contain a soft apostrophe or hyphen (Thieves’ Cant). The
# footnote asterisk is stripped before matching.
NAME_WORD = r"[A-Z][A-Za-z\-’']*(?: [A-Z][A-Za-z\-’']*)*"


def oracle() -> list:
    if "oracle" not in _cache:
        _cache["oracle"] = parse_source_oracle()
    return _cache["oracle"]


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


def test_02_values_shape_is_languages_list():
    """values == {"languages": [strings]} -- each well formed (letters,
    spaces, at most one soft apostrophe, no digits or table residue)."""
    out = load_v2()
    assert out, "languages list is empty"
    for a in out:
        assert isinstance(a, str) and a.strip(), f"bad entry {a!r}"
        assert re.fullmatch(NAME_WORD.strip(), a), f"malformed language name {a!r}"
        assert "*" not in a and "d12" not in a, f"table residue in {a!r}"
    assert len(set(map(_ap, out))) == len(out), \
        f"duplicates (apostrophe-insensitive): {out}"


def test_03_entries_match_source_roster():
    """The concrete facts: the built roster equals the source-oracle
    roster exactly -- same set, same order (standard-table order, then
    rare-table order, as printed in 2024)."""
    want = oracle()
    out = load_v2()
    assert len(out) == len(want), \
        f"built {len(out)} languages, source has {len(want)}"
    if [_ap(a) for a in out] != [_ap(a) for a in want]:
        d = [(a, b) for a, b in zip(out, want) if _ap(a) != _ap(b)]
        raise AssertionError(f"order/membership differs: {d[:4]}")


def test_04_source_roster_is_plausible():
    """Guards the oracle itself: the derived roster is the expected size,
    each name is title-cased, and the known 2024 additions are present so
    a silent source regression (or a re-pinned span that dropped rows)
    is caught loudly."""
    out = oracle()
    assert len(out) == SRC_BLOCK_COUNT, f"count {len(out)} != {SRC_BLOCK_COUNT}"
    for a in out:
        assert a[0].isupper(), f"bad name {a!r}"
    ap = {_ap(a) for a in out}
    must_have = ["Common", "Common Sign Language", "Draconic",
                 "Thieves' Cant", "Druidic", "Undercommon",
                 "Deep Speech", "Infernal", "Abyssal"]
    missing = [m for m in must_have if m not in ap]
    assert not missing, f"expected 2024 languages missing from source: {missing}"


def test_05_coverage_vs_2010s():
    """Direction check against the v2-format reference list: the 2024 SRD
    only *reclassifies/adds* languages (Draconic: rare->standard) plus
    new additions, so every 2010s language must survive into the 2024
    build. A migration that drops legacy languages would fail here."""
    with open(V1_FILE, encoding="utf-8") as f:
        ref = json.load(f)["values"]["languages"]
    built = {_ap(a) for a in load_v2()}
    missing = [r for r in ref if _ap(r) not in built]
    assert not missing, \
        f"2010s languages missing from 2024 build: {missing}"
    # the 2024 SRD genuinely widened the roster
    assert len(built) >= len(ref), \
        f"2024 roster {len(built)} smaller than 2010s {len(ref)}"


def test_06_apostrophe_and_spacing_clean():
    """No extraction artifacts: canonical spacing, at most the source's
    single soft-apostrophe language (Thieves’ Cant), no page
    numbers/headers."""
    for a in load_v2():
        assert a == re.sub(r"\s+", " ", a).strip(), f"bad spacing in {a!r}"
        assert not re.search(r"\d{2,3}$|System Reference|\\[nrt]", a), \
            f"artifact in {a!r}"
    ap_count = sum(1 for a in load_v2() if "'" in a or "’" in a)
    assert ap_count == 1, \
        f"expected exactly one apostrophe language (Thieves’ Cant), got {ap_count}"


# ---------------------------------------------------------------------------
# Plain-python runner (no pytest required).
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if not V2_FILE.exists():
        print(f"  (no {V2_FILE.name} yet -- "
              f"build_languages.py has not produced output)")
        raise SystemExit(1)
    tests = [
        test_01_top_level_shape_and_license,
        test_02_values_shape_is_languages_list,
        test_03_entries_match_source_roster,
        test_04_source_roster_is_plausible,
        test_05_coverage_vs_2010s,
        test_06_apostrophe_and_spacing_clean,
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
