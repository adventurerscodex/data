"""
Completeness tests for the 2024 SRD -> v2-JSON migration of *feats*
(2024/data/feats.json).

The v2-format reference (data/v2/SRD/feats.json) is a
{"license","values"} envelope; values maps each feat name to
{"description": <prose>, "name": <feat name>}. The legacy (2010s) SRD file
ships only ONE feat (Grappler) -- historical SRDs published just a couple --
but the 2024 SRD has a full Feats chapter: 4 Origin + 2 General + 4
Fighting Style + 7 Epic Boon = 17 feats. As with conditions (14 -> 15), the
roster is taken from the 2024 source, not the legacy file.

A feat in the 2024 source is: a name line, then a category designator
"X Feat" optionally followed by "(Prerequisite: ...)" (which can wrap to a
second line), then the body. The body is either a plain sentence or a
"You gain the following benefits." intro followed by leading-space effect
bullets (" Label.  text"). The v2 `description` convention (matching the
legacy Grappler) is: "Prerequisite: ...\\n\\n" (only if present) + intro +
"\\n\\n* bullet" per bullet, newline-joined, with a single trailing newline.
The feat's *category* (Origin/General/...) is not a v2 field and is dropped
(only the Prerequisite is preserved, inside the description).

Source: the "Feat Descriptions" chapter, ~lines 7935..8126, before the
"Selling Equipment" section. The source-oracle parser re-derives the 17
(name, prereq, intro, bullets) on every run and re-verifies the count.

Notes on cleaning (anti-hallination):
  * A feat body line that is a bare 1-3 digit is a PDF page number and is
    dropped (a description line is never just a number).
  * A fused "System Reference Document 5.2.1" at a line end is stripped.
  * No trailing-digit strip is done -- a legitimate line ends in "D20".
  * One verified mid-word wrap artifact, "Dexterit y" -> "Dexterity", is
    repaired (the only such case in the chapter, verified by scan).

Run with::

    python3 2024/tests/test_feats_migration.py
    pytest 2024/tests/test_feats_migration.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2_FILE = HERE.parent / "data" / "feats.json"
V1_FILE = HERE.parent.parent / "SRD" / "feats.json"           # v2-format ref
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"

# The Feats chapter: "Origin Feats" (first entry) .. before "Selling
# Equipment". The oracle brackets it and re-verifies the feat count.
SRC_START, SRC_END = 7958, 8125

CATFEAT = re.compile(
    r"^(Origin|General|Fighting Style|Epic Boon) Feat\b")
# a category *heading* ("General Feats") -- column 0, ends the previous feat
CATHEAD = re.compile(
    r"^(Origin|General|Fighting Style|Epic Boon) Feats$")
# a bare 1-3 digit line in the body is a PDF page number (never prose)
BARE_PAGE = re.compile(r"^\d{1,3}$")

EXPECTED_CATEGORIES = {
    "Origin": 4, "General": 2, "Fighting Style": 4, "Epic Boon": 7,
}
EXPECTED_COUNT = sum(EXPECTED_CATEGORIES.values())  # 17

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


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


# ---------------------------------------------------------------------------
# Independent source PDF oracle
# ---------------------------------------------------------------------------

def _fuse(prev: str, cur: str) -> str:
    a = prev.rstrip()
    if a.endswith("-"):
        return a[:-1].rstrip() + cur
    return a + " " + cur


# Verified mid-word wrap artifacts in the feats chapter (a space injected
# inside a word at the wrap point). Confirmed by scanning the whole range:
# "Dexterity" -> "Dexterit y" is the only one.
FEAT_REPAIR = {"Dexterit y": "Dexterity"}


def _repair(text: str) -> str:
    for bad, good in FEAT_REPAIR.items():
        text = text.replace(bad, good)
    return text


def _feat_body_lines(lines: list, body_start: int, end: int) -> list:
    """Return the body lines for a feat, dropping bare page-number lines."""
    out = []
    for i in range(body_start, end):
        s = lines[i].rstrip()
        if BARE_PAGE.match(s.strip()):
            continue
        out.append(s)
    return out


def parse_source_oracle() -> dict:
    """Re-derive {name: {category, prereq, intro, bullets}} for each feat."""
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    heads = [i for i in range(SRC_START, SRC_END)
             if i + 1 < len(lines) and CATFEAT.match(lines[i + 1].strip())]
    if len(heads) != EXPECTED_COUNT:
        raise AssertionError(
            f"source oracle found {len(heads)} feats, expected "
            f"{EXPECTED_COUNT} -- re-pin SRC_START/SRC_END: "
            f"{[lines[i].strip() for i in heads]}")

    out: dict = {}
    for k, h in enumerate(heads):
        name = lines[h].strip()
        i = h + 1
        # category designator: a bare "X Feat", or wrapped to 2 lines when
        # it carries "(Prerequisite: ...)". Read until the line ends with
        # ")" (or is bare, with no "(").
        cat_text = lines[i].rstrip().strip()
        i += 1
        while "(" in cat_text and not cat_text.rstrip().endswith(")") \
                and i < len(lines):
            cat_text = cat_text.rstrip() + " " + lines[i].strip().rstrip()
            i += 1
        catm = CATFEAT.match(cat_text)
        category = catm.group(1)
        pm = re.search(r"\((.*?)\)\s*$", cat_text)
        prereq = re.sub(r"^Prerequisite:\s*", "", pm.group(1).strip()) if pm else ""

        end = heads[k + 1] if k + 1 < len(heads) else SRC_END
        body_lines = _feat_body_lines(lines, i, end)

        intro = []
        bullets = []
        cur = None
        for ln in body_lines:
            if ln.startswith(" "):
                if cur is not None:
                    bullets.append(cur)
                cur = ln[1:].strip()
            else:
                s = re.sub(r"System Reference[\s\S]*$", "", ln).rstrip().strip()
                if not s:
                    continue
                if CATHEAD.match(s):
                    break                        # next category, feat is over
                if cur is None:
                    intro.append(s)
                else:
                    cur = _fuse(cur, s)
        if cur is not None:
            bullets.append(cur)

        intro_text = _repair(re.sub(r"\s+", " ", " ".join(intro)).strip())
        bullets = [_repair(re.sub(r"\s{2,}", " ", b)) for b in bullets]
        prereq = _repair(re.sub(r"\s+", " ", prereq))
        out[name] = {"category": category, "prereq": prereq,
                     "intro": intro_text, "bullets": bullets}

    # sanity: the per-category counts match the 2024 chapter structure
    from collections import Counter
    cnt = Counter(v["category"] for v in out.values())
    for cat, n in EXPECTED_CATEGORIES.items():
        if cnt.get(cat, 0) != n:
            raise AssertionError(
                f"category {cat!r} has {cnt.get(cat, 0)} feats, expected {n}: "
                f"{dict(cnt)}")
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
    """Every record has exactly {description, name}, and name field == key."""
    for name, rec in values().items():
        assert set(rec.keys()) == {"description", "name"}, \
            f"{name} keys {sorted(rec.keys())}"
        assert rec["name"] == name, f"{name}: name field {rec['name']!r}"
        assert isinstance(rec["description"], str) and rec["description"].strip(), \
            f"{name}: empty description"


def test_03_roster_equals_source():
    """The concrete facts: the built roster equals the source-oracle
    roster -- the same 17 feat names."""
    want = oracle()
    got = values()
    assert set(got) == set(want), \
        f"built {sorted(got)} != source {sorted(want)}"


def test_04_every_source_sentence_present_in_description():
    """Anti-fabrication / anti-truncation: for EVERY feat, the intro and
    each effect bullet extracted from the source must appear (whitespace/
    case/punctuation-insensitive) inside the built description."""
    want = oracle()
    problems = []
    for name, src in want.items():
        desc_n = _norm(values()[name]["description"])
        for sent in [src["intro"], *src["bullets"]]:
            sn = _norm(sent)
            if sn and sn not in desc_n:
                problems.append(f"{name}: source sentence missing: {sent[:50]!r}")
    assert not problems, \
        f"{len(problems)} missing sentence(s):\n  " + "\n  ".join(problems[:10])


def test_05_prerequisite_preserved_and_bullet_count():
    """For feats whose source has a Prerequisite, the description leads
    with 'Prerequisite:' and contains it; the number of '* ' bullet lines
    equals the source's effect-bullet count."""
    want = oracle()
    problems = []
    for name, src in want.items():
        d = values()[name]["description"]
        has_pre = bool(src["prereq"])
        if has_pre:
            if not d.startswith("Prerequisite:"):
                problems.append(f"{name}: desc should start with 'Prerequisite:'")
            if _norm("Prerequisite: " + src["prereq"]) not in _norm(d):
                problems.append(f"{name}: prereq {src['prereq']!r} not in desc")
        else:
            if d.startswith("Prerequisite:"):
                problems.append(f"{name}: has Prerequisite but source has none")
        n_bullets = len([l for l in d.splitlines() if l.strip().startswith("* ")])
        if n_bullets != len(src["bullets"]):
            problems.append(
                f"{name}: {n_bullets} bullet lines != source {len(src['bullets'])}")
    assert not problems, \
        f"{len(problems)} problem(s):\n  " + "\n  ".join(problems[:10])


