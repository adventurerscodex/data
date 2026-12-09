"""
Completeness tests for the 2024 SRD -> v2-JSON migration of *weapons*
(2024/data/weapons.json).

The v2-format reference (data/v2/SRD/weapons.json) is a
{"license","values"} envelope; values maps each weapon name to 11 fields:
    {currencyDenomination, damage, damageType, handedness, name, price,
     proficiency, property, range, type, weight}

The *concrete facts* (damage, type, weight, price, currency, range, ...) all
come from the 2024 source table, never from the 2010s file. The 2024 table
is a flat table with the columns "Name  Damage  Properties  Mastery  Weight
Cost" -- one row per weapon, grouped under four headings:
    Simple Melee Weapons      Simple Ranged Weapons
    Martial Melee Weapons     Martial Ranged Weapons
Four rows wrap across two flat lines because the Properties overflow the
line width (Light Crossbow, Heavy Crossbow, Longbow, Musket -- the second
line is the bare "Two-Handed"); the Pistol row has the running header fused
onto its tail ("...250 GPSystem Reference Document 5.2.1").

ROSTER DELTA (2024 is a roster-*change* category, like monsters/languages):
  * 34 of the 2010s weapon names appear verbatim as 2024 keys.
  * 3 crossbows are RENAMED by the 2024 SRD: the 2010s file keys them
    "Crossbow light / hand / heavy" but the 2024 table prints "Light
    Crossbow / Hand Crossbow / Heavy Crossbow", which v2case (first word
    cap, rest lower) renders "Light crossbow / Hand crossbow / Heavy
    crossbow". The build uses the 2024 table names as keys.
  * "Net" is DROPPED -- the 2024 SRD removed the Net (its 2010s entry had an
    empty damage/dmgType anyway).
  * "Musket" and "Pistol" are ADDED (2024 new firearms).
  => 37 (2010s) - 1 (Net) + 2 (Musket, Pistol) = 38 keys.
test_06 pins this roster delta exactly (in BOTH directions).

V2 KEY / NAME convention: v2case of the 2024 table name -- first word
capitalized, remaining words lowercased, spaces/hyphens preserved ("Light
Hammer" -> "Light hammer", "War Pick" -> "War pick", "Greatclub" stays
fused).

FIELD derivation (pinned by tests):
  * type (Melee|Ranged) and proficiency (Simple|Martial): from the group
    heading the row sits under.
  * handedness: "Two-Handed" if the properties list two-handed; else
    "One or Two Handed" if Versatile; else "One-Handed". ("Two-Handed" is
    consumed into handedness and NOT repeated in `property`.)
  * property: the property tokens in their 2024 source order (parenthetical
    annotations like "(unless mounted)" stripped), joined as "X" / "X and
    Y" / "X, Y and Z"; the em-dash "—" (no properties) -> "".
  * damage: the source damage dice, plus " or <d>" when Versatile (e.g.
    "1d8 or 1d10"); range-bearing weapons carry " or ..." NOT -- range goes
    in its own field.
  * range: the "Ammunition (Range X/Y)" or "Thrown (Range X/Y)" value, else
    "".
  * price: float of the cost; currencyDenomination from the unit
    (GP/SP/CP). weight: float ("1/4" -> 0.25, "—" -> 0.0, "4" -> 4.0).
  * the 2024 "Mastery" column (Slow/Vex/Nick/Sap/Topple/Push/Graze/Cleave)
    has NO v2 field and is DROPPED (documented in the build report), as is
    Lance's "(unless mounted)" usage note.

The source-oracle parser re-derives all 38 rows on every run
(lines 8308..8358, the four group headings .. the "Armor" heading),
independent of scripts/, and re-verifies the count + per-group split.

Run with::

    python3 2024/tests/test_weapons_migration.py
    pytest 2024/tests/test_weapons_migration.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2_FILE = HERE.parent / "data" / "weapons.json"
V1_FILE = HERE.parent.parent / "SRD" / "weapons.json"        # v2-format ref
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"

# The Weapons table: the four group headings .. just before "Armor".
SRC_START, SRC_END = 8308, 8360
SRC_COUNT = 38

GROUPS = {
    "Simple Melee Weapons": ("Simple", "Melee"),
    "Simple Ranged Weapons": ("Simple", "Ranged"),
    "Martial Melee Weapons": ("Martial", "Melee"),
    "Martial Ranged Weapons": ("Martial", "Ranged"),
}
# per-group row counts in the 2024 table
EXPECTED_GROUPS = {"Simple-Melee": 10, "Simple-Ranged": 4,
                   "Martial-Melee": 18, "Martial-Ranged": 6}

# a wrapped row ends with this (mastery, then weight/cost) -- the ONLY
# legitimate standalone continuation lines are "Two-Handed" (a property on
# its own line) or a tail like "Push 18 lb. 50 GP".
TAIL = re.compile(
    r"^(?P<m>[A-Z][A-Za-z]*) (?P<w>\d+(?:/\d+)?)(?: lb\.)? "
    r"(\d[\d,]*) (GP|SP|CP)$")

ROW = re.compile(
    r"^(?P<name>.+?) (?P<dmg>\d+d\d+|\d+) (?P<dmgtype>Bludgeoning|Piercing|Slashing) "
    r"(?P<props>.*?) (?P<mastery>[A-Za-z]+) (?P<w>\d+(?:/\d+)?|—)(?: lb\.)? "
    r"(?P<cost>\d[\d,]*) (?P<cur>GP|SP|CP)$")

RANGE_T = re.compile(r"Thrown \(Range (\d+/\d+)[^)]*\)")
RANGE_A = re.compile(r"Ammunition \(Range (\d+/\d+)[^)]*\)")
VERS = re.compile(r"Versatile \((\d+d\d+)\)")

EXPECTED_KEYS = {
    "currencyDenomination", "damage", "damageType", "handedness", "name",
    "price", "proficiency", "property", "range", "type", "weight",   # 11
}

# Roster delta pinned to the 2010s file (both directions):
XALIAS = {"Crossbow light": "Light crossbow",
          "Crossbow hand": "Hand crossbow",
          "Crossbow heavy": "Heavy crossbow"}
X_DROPPED = {"Net"}
X_ADDED = {"Musket", "Pistol"}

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


def v2case(s: str) -> str:
    """'Light Hammer' -> 'Light hammer'; 'War Pick' -> 'War pick';
    'Greatclub' stays 'Greatclub' (first word cap, rest lower)."""
    w = s.strip().split(" ")
    return " ".join([w[0]] + [x.lower() for x in w[1:]])


# ---------------------------------------------------------------------------
# Independent source PDF oracle
# ---------------------------------------------------------------------------

def _collect_rows(lines: list) -> list:
    """Return [(row_text, proficiency, type), ...] in table order."""
    rows: list = []
    cur = None
    prof = typ = None

    def flush():
        nonlocal cur
        if cur is not None:
            rows.append((cur, prof, typ))
            cur = None

    for raw in lines[SRC_START:SRC_END]:
        ln = re.sub(r"System Reference[\s\S]*$", "", raw).rstrip().strip()
        if not ln or re.fullmatch(r"\d{1,3}", ln):
            continue
        if ln == "Armor":
            break
        if ln in GROUPS:
            flush()
            prof, typ = GROUPS[ln]
            continue
        is_cont = (ln == "Two-Handed") or (cur is not None and TAIL.match(ln))
        if is_cont:
            cur += " " + ln
        else:
            flush()
            cur = ln
    flush()
    return rows


def _derive(row: str, prof: str, typ: str) -> dict:
    g = ROW.match(row)
    if g is None:
        raise AssertionError(f"source oracle: unparseable row {row!r}")
    g = g.groupdict()
    props_raw = g["props"]
    toks = []
    if props_raw != "—":
        for p in props_raw.split(","):
            toks.append(re.sub(r"\s*\(.*?\)\s*$", "", p).strip())
    two = any(t.startswith("Two-Handed") for t in toks)
    ver = VERS.search(props_raw)
    handed = ("Two-Handed" if two
              else "One or Two Handed" if ver else "One-Handed")
    out = [t for t in toks if not t.startswith("Two-Handed")]
    rt = RANGE_T.search(props_raw)
    ra = RANGE_A.search(props_raw)
    rng = (rt or ra).group(1) if (rt or ra) else ""
    dmg = g["dmg"] + (f" or {ver.group(1)}" if ver else "")
    n = len(out)
    prop = ("" if n == 0 else
            out[0] if n == 1 else
            f"{out[0]} and {out[1]}" if n == 2 else
            ", ".join(out[:-1]) + " and " + out[-1])
    w = g["w"]
    wp = w.split("/")
    weight = 0.0 if w == "—" else (int(wp[0]) / int(wp[1]) if len(wp) == 2
                                   else float(wp[0]))
    return {
        "currencyDenomination": g["cur"],
        "damage": dmg,
        "damageType": g["dmgtype"],
        "handedness": handed,
        "name": v2case(g["name"]),
        "price": float(g["cost"].replace(",", "")),
        "proficiency": prof,
        "property": prop,
        "range": rng,
        "type": typ,
        "weight": weight,
    }


def parse_source_oracle() -> dict:
    """Re-derive {v2name: {11 fields}} from the flat 2024 weapons table."""
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    raw_rows = _collect_rows(lines)
    if len(raw_rows) != SRC_COUNT:
        raise AssertionError(
            f"source oracle found {len(raw_rows)} weapon rows, expected "
            f"{SRC_COUNT} -- re-pin SRC_START/SRC_END: "
            f"{[r.split()[0] for r, _, _ in raw_rows]}")

    from collections import Counter
    cnt = Counter(f"{p}-{t}" for _, p, t in raw_rows)
    for key, n in EXPECTED_GROUPS.items():
        if cnt.get(key, 0) != n:
            raise AssertionError(f"group {key}: {cnt.get(key)} != {n}: {dict(cnt)}")

    out: dict = {}
    for row, prof, typ in raw_rows:
        rec = _derive(row, prof, typ)
        if rec["name"] in out:
            raise AssertionError(f"duplicate weapon key {rec['name']!r}")
        out[rec["name"]] = rec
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


def test_02_exact_v2_key_set_and_names():
    """38 records; each has exactly the 11 v2 keys; name field == key."""
    v = values()
    assert len(v) == SRC_COUNT, f"expected {SRC_COUNT}, got {len(v)}"
    for name, rec in v.items():
        assert set(rec.keys()) == EXPECTED_KEYS, \
            f"{name} keys {sorted(rec.keys())}"
        assert rec["name"] == name, f"{name}: name field {rec['name']!r}"
        assert name == v2case(name), f"key not v2cased: {name!r}"


def test_03_all_fields_match_source_table():
    """THE core contract: for EVERY weapon, all 11 fields equal the 2024
    source table as re-parsed by this test's own oracle."""
    src = oracle()
    got = values()
    assert set(got) == set(src), \
        (f"built {sorted(got - set(src))} != source "
         f"{sorted(set(src) - got)}")
    fields = sorted(EXPECTED_KEYS - {"name"})
    problems = []
    for name, rec in got.items():
        s = src[name]
        for f in fields:
            a, b = rec[f], s[f]
            if isinstance(a, float) or isinstance(b, float):
                ok = abs(float(a) - float(b)) < 1e-9
            else:
                ok = a == b
            if not ok:
                problems.append(f"{name}.{f}: built {a!r} != source {b!r}")
    assert not problems, \
        f"{len(problems)} field(s) differ from 2024 source table:\n  " \
        + "\n  ".join(problems)


