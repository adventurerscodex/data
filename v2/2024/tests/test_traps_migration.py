"""
Completeness tests for the 2024 SRD -> v2-JSON migration of *traps*
(2024/data/traps.json).

The v2-format reference (data/v2/SRD/traps.json) is a
{"license","values"} envelope; values maps each trap name to 12 fields:
    {activeElements, constantElements, countermeasure, description,
     dynamicElements, effect, initiative, isActive, level, name, threat,
     trigger}
In the 2010s file only `name`, `isActive` (False) and `description`
carried data -- the other 9 fields were all "" (the 2010s trap prose was
freeform with no metadata).

The 2024 SRD restructured traps: every entry now carries explicit
machine-readable metadata (the "Example Traps" section, lines
19411..19688, 8 entries):

    <Name>
    <Deadly|Nuisance> Trap (Levels N–M)          # may wrap 2 lines
    Trigger:  ...                                 # may wrap; may fuse a page header
    Duration: ...                                 # may wrap (3 lines max)
    <prose paragraphs; labeled sub-paragraphs are leading-space lines>
    [Levels ... table header + "N–M ..." rows]    # "At Higher Levels" table

KEY DOCUMENTED FIELD MAPPING (source is RICHER than the 2010s build
ever used; all fills are verbatim 2024 text, nothing invented):
  * threat  <- the severity word(s) from the "(Deadly|Nuisance) Trap"
    line: "Deadly" / "Nuisance" / "Deadly or Nuisance" (Rolling Stone
    is both, at different level ranges).
  * level   <- the level range(s) from the same line: "1–4", or "11–16
    or 17–20" for Rolling Stone (all "N–M" groups, " or "-joined; the
    source en dash is kept).
  * trigger <- the "Trigger:" line text (label dropped), wraps fused.
  * description <- the full 2024 entry text after the name + severity
    line: "Trigger: <t>\n\nDuration: <d>\n\n<prose paragraph>\n\n...\n\n
    <scaling table as 'header\\nrow\\nrow...' block>" -- 2024 wording,
    complete (includes Detect and Disarm / Destroy / Escape /
    At Higher Levels paragraphs and the scaling table), so it is
    strictly richer than the (2010s) 2010s descriptions.
  * isActive <- False (unchanged convention: a trap is inert until
    triggered).
  * the other 7 fields (activeElements, constantElements,
    countermeasure, dynamicElements, effect, initiative) <- "" (no 2024
    source data for them, exactly as the 2010s file left them).

ROSTER DELTA vs the 2010s file (11 -> 8), pinned both directions by
test_06 (balanced exactly):
    2010s 11 = 2 verbatim + 6 renamed + 3 dropped
    2024    8 = 2 verbatim + 6 rename-targets + 0 added
2024 renames: Fire-Breathing Statue -> Fire-Casting Statue, Pit (Hidden)
-> Hidden Pit, Pit (Spiked) -> Spiked Pit, Poison Darts -> Poisoned
Darts, Poison Needle -> Poisoned Needle, Rolling Sphere -> Rolling
Stone. Dropped: Pit (Locking), Pit (Simple), Sphere of Annihilation.

Traps keep their Source Title Case names (as the 2010s file did -- this
category does NOT v2case).

The source-oracle parser detects entry starts structurally (a name line
followed by a "X Trap (Levels" line), independent of scripts/, re-parses
all 8 entries every run and re-verifies the count.

Run with::

    python3 2024/tests/test_traps_migration.py
    pytest 2024/tests/test_traps_migration.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2_FILE = HERE.parent / "data" / "traps.json"
V1_FILE = HERE.parent.parent / "SRD" / "traps.json"          # v2-format ref
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"

# "Example Traps" .. before "Combat Encounters"
SRC_START, SRC_END = 19411, 19689
SRC_COUNT = 8

EXPECTED_KEYS = {
    "activeElements", "constantElements", "countermeasure", "description",
    "dynamicElements", "effect", "initiative", "isActive", "level", "name",
    "threat", "trigger",   # 12 v2 keys
}
EMPTY_FIVE = ["activeElements", "constantElements", "countermeasure",
              "dynamicElements", "effect", "initiative"]

RENAMES = {
    "Fire-Breathing Statue": "Fire-Casting Statue",
    "Pit (Hidden)": "Hidden Pit",
    "Pit (Spiked)": "Spiked Pit",
    "Poison Darts": "Poisoned Darts",
    "Poison Needle": "Poisoned Needle",
    "Rolling Sphere": "Rolling Stone",
}
DROPPED = {"Pit (Locking)", "Pit (Simple)", "Sphere of Annihilation"}
ADDED = set()

NAME_LINE = re.compile(r"^[A-Z][A-Za-z’’,\- ]+$")
SEV_LINE = re.compile(r"^(Deadly|Nuisance) Trap \(Levels")
LEVELS = re.compile(r"(\d+–\d+)")
SEVWORD = re.compile(r"\b(Deadly|Nuisance) Trap\b")
TABLE_ROW = re.compile(r"^\d+–\d+")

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


def _clean(s: str) -> str:
    return re.sub(r"System Reference[\s\S]*$", "", s).rstrip()


def _fuse_para(lines: list) -> str:
    """Join wrapped lines; a trailing hyphen is a soft wrap (drop+fuse)."""
    out: list = []
    for ln in lines:
        ln = ln.rstrip()
        if not ln:
            continue
        if out and out[-1].endswith("-"):
            out[-1] = out[-1][:-1].rstrip() + ln
        elif out:
            out[-1] = out[-1] + " " + ln
        else:
            out.append(ln)
    return re.sub(r"\s{2,}", " ", " ".join(out)).strip()


def _read_labeled(lines: list, i: int) -> tuple:
    """Read a 'Trigger: ...'/'Duration: ...' line that may wrap. The
    2024 layout splits these across lines with NO hyphen (the fragment
    just lower-cases on), so continuation lines are the ones starting
    with a LOWER-CASE letter (Trigger values / prose always start
    mid/upper-case). Returns (text, next_i)."""
    text = re.sub(r"^(Trigger|Duration):\s*", "", lines[i].strip())
    i += 1
    while i < len(lines):
        s = lines[i].strip()
        if not s or re.fullmatch(r"\d{1,3}", s):
            break
        if s.startswith("Trigger:") or s.startswith("Duration:") \
                or SEV_LINE.match(s):
            break
        if s and s[0].islower():
            text = text.rstrip() + " " + s
            i += 1
            continue
        break
    return re.sub(r"\s{2,}", " ", text).strip(), i


def parse_source_oracle() -> dict:
    """Re-derive {name: {threat, level, trigger, description, isActive}}
    for all 8 traps from the flat 2024 'Example Traps' section."""
    lines = [_clean(l) for l in
             Path(PDF_TXT).read_text(encoding="utf-8").split("\n")[
                 SRC_START:SRC_END]]
    starts = [i for i in range(len(lines) - 1)
              if NAME_LINE.match(lines[i].strip())
              and SEV_LINE.match(lines[i + 1].strip())]
    if len(starts) != SRC_COUNT:
        raise AssertionError(
            f"source oracle found {len(starts)} traps, expected "
            f"{SRC_COUNT} -- re-pin SRC_START/SRC_END: "
            f"{[lines[i].strip() for i in starts]}")

    out: dict = {}
    for k, st in enumerate(starts):
        name = lines[st].strip()
        end = starts[k + 1] if k + 1 < len(starts) else len(lines)

        # severity line (1-2 lines, ends with ")")
        sev = lines[st + 1].strip()
        j = st + 2
        while not sev.endswith(")") and j < end:
            sev = sev + " " + lines[j].strip()
            j += 1
        threat = " or ".join(SEVWORD.findall(sev))
        level = " or ".join(LEVELS.findall(sev))

        # Trigger line (+ lower-case continuations)
        ti = next(i for i in range(j, end)
                  if lines[i].strip().startswith("Trigger:"))
        trigger, j = _read_labeled(lines, ti)

        # Duration line (+ lower-case continuations)
        di = next(i for i in range(j, end)
                  if lines[i].strip().startswith("Duration:"))
        duration, j = _read_labeled(lines, di)

        # body: prose paragraphs + optional scaling table (raw lines keep
        # the leading-space sub-paragraph signal)
        body_raw = []
        for ln in lines[j:end]:
            s = ln.rstrip()
            if not s.strip() or re.fullmatch(r"\d{1,3}", s.strip()):
                continue
            t = s.strip()
            if t.startswith("Trigger:") or t.startswith("Duration:"):
                continue
            body_raw.append(s)
        body = _assemble_body_raw(body_raw)

        desc = "\n\n".join(
            [f"Trigger: {trigger}", f"Duration: {duration}", *body])
        out[name] = {"isActive": False,
                     "threat": threat, "level": level,
                     "trigger": trigger, "description": desc}
        # sanity: complete entries
        assert threat in ("Deadly", "Nuisance", "Deadly or Nuisance"), \
            f"{name}: threat {threat!r}"
        assert re.fullmatch(r"\d+–\d+( or \d+–\d+)?", level), \
            f"{name}: level {level!r}"
        assert trigger, f"{name}: empty trigger"
    return out


def _assemble_body_raw(raw_parts: list) -> list:
    """raw_parts = RIGHT-side, header-cleaned body lines. A leading space
    marks a new (labeled) sub-paragraph; a 'Levels ...' line starts the
    At-Higher-Levels scaling table (rows 'N–M ...', which may wrap and
    end in a fused running header). Returns paragraph strings with the
    table rendered as 'header\\nrow\\nrow...'."""
    paragraphs: list = []
    cur: list = []
    table: list = []
    in_table = False

    def flush():
        if cur:
            paragraphs.append(_fuse_para(cur))
            cur.clear()

    def flush_table():
        nonlocal in_table
        if in_table:
            paragraphs.append("\n".join(table))
            table.clear()
            in_table = False

    for s in raw_parts:
        t = s.strip()
        if not t or re.fullmatch(r"\d{1,3}", t):
            continue
        if t.startswith("Levels "):
            flush()
            in_table = True
            table = [re.sub(r"\s{2,}", " ", t)]
            continue
        if in_table:
            if TABLE_ROW.match(t):
                table.append(re.sub(r"\s{2,}", " ", t))
            else:
                last = table[-1]
                if last.endswith("-"):
                    last = last[:-1].rstrip()
                table[-1] = re.sub(r"\s{2,}", " ", last + " " + t).strip()
            continue
        if s.startswith(" "):
            flush()
            cur = [s[1:]]
        elif cur:
            cur.append(t)
        else:
            cur = [t]
    flush()
    flush_table()
    return paragraphs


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


def test_02_exact_v2_key_set_and_types():
    """8 records; each has exactly the 12 v2 keys; name==key; isActive is
    a bool (False); the 7 metadata fields without 2024 data are ""."""
    v = values()
    assert len(v) == SRC_COUNT, f"expected {SRC_COUNT}, got {len(v)}"
    for name, rec in v.items():
        assert set(rec.keys()) == EXPECTED_KEYS, \
            f"{name} keys {sorted(rec.keys())}"
        assert rec["name"] == name, f"{name}: name field {rec['name']!r}"
        assert rec["isActive"] is False, f"{name}: isActive {rec['isActive']!r}"
        for f in EMPTY_FIVE:
            assert rec[f] == "", f"{name}: {f} should be '', got {rec[f]!r}"


def test_03_all_fields_match_source():
    """THE core contract: threat, level, trigger, and the full
    description of EVERY trap equal the 2024 source (oracle)."""
    src = oracle()
    got = values()
    assert set(got) == set(src), \
        f"built roster differs from source: {sorted(set(got) ^ set(src))}"
    problems = []
    for name, rec in got.items():
        s = src[name]
        for f in ("threat", "level", "trigger", "description", "isActive"):
            if rec[f] != s[f]:
                problems.append(f"{name}.{f}: built {str(rec[f])[:60]!r} "
                                f"!= source {str(s[f])[:60]!r}")
    assert not problems, \
        f"{len(problems)} field(s) differ:\n  " + "\n  ".join(problems[:15])


def test_04_description_structure_and_grounding():
    """description starts with the 'Trigger:' + 'Duration:' lines and
    ends cleanly; verbatim 2024 source fragments (incl. a scaling-table
    row) appear in the right traps -- independent grounding probes."""
    v = values()
    for name, rec in v.items():
        d = rec["description"]
        assert d.startswith("Trigger: "), \
            f"{name}: description must start with 'Trigger: ' ({d[:40]!r})"
        assert "\n\nDuration: " in d, f"{name}: missing Duration line"
        # entries end with prose (. , ) ), OR with a complete At-Higher-
        # Levels scaling-table row (e.g. "120-foot Cone", "17–20 99
        # (18d10) 19") -- never mid-word, never a header/page fragment.
        dr = d.rstrip()
        lastline = dr.rsplit("\n", 1)[-1]
        ends_prose = dr.endswith((".", ",", ")"))
        ends_table = bool(re.fullmatch(r"[\d\w\-–() ]+", lastline))
        ok_end = ends_prose or ends_table
        assert ok_end, f"{name}: description does not end cleanly: {dr[-30:]!r}"
    probes = [
        ("Collapsing Roof",
         "Rubble from the collapse turns the trapped area into Difficult Terrain."),
        ("Collapsing Roof", "17–20 99 (18d10) 19"),       # scaling table row
        ("Falling Net", "The target succeeds automatically if it’s Huge or larger."),
        ("Fire-Casting Statue", "such as a dragon or a wizard."),
        ("Hidden Pit", "The lid remains open thereafter."),
        ("Poisoned Darts", "taking 3 (1d6) Poison damage per dart."),
        ("Poisoned Needle", "The creature makes a DC 11 Constitution saving throw."),
        ("Rolling Stone", "the stone gets a +8 bonus on its Initiative roll."),
        ("Spiked Pit",
         "takes 3 (1d6) Bludgeoning damage from the fall plus 9 (2d8) Piercing damage from the spikes."),
        # a fused duration (3-line wrap in the source)
        ("Poisoned Darts",
         "Duration: Instantaneous, and the trap resets at the start of the "
         "next turn if it has activated fewer than three times"),
    ]
    for key, frag in probes:
        assert frag in v[key]["description"], \
            f"{key}: source fragment {frag[:50]!r} missing from description"
    # a fused trigger (2-line wrap) made it into the trigger field too
    assert v["Poisoned Needle"]["trigger"] == \
        ("A creature opens the trap’s lock improperly or fails to disarm "
         "the trap"), \
        f"Poisoned Needle trigger: {v['Poisoned Needle']['trigger']!r}"


def test_05_threat_and_level_fields():
    """threat in the 2024 severity vocabulary; level the verbatim range;
    the dual-severity Rolling Stone case is explicit."""
    v = values()
    for name, rec in v.items():
        assert rec["threat"] in ("Deadly", "Nuisance", "Deadly or Nuisance"), \
            f"{name}: threat {rec['threat']!r}"
        assert re.fullmatch(r"\d+–\d+( or \d+–\d+)?", rec["level"]), \
            f"{name}: level {rec['level']!r}"
        assert rec["trigger"].strip(), f"{name}: empty trigger"
    assert v["Collapsing Roof"]["threat"] == "Deadly"
    assert v["Collapsing Roof"]["level"] == "1–4"
    assert v["Falling Net"]["threat"] == "Nuisance"
    assert v["Rolling Stone"]["threat"] == "Deadly or Nuisance"
    assert v["Rolling Stone"]["level"] == "11–16 or 17–20"


def test_06_roster_delta_vs_2010s_both_directions():
    """The 11 -> 8 delta pinned in BOTH directions: 2 verbatim + 6
    renamed + 3 dropped (2010s), 2 + 6 targets + 0 added (2024)."""
    with open(V1_FILE, encoding="utf-8") as f:
        ref = set(json.load(f)["values"].keys())
    got = set(values())
    assert len(ref) == 11 and len(got) == SRC_COUNT

    for old, new in RENAMES.items():
        assert old in ref, f"rename source not a 2010s key: {old!r}"
        assert new in got, f"rename target missing from build: {new!r}"
        assert old not in got, f"2010s name kept in 2024 build: {old!r}"
    assert DROPPED & ref == DROPPED, "dropped-set keys not 2010s keys"
    assert not (DROPPED & got), f"2024-dropped traps still present: " \
                                f"{sorted(DROPPED & got)}"
    verbatim = ref & got
    assert verbatim == {"Collapsing Roof", "Falling Net"}, \
        f"verbatim overlap {sorted(verbatim)}"
    unexplained_gone = (ref - got) - set(RENAMES) - DROPPED
    assert not unexplained_gone, \
        f"2010s traps gone for no documented reason: {sorted(unexplained_gone)}"
    unexplained_added = (got - ref) - set(RENAMES.values()) - ADDED
    assert not unexplained_added, \
        f"2024 traps with no documented origin: {sorted(unexplained_added)}"


def test_07_no_extraction_artifacts():
    """No running header, no bare page numbers, no double-space, and no
    un-fused mid-word wrap residue in any description/trigger."""
    v = values()
    residues = ("Blud geoning", "Percep tion", "trig gers", "suc cess",
                "suc ceed", "crea ture", "In vestigation", "Athlet ics",
                "ob scured", "charac ter", "char acts", "think ing",
                "un detectable")
    problems = []
    for name, rec in v.items():
        for f in ("description", "trigger", "threat", "level"):
            t = rec[f]
            if "System Reference" in t:
                problems.append(f"{name}.{f}: running header")
            if "  " in t or re.search(r"^[ \t]", t) or t != t.strip():
                problems.append(f"{name}.{f}: stray whitespace")
            if re.search(r"\n\s*\d{3}\s*\n", t):
                problems.append(f"{name}.{f}: bare page number")
            for r in residues:
                if r in t:
                    problems.append(f"{name}.{f}: un-fused wrap {r!r}")
    assert not problems, \
        f"{len(problems)} artifact(s):\n  " + "\n  ".join(problems[:10])


def test_08_build_report_documents_decisions():
    """The build report documents the field mapping (severity->
    threat/level, Trigger->trigger) and the roster delta."""
    report = HERE.parent / "data" / "traps.build-report.json"
    with open(report, encoding="utf-8") as f:
        rep = json.load(f)
    joined = json.dumps(rep).lower()
    for token in ("threat", "trigger", "renam", "drop", "2010s"):
        assert token in joined, f"build report missing note about {token!r}"


# ---------------------------------------------------------------------------
# Plain-python runner (no pytest required).
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if not V2_FILE.exists():
        print(f"  (no {V2_FILE.name} yet -- build_traps.py has not "
              f"produced output)")
        raise SystemExit(1)
    tests = [
        test_01_envelope_and_license,
        test_02_exact_v2_key_set_and_types,
        test_03_all_fields_match_source,
        test_04_description_structure_and_grounding,
        test_05_threat_and_level_fields,
        test_06_roster_delta_vs_2010s_both_directions,
        test_07_no_extraction_artifacts,
        test_08_build_report_documents_decisions,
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