def test_06_category_counts_match_source():
    """The per-category roster matches the 2024 chapter: 4 Origin, 2
    General, 4 Fighting Style, 7 Epic Boon (17 total). Guards against a
    re-pinned span that dropped/misasigned feats."""
    want = oracle()
    from collections import Counter
    cnt = Counter(v["category"] for v in want.values())
    for cat, n in EXPECTED_CATEGORIES.items():
        assert cnt.get(cat, 0) == n, \
            f"source category {cat!r}: {cnt.get(cat, 0)} != {n}"
    assert len(values()) == EXPECTED_COUNT, \
        f"built {len(values())} feats, expected {EXPECTED_COUNT}"


def test_07_no_extraction_artifacts():
    """No running header, no literal escapes, no mid-word wrap artifact
    ('Dexterit y'), no stray page number at a description end."""
    problems = []
    for name, rec in values().items():
        d = rec["description"]
        if "System Reference" in d:
            problems.append(f"{name}: running header")
        if re.search(r"\\[nrt]", d):
            problems.append(f"{name}: literal escape")
        if "Dexterit y" in d or re.search(r"[a-z]{2,} [a-z]{1,2} \d", d):
            pass  # (informational only)
        if "dexterit y" in d.lower():
            problems.append(f"{name}: 'Dexterit y' artifact")
        if re.search(r"\d{3}$", d.strip()):
            problems.append(f"{name}: ends in a 3-digit page number")
        # 'D20' must NOT be mangled to 'D'
        if re.search(r"\bD \b| D Test|fails a D\b", d):
            problems.append(f"{name}: 'D20' appears mangled")
    assert not problems, \
        f"{len(problems)} artifact(s):\n  " + "\n  ".join(problems[:10])


def test_08_coverage_vs_2010s_direction_check():
    """Every 2010s feat (Grappler) survives into the 2024 build (2024
    only widens the roster). Exact-equality is NOT asserted because the
    2024 SRD has 16 more feats than the 1-feat legacy file."""
    with open(V1_FILE, encoding="utf-8") as f:
        ref = set(json.load(f)["values"].keys())
    got = set(values())
    missing = ref - got
    assert not missing, f"2010s feats missing from 2024 build: {sorted(missing)}"
    assert len(got) >= len(ref), \
        f"2024 roster {len(got)} smaller than 2010s {len(ref)}"


# ---------------------------------------------------------------------------
# Plain-python runner (no pytest required).
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if not V2_FILE.exists():
        print(f"  (no {V2_FILE.name} yet -- build_feats.py has not "
              f"produced output)")
        raise SystemExit(1)
    tests = [
        test_01_envelope_and_license,
        test_02_exact_v2_key_set,
        test_03_roster_equals_source,
        test_04_every_source_sentence_present_in_description,
        test_05_prerequisite_preserved_and_bullet_count,
        test_06_category_counts_match_source,
        test_07_no_extraction_artifacts,
        test_08_coverage_vs_2010s_direction_check,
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