def test_04_property_derivation_rule():
    """The property string is the source tokens in 2024 order, joined
    "X" / "X and Y" / "X, Y and Z"; "Two-Handed" is NOT listed here; the
    em-dash maps to "". Spot-pins known shapes from the source."""
    src = oracle()
    v = values()
    # structural rule: "Two-Handed" never appears in property
    for name, rec in v.items():
        assert "Two-Handed" not in rec["property"], \
            f"{name}: 'Two-Handed' leaked into property {rec['property']!r}"
    # concrete shapes straight from the 2024 table
    pins = {
        "Greatclub": "",                # em dash -> no properties
        "Mace": "",
        "Flail": "",
        "Morningstar": "",
        "Club": "Light",
        "Dagger": "Finesse, Light and Thrown",
        "Battleaxe": "Versatile",
        "Scimitar": "Finesse and Light",             # 2024 order (Light 2nd)
        "Glaive": "Heavy and Reach",
        "Hand crossbow": "Ammunition, Light and Loading",
        "Heavy crossbow": "Ammunition, Heavy and Loading",
        "Light crossbow": "Ammunition and Loading",
        "Javelin": "Thrown",
        "Blowgun": "Ammunition and Loading",          # no spurious "Ranged"
    }
    for name, want in pins.items():
        assert src[name]["property"] == want, \
            f"oracle {name} property {src[name]['property']!r} != {want!r}"
        assert v[name]["property"] == want, \
            f"built {name} property {v[name]['property']!r} != {want!r}"


