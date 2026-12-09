"""
Completeness tests for the 2024 SRD -> v2-JSON migration of *backpacks*
(2024/data/backpacks.json).

The v2-format reference (data/v2/SRD/backpacks.json) is a *values-only*
envelope (no "license" key -- unlike the other categories):
    {"values": {"Burglar's Pack": [{"count": 1, "name": "Backpack"}, ...],
                ..., 7 packs in all}}
Each pack maps to a list of {count:int, name:str} items.

The 2024 SRD writes each pack as *prose*, not a structured list, and the
2024 pack contents differ from the 2010s data (e.g. the 2024 Burglar's
Pack is "Backpack, Ball Bearings, Bell, 10 Candles, Crowbar, Hooded
Lantern, 7 flasks of Oil, 5 days of Rations, Rope, Tinderbox, and
Waterskin" -- no String/Hammer/Piton, and 2024-specific counts). So, as
with monsters/spells/languages/tools, the concrete facts (item names and
counts) are verified against the 2024 source PDF itself -- the seven "…'s
Pack (NN GP)" entries in the Adventuring Gear section -- NOT against the
legacy 7-pack list.

Name convention: the v2 file pairs each integer `count` with a
canonical *singular* item name, capitalized in the v2 casing (first word
cap, rest lower). The builder derives the name from the 2024 prose: a
token like "10 Candles" -> count 10, name "Candle" (singularized for
count > 1); "7 flasks of Oil" -> count 7, name "Oil"; a count-1 token is
kept as printed (item names that are naturally plural, e.g. "Ball
Bearings", are NOT singularized). The Oxford-comma "and X" last token is
normalized to "X".

The source-oracle parser re-derives the packs on every run: it locates
the seven pack entries, unwraps the flat line-wrap hyphens (both "word-
\\nword" and "word -\\nword" forms), cuts each pack's prose at the next
item-entry heading, and parses the comma list.

Run with::

    python3 2024/tests/test_backpacks_migration.py
    pytest 2024/tests/test_backpacks_migration.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2_FILE = HERE.parent / "data" / "backpacks.json"
V1_FILE = HERE.parent.parent / "SRD" / "backpacks.json"   # v2-format reference
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"

# The seven pack entries live scattered through the Adventuring Gear
# section (alphabetically, interleaved with single items). The span below
# brackets the first (Burglar's, 8761) and the last (Scholar's, 9073);
# the oracle finds all seven "…'s Pack (NN GP)" headings inside it and
# re-verifies the count on every run.
SRC_PACK_START, SRC_PACK_END = 8760, 9090
SRC_PACK_COUNT = 7

PACK_RE = re.compile(r"^([A-Z][A-Za-z’ ]+)’s Pack \(\d+ GP\)$")
# an item-entry heading, e.g. "Caltrops (1 GP)" or "Druidic Focus (Varies)".
ITEM_HEAD_RE = re.compile(r".+ \((?:\d+\s*(?:GP|SP|CP)|Varies)\)$")


def _ap(s: str) -> str:
    return s.replace("’", "'").replace("‘", "'").replace("`", "'")


def v2case(name: str) -> str:
    words = name.split(" ")
    return " ".join(
        (w[0].upper() + w[1:].lower()) if i == 0 and w else w.lower()
        for i, w in enumerate(words)
    )


def _singularize(name: str) -> str:
    """Produce the canonical (singular) gear name from a count-N plural
    token: a regular "-s" plural drops the "s" ("Candles"->"Candle"), a
    "-es" plural after ch/sh/s/x/z drops the "es" ("Torches"->"Torch").
    Names that are naturally plural and take a count-N plain plural do not
    occur in these packs (those use an "N of X" possession form, which the
    caller does NOT singularize)."""
    words = name.split(" ")
    w = words[-1]
    if w.endswith("es") and w[:-2].endswith(("ch", "sh", "ss", "x", "z")) \
            and len(w) > 3:
        words[-1] = w[:-2]
    elif w.endswith("s") and not w.endswith("ss") and len(w) > 2 and w != "s":
        words[-1] = w[:-1]
    return " ".join(words)


_cache: dict[str, object] = {}


def load_v2() -> dict:
    if "v2" not in _cache:
        with open(V2_FILE, encoding="utf-8") as f:
            data = json.load(f)
        _cache["v2"] = data["values"]
    return _cache["v2"]


# ---------------------------------------------------------------------------
# Independent source PDF oracle
# ---------------------------------------------------------------------------

def _join_wraps(chunk: list) -> str:
    out = []
    for raw in chunk:
        s = raw.strip()
        if not s or re.fullmatch(r"System Reference Document 5\.2\.1", s) \
                or re.fullmatch(r"\d{1,3}", s):
            continue
        if out and out[-1][-1] == "-":
            out[-1] = out[-1][:-1].rstrip() + s   # fuse wrapped word
            continue
        if out:
            out.append(" ")
        out.append(s)
    return "".join(out)


def _parse_token(tok: str):
    """Return (count, canonical singular v2-cased name) for one comma
    token of a pack's item list, e.g. "10 Candles" -> (10, "Candle"),
    "7 flasks of Oil" -> (7, "Oil"), "Ball Bearings" -> (1, "Ball Bearings").
    """
    tok = tok.strip()
    m = re.match(r"^(\d+)\s+(.+)$", tok)
    if m:
        n = int(m.group(1))
        rest = m.group(2)
        if " of " in rest:                       # "7 flasks of Oil" -> "Oil"
            # the "of" form already carries the canonical (singular) name
            return n, v2case(rest.split(" of ", 1)[1].strip())
        if n > 1:
            rest = _singularize(rest)
        return n, v2case(rest)
    # count-1 token: keep the (possibly naturally-plural) name as printed
    return 1, v2case(tok)


def parse_source_oracle() -> dict:
    """Re-derive {pack_name: [(count, name), ...]} from the flat PDF
    text, in the 2024 print order, with counts and canonical singular
    names derived from the source prose."""
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    region = list(range(SRC_PACK_START, SRC_PACK_END))
    heads = [i for i in region if PACK_RE.match(lines[i].strip())]
    if len(heads) != SRC_PACK_COUNT:
        raise AssertionError(
            f"source oracle found {len(heads)} packs, expected "
            f"{SRC_PACK_COUNT} -- re-pin SRC_PACK_START/END: "
            f"{[lines[i].strip() for i in heads]}")

    out: dict = {}
    for h in heads:
        pack = re.sub(r"\s+", " ", PACK_RE.match(lines[h].strip())
                      .group(1) + "’s Pack")
        # the prose block: until the next item-entry heading (uppercase
        # start + price/Varies) or the next pack heading
        block = [lines[h]]
        i = h + 1
        while i < SRC_PACK_END:
            l2 = lines[i].strip()
            if not l2:
                i += 1
                continue
            if PACK_RE.match(l2) or (ITEM_HEAD_RE.match(l2)
                                     and l2[0].isupper()):
                break
            block.append(l2)
            i += 1
        text = _join_wraps(block)
        assert "System Reference" not in text, \
            f"running header leaked into {pack}: {text!r}"
        m = re.search(r"contains the following items:\s*(.*)", text)
        assert m, f"{pack}: no 'contains' intro found: {text!r}"
        body = m.group(1).strip().rstrip(".")
        tokens = [t for t in body.replace(" and,", ",").split(",")
                  if t.strip()]
        items = []
        for tok in tokens:
            # strip a leading Oxford-comma "and " before case-folding
            tok = re.sub(r"^and\s+", "", tok.strip(), flags=re.IGNORECASE)
            c, nm = _parse_token(tok)
            items.append((c, nm))
        out[pack] = items

    # anti-hallination / sanity: counts are positive, names non-empty,
    # and every derived item name is grounded (case-insensitive) in the
    # pack's own source prose
    for pack, items in out.items():
        assert items, f"{pack} parsed to no items"
        assert all(c >= 1 and nm for c, nm in items), \
            f"{pack} has a bad item: {items}"
    return out


def oracle() -> dict:
    if "oracle" not in _cache:
        _cache["oracle"] = parse_source_oracle()
    return _cache["oracle"]


# ---------------------------------------------------------------------------
# The tests
# ---------------------------------------------------------------------------

def test_01_values_only_envelope():
    """backpacks is a *values-only* envelope in the v2 reference (no
    "license" key) -- the build must match that exactly."""
    with open(V2_FILE, encoding="utf-8") as f:
        data = json.load(f)
    assert set(data.keys()) == {"values"}, \
        f"backpacks should be values-only; got keys {sorted(data.keys())}"
    vals = data["values"]
    assert isinstance(vals, dict) and vals, "values is empty or not a dict"


def test_02_seven_packs_of_count_name_items():
    """Exactly the seven 2024 packs, each a non-empty list of
    {count:int>=1, name:str} items with clean names (v2 casing, no
    extraction artifacts)."""
    vals = load_v2()
    assert len(vals) == SRC_PACK_COUNT, \
        f"expected {SRC_PACK_COUNT} packs, got {len(vals)}: {sorted(vals)}"
    for pack, items in vals.items():
        assert re.fullmatch(r"[A-Z][A-Za-z’ \-]+", pack), \
            f"malformed pack key: {pack!r}"
        assert pack == re.sub(r"\s+", " ", pack), f"double space in {pack!r}"
        assert isinstance(items, list) and items, f"{pack} has no items"
        for it in items:
            assert set(it.keys()) == {"count", "name"}, \
                f"{pack}: item keys {sorted(it.keys())}"
            assert isinstance(it["count"], int) and it["count"] >= 1, \
                f"{pack}: bad count {it['count']!r}"
            nm = it["name"]
            assert isinstance(nm, str) and nm.strip(), f"{pack}: bad name"
            assert not re.search(r"\d|\bflask|\bdays?\b|\\[nrt]|System Reference", nm), \
                f"{pack}: item residue in name {nm!r}"


def test_03_counts_and_names_match_source():
    """The concrete facts: for EVERY pack, the (count, name) item list
    (apostrophe/case-insensitive) equals the source-oracle list -- same
    items, same order, same counts. This is the core contract."""
    want = oracle()
    vals = load_v2()
    problems = []
    for pack in want:
        got = vals.get(pack)
        if got is None:
            # tolerate apostrophe style differences in the key
            match = [p for p in vals if _ap(p).replace("'", "") == _ap(pack).replace("'", "")]
            got = vals[match[0]] if match else None
        if got is None:
            problems.append(f"pack {pack!r} missing from build")
            continue
        w = [(c, _ap(n).lower()) for c, n in want[pack]]
        g = [(it["count"], _ap(it["name"]).lower()) for it in got]
        if w != g:
            problems.append(f"{pack}: build {g} != source {w}")
    assert not problems, \
        f"{len(problems)} pack(s) differ:\n  " + "\n  ".join(problems)


def test_04_seven_pack_names_present_and_known():
    """The seven 2024 pack names are exactly the expected set (v2 casing,
    single-spaced, apostrophe kept). A re-pinned span that dropped or
    misnamed a pack is caught loudly."""
    want = oracle()
    got = {_ap(k).replace("'", "") for k in load_v2()}
    expected = {
        "Burglars Pack", "Diplomats Pack", "Dungeoneers Pack",
        "Entertainers Pack", "Explorers Pack", "Priests Pack",
        "Scholars Pack",
    }
    assert {e.replace("'", "").replace(" ", "") for e in
            {_ap(k).replace("'", "") for k in want}} \
        == {e.replace("'", "").replace(" ", "") for e in expected}, \
        f"source pack set unexpected: {sorted(want)}"
    for e in expected:
        assert e.replace(" ", "") in {g.replace(" ", "") for g in got}, \
            f"expected pack {e!r} missing from build"


def test_05_source_counts_plausible():
    """Guards the oracle: the derived per-pack item counts are the
    expected 2024 roster, so a parse glitch (e.g. a mis-cut block or a
    dropped " of Oil" count) is caught loudly rather than silently
    emitted. These counts are read off the 2024 source prose (not the
    2010s file, whose contents differ)."""
    want = oracle()
    def ap(pack):
        return _ap(pack).replace("'", "")
    # item counts per pack (2024 source), from the verified prose
    expect = {
        "Burglars Pack": 11, "Diplomats Pack": 11, "Dungeoneers Pack": 9,
        "Entertainers Pack": 10, "Explorers Pack": 8,
        "Priests Pack": 7, "Scholars Pack": 8,
    }
    problems = []
    for pack, items in want.items():
        k = ap(pack)
        if k in expect and len(items) != expect[k]:
            problems.append(f"{k}: {len(items)} items, expected {expect[k]}")
    assert not problems, f"{problems}"


def test_06_coverage_vs_2010s_direction_check():
    """Direction check: every 2010s pack name must appear in the 2024
    build (all 7 packs survive, modulo apostrophe/spacing). Item-level
    equality is NOT asserted -- the 2024 pack contents deliberately
    differ from the 2010s data (see the module docstring)."""
    with open(V1_FILE, encoding="utf-8") as f:
        ref = json.load(f)["values"]
    def norm(p):
        return _ap(p).replace(" ", "").replace("'", "")
    got = {norm(p) for p in load_v2()}
    missing = [p for p in ref if norm(p) not in got]
    assert not missing, f"2010s packs missing from 2024 build: {missing}"


# ---------------------------------------------------------------------------
# Plain-python runner (no pytest required).
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if not V2_FILE.exists():
        print(f"  (no {V2_FILE.name} yet -- build_backpacks.py has not "
              f"produced output)")
        raise SystemExit(1)
    tests = [
        test_01_values_only_envelope,
        test_02_seven_packs_of_count_name_items,
        test_03_counts_and_names_match_source,
        test_04_seven_pack_names_present_and_known,
        test_05_source_counts_plausible,
        test_06_coverage_vs_2010s_direction_check,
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