def test_05_handedness_derivation_and_enum():
    """handedness is in the v2 enum {One-Handed, Two-Handed, One or Two
    Handed}; Versatile (non-two-handed) weapons are 'One or Two Handed';
    it equals the oracle for every weapon."""
    src = oracle()
    v = values()
    enum = {"One-Handed", "Two-Handed", "One or Two Handed"}
    for name, rec in v.items():
        assert rec["handedness"] in enum, \
            f"{name}: handedness {rec['handedness']!r}"
        assert rec["handedness"] == src[name]["handedness"], \
            f"{name}: handedness {rec['handedness']!r}" \
            f" != source {src[name]['handedness']!r}"
    # a Versatile weapon that is not two-handed must be one-or-two
    for name in ("Battleaxe", "Longsword", "Warhammer", "Quarterstaff",
                 "Spear", "Trident"):
        assert v[name]["handedness"] == "One or Two Handed", \
            f"{name}: expected One or Two Handed, got {v[name]['handedness']!r}"


def test_06_roster_delta_vs_2010s_both_directions():
    """Pin the documented 2024 roster change vs the 2010s file in BOTH
    directions: the only 2010s keys absent are Net (dropped) + the three
    crossbow renames (present under new keys); the only 2024 keys absent
    from 2010s are Musket, Pistol + the three renamed crossbow keys."""
    with open(V1_FILE, encoding="utf-8") as f:
        ref = set(json.load(f)["values"].keys())
    got = set(values())

    # every 2010s weapon is present -- either verbatim, renamed (XALIAS), or
    # genuinely dropped (Net)
    unexplained_missing = (ref - got) - X_DROPPED - set(XALIAS)
    assert not unexplained_missing, \
        f"2010s weapons missing with no documented reason: " \
        f"{sorted(unexplained_missing)}"
    assert (ref - got) <= (X_DROPPED | set(XALIAS)), \
        f"unexpected 2010s-missing set: {sorted(ref - got)}"
    # the renamed crossbows all appear under their 2024 keys
    for old, new in XALIAS.items():
        assert new in got, f"renamed crossbow key missing: {new!r}"
        assert old not in got, f"old crossbow key still present: {old!r}"
    # dropped Net gone
    assert "Net" not in got, "Net should be dropped (2024 removed it)"
    # every 2024 key is either from 2010s, a rename, or a 2024 addition
    unexplained_added = (got - ref) - X_ADDED - set(XALIAS.values())
    assert not unexplained_added, \
        f"2024 weapons with no documented reason: {sorted(unexplained_added)}"
    assert X_ADDED <= got, f"expected 2024 additions missing: " \
                           f"{sorted(X_ADDED - got)}"
    assert len(got) == 38


def test_07_value_deltas_are_source_sourced():
    """The 2024 value changes vs 2010s (Trident, War pick, Lance,
    Warhammer weight, crossbow property order) must equal the SOURCE (not
    the old values) -- guards against accidentally back-filling legacy
    numbers into the 2024 build."""
    src = oracle()
    v = values()
    pins = [
        ("Trident", "damage", "1d8 or 1d10"),
        ("War pick", "damage", "1d8 or 1d10"),
        ("War pick", "property", "Versatile"),
        ("Lance", "damage", "1d10"),
        ("Lance", "handedness", "Two-Handed"),
    ]
    for name, f, want in pins:
        assert src[name][f] == want, \
            f"oracle {name}.{f} {src[name][f]!r} != {want!r}"
        assert v[name][f] == want, \
            f"built {name}.{f} {v[name][f]!r} != source {want!r}"
    # Warhammer weight: 2024 source says 5 lb (2010s said 2) -- use 5
    assert v["Warhammer"]["weight"] == src["Warhammer"]["weight"] == 5.0, \
        f"Warhammer weight {v['Warhammer']['weight']!r}"


def test_08_enum_invariants_currency_and_numbers():
    """type in {Melee,Ranged}; proficiency in {Simple,Martial}; damageType
    in {Bludgeoning,Piercing,Slashing}; currency in {GP,SP,CP}; price>0;
    weight>=0 numeric; range is '' or 'N/M'; damage is '' or dice."""
    v = values()
    for name, rec in v.items():
        assert rec["type"] in {"Melee", "Ranged"}, f"{name}: type {rec['type']!r}"
        assert rec["proficiency"] in {"Simple", "Martial"}, \
            f"{name}: proficiency {rec['proficiency']!r}"
        assert rec["damageType"] in {"Bludgeoning", "Piercing", "Slashing"}, \
            f"{name}: damageType {rec['damageType']!r}"
        assert rec["currencyDenomination"] in {"GP", "SP", "CP"}, \
            f"{name}: currency {rec['currencyDenomination']!r}"
        assert isinstance(rec["price"], float) and rec["price"] > 0, \
            f"{name}: price {rec['price']!r}"
        assert isinstance(rec["weight"], (int, float)) and rec["weight"] >= 0, \
            f"{name}: weight {rec['weight']!r}"
        assert rec["range"] == "" or re.fullmatch(r"\d+/\d+", rec["range"]), \
            f"{name}: range {rec['range']!r}"
        # dice form, optional "... or NdM" (Versatile); Blowgun is a bare
        # integer damage ("1") in BOTH the 2024 source and the 2010s file
        assert rec["damage"] == "" or re.fullmatch(
            r"(?:\d+d\d+|\d+)(?:\s*or\s*\d+d\d+)?", rec["damage"]), \
            f"{name}: damage {rec['damage']!r}"
    # ranged weapons have a range; melee (non-thrown) do not
    for name, rec in v.items():
        if rec["type"] == "Ranged":
            assert rec["range"], f"{name}: ranged but no range"
        if name in ("Javelin", "Dagger", "Handaxe", "Light hammer", "Spear",
                    "Trident"):
            assert rec["range"], f"{name}: thrown melee but no range"


def test_09_no_extraction_artifacts():
    """No running header, page numbers, em-dash residue, or literal escapes
    in any weapon string field."""
    v = values()
    problems = []
    for name, rec in v.items():
        # text fields only -- 'range' is "N/M" whose max distance is
        # legitimately 3 digits (80/320, 150/600, ...) and 'damage' is
        # dice/integer, both already shape-checked in test_08
        for f in ("damageType", "handedness", "name", "property", "type"):
            t = rec[f]
            if re.search(r"System Reference|\\[nrt]|—", t) \
                    or re.search(r"\d{3}$", t):
                problems.append(f"{name}.{f}: artifact in {t!r}")
    assert not problems, \
        f"{len(problems)} artifact(s):\n  " + "\n  ".join(problems)


def test_10_build_report_documents_dropped_mastery():
    """The build report must document that the 2024 'Mastery' column
    (no v2 field) is dropped, so a future reader knows it's by design."""
    report_path = HERE.parent / "data" / "weapons.build-report.json"
    with open(report_path, encoding="utf-8") as f:
        rep = json.load(f)
    joined = json.dumps(rep).lower()
    assert "mastery" in joined, \
        "build report does not document the dropped Mastery column"


# ---------------------------------------------------------------------------
# Plain-python runner (no pytest required).
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if not V2_FILE.exists():
        print(f"  (no {V2_FILE.name} yet -- build_weapons.py has not "
              f"produced output)")
        raise SystemExit(1)
    tests = [
        test_01_envelope_and_license,
        test_02_exact_v2_key_set_and_names,
        test_03_all_fields_match_source_table,
        test_04_property_derivation_rule,
        test_05_handedness_derivation_and_enum,
        test_06_roster_delta_vs_2010s_both_directions,
        test_07_value_deltas_are_source_sourced,
        test_08_enum_invariants_currency_and_numbers,
        test_09_no_extraction_artifacts,
        test_10_build_report_documents_dropped_mastery,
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
