"""
Completeness tests for the 2024 SRD -> v2-JSON migration of *armor*
(2024/data/armor.json).

The v2-format reference (data/v2/SRD/armor.json) is a
{"license","values"} envelope; values maps each armor name to
{"armorClass": int, "currencyDenomination": "GP", "description": str,
 "name": str, "price": float, "stealth": "Normal"|"Disadvantage",
 "strMin": ""|"Str 13"|"Str 15", "type": "Light"|"Medium"|"Heavy"|"Shield",
 "weight": float}.

The 2024 SRD has exactly the same 13 entries as the 2010s file (Padded,
Leather, Studded Leather, Hide, Chain Shirt, Scale Mail, Breastplate,
Half Plate, Ring Mail, Chain Mail, Splint, Plate, Shield). So this is the
first category where the 2010s *roster* is stable; but the *numbers*
still must come from the 2024 source (values in this project always do),
and the source shape is a flat table, not prose:

    Light Armor (1 Minute to Don or Doff)
    Padded Armor 11 + Dex modifier — Disadvantage 8 lb. 5 GP
    ...
    Heavy Armor (10 Minutes to Don and 5 Minutes to Doff)
    Ring Mail 14 — Disadvantage 40 lb. 30 GP
    ...
    Shield (Utilize Action to Don or Doff)
    Shield +2 — — 6 lb. 10 GP

KEY SOURCE-FACT DECISION (documented, do not "fix" by inventing text):
the 2010s armor records carry a flavor-prose description
("This armor consists of a fitted metal chest piece worn with supple
leather. ..."), but the 2024 SRD dropped that prose entirely -- the
2024 armor section is the table above and nothing else (verified: none
of the 2010s flavor sentences occur anywhere in SRD_CC_v5.2.1.pdf.txt).
Per the no-fabrication rule, the 2024 build's `description` holds
ONLY the AC line derivable from the 2024 table ("AC: 14 + Dex modifier
(max 2)." for light/medium, "AC: N." for heavy, "AC: +2." for the
Shield) and nothing more. The 2010s flavor is NOT copied over (it is
2014 wording the 2024 SRD removed). The build report logs this.

Conventions:
  * The 2024 table prints names like "Padded Armor", "Half Plate Armor";
    the v2 keys drop the " Armor" suffix and lower-case after the first
    word ("Padded", "Half plate") -- exactly matching the 2010s keys.
  * "—" (em dash) in the Strength / Stealth columns -> strMin ""/
    stealth "Normal" (the v2 convention for "no requirement/penalty").
  * The Shield's type column is its own group ("Shield (Utilize Action
    to Don or Doff)"), so Shield.type == "Shield" and armorClass == 2.

The source-oracle parser re-parses the 2024 table on every run (line
8398 "Armor" heading .. "Tools" heading), independent of scripts/.

Run with::

    python3 2024/tests/test_armor_migration.py
    pytest 2024/tests/test_armor_migration.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2_FILE = HERE.parent / "data" / "armor.json"
V1_FILE = HERE.parent.parent / "SRD" / "armor.json"        # v2-format ref
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"

SRC_START, SRC_END = 8398, 8418     # "Armor" heading .. "Tools" heading
SRC_COUNT = 13

# a data row: name + AC(+Dex mod) + STR + stealth + weight + cost
ROW_RE = re.compile(
    r"^(?P<name>.*? )(?P<ac>1[1-8]|\+2)(?P<acmod> \+ Dex modifier(?: \(max 2\))?)?"
    r" (?P<str>—|Str \d+) (?P<stealth>—|Disadvantage) "
    r"(?P<w>\d+(?:/\d+)?) lb\. (?P<cost>\d[\d,]*) GP$")
TYPE_RE = re.compile(r"^(Light|Medium|Heavy) Armor \(")

EXPECTED_TYPES = {"Light": 3, "Medium": 5, "Heavy": 4}   # + 1 Shield

EXPECTED_KEYS = {
    "armorClass", "currencyDenomination", "description", "name",
    "price", "stealth", "strMin", "type", "weight",   # 9 v2 keys
}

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


def v2name(raw: str) -> str:
    """'Padded Armor' -> 'Padded'; 'Half Plate Armor' -> 'Half plate'
    (v2 convention: drop ' Armor', first word cap, rest lower)."""
    base = re.sub(r"\s+Armor$", "", raw.strip())
    words = base.split(" ")
    return " ".join([words[0]] + [w.lower() for w in words[1:]])


# ---------------------------------------------------------------------------
# Independent source PDF oracle
# ---------------------------------------------------------------------------

def parse_source_oracle() -> dict:
    """Re-derive {v2name: {ac, acmod, strmin, stealth, weight, cost,
    type}} from the flat 2024 armor table."""
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    out: dict = {}
    cur_type = None
    for raw in lines[SRC_START:SRC_END]:
        line = re.sub(r"System Reference[\s\S]*$", "", raw).rstrip().strip()
        if not line:
            continue
        if re.fullmatch(r"\d{1,3}", line):
            continue
        tm = TYPE_RE.match(line)
        if tm:
            cur_type = tm.group(1)
            continue
        if line.startswith("Shield ("):
            cur_type = "Shield"
            continue
        m = ROW_RE.match(line)
        if m and cur_type:
            d = m.groupdict()
            out[v2name(d["name"])] = {
                "ac": 2 if d["ac"] == "+2" else int(d["ac"]),
                "acmod": (d["acmod"] or "").strip(),
                "strmin": "" if d["str"] == "—" else d["str"],
                "stealth": "Normal" if d["stealth"] == "—" else d["stealth"],
                "weight": float(d["w"]),
                "cost": float(d["cost"].replace(",", "")),
                "type": cur_type,
            }
    if len(out) != SRC_COUNT:
        raise AssertionError(
            f"source oracle found {len(out)} armor rows, expected "
            f"{SRC_COUNT} -- re-pin SRC_START/SRC_END: {sorted(out)}")
    from collections import Counter
    cnt = Counter(v["type"] for v in out.values())
    for t, n in EXPECTED_TYPES.items():
        if cnt.get(t, 0) != n:
            raise AssertionError(f"type {t}: {cnt.get(t)} != {n}: {dict(cnt)}")
    if cnt.get("Shield", 0) != 1:
        raise AssertionError(f"Shield count {cnt.get('Shield')}: {dict(cnt)}")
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
    """Every record has exactly the 9 v2 keys; name field == key; 13
    records; v2-name convention (no ' Armor' suffix, rest lower)."""
    v = values()
    assert len(v) == SRC_COUNT, f"expected {SRC_COUNT}, got {len(v)}"
    for name, rec in v.items():
        assert set(rec.keys()) == EXPECTED_KEYS, \
            f"{name} keys {sorted(rec.keys())}"
        assert rec["name"] == name, f"{name}: name field {rec['name']!r}"
        assert not name.endswith(" Armor"), f"key still has ' Armor': {name!r}"
        assert name == re.sub(r"\s+", " ", name).strip(), f"spacing: {name!r}"


def test_03_all_fields_match_source_table():
    """The concrete facts: for EVERY armor, armorClass, type, strMin,
    stealth, weight, and price equal the 2024 source table (parsed by
    this test's own oracle). This is the core contract."""
    src = oracle()
    problems = []
    for name, rec in values().items():
        s = src.get(name)
        if s is None:
            problems.append(f"{name}: not in 2024 source table")
            continue
        if rec["armorClass"] != s["ac"]:
            problems.append(f"{name}: AC {rec['armorClass']} != source {s['ac']}")
        if rec["type"] != s["type"]:
            problems.append(f"{name}: type {rec['type']!r} != source {s['type']!r}")
        if rec["strMin"] != s["strmin"]:
            problems.append(f"{name}: strMin {rec['strMin']!r} != source {s['strmin']!r}")
        if rec["stealth"] != s["stealth"]:
            problems.append(f"{name}: stealth {rec['stealth']!r} != source {s['stealth']!r}")
        if rec["weight"] != s["weight"]:
            problems.append(f"{name}: weight {rec['weight']} != source {s['weight']}")
        if abs(rec["price"] - s["cost"]) > 1e-9:
            problems.append(f"{name}: price {rec['price']} != source {s['cost']}")
    assert not problems, \
        f"{len(problems)} field(s) differ from 2024 source table:\n  " \
        + "\n  ".join(problems)


def test_04_description_is_source_supported_ac_line_only():
    """The documented 2024-description decision: each record's
    description is exactly the AC line derivable from the 2024 table
    ("AC: N + Dex modifier (max 2)." light/medium, "AC: N." heavy,
    "AC: +2." Shield) -- NOT the 2010s flavor prose (dropped by the
    2024 SRD, verified absent from the flat text), and nothing extra."""
    src = oracle()
    problems = []
    for name, rec in values().items():
        s = src[name]
        want = f"AC: {s['ac']}"
        if s["acmod"]:
            want += f" {s['acmod']}"
        want += "."
        if rec["description"] != want:
            problems.append(f"{name}: description {rec['description']!r} != {want!r}")
    assert not problems, \
        f"{len(problems)} description(s) wrong:\n  " + "\n  ".join(problems)


def test_05_roster_matches_2010s_roster():
    """The 2024 armor roster is stable vs the 2010s file (same 13 names;
    the 2010s names are the same names with ' Armor' suffixes removed).
    Both directions: nothing added, nothing dropped."""
    with open(V1_FILE, encoding="utf-8") as f:
        ref = set(json.load(f)["values"].keys())
    got = set(values())
    assert got == ref, \
        f"roster diverges: only-2024={sorted(got - ref)} only-2010s={sorted(ref - got)}"


def test_06_enum_invariants_and_currency():
    """type in {Light,Medium,Heavy,Shield}; stealth in {Normal,Disadvantage};
    strMin '' or 'Str NN'; currencyDenomination 'GP'; armorClass in 1..20;
    price/weight numeric and > 0."""
    for name, rec in values().items():
        assert rec["type"] in {"Light", "Medium", "Heavy", "Shield"}, \
            f"{name}: type {rec['type']!r}"
        assert rec["stealth"] in {"Normal", "Disadvantage"}, \
            f"{name}: stealth {rec['stealth']!r}"
        assert rec["strMin"] == "" or re.fullmatch(r"Str \d+", rec["strMin"]), \
            f"{name}: strMin {rec['strMin']!r}"
        assert rec["currencyDenomination"] == "GP", \
            f"{name}: currency {rec['currencyDenomination']!r}"
        assert isinstance(rec["armorClass"], int) and 1 <= rec["armorClass"] <= 20, \
            f"{name}: AC {rec['armorClass']!r}"
        assert isinstance(rec["price"], (int, float)) and rec["price"] > 0, \
            f"{name}: price {rec['price']!r}"
        assert isinstance(rec["weight"], (int, float)) and rec["weight"] > 0, \
            f"{name}: weight {rec['weight']!r}"


def test_07_no_extraction_artifacts():
    """No running header / page number / em-dash residue / literal
    escapes in any armor string field."""
    problems = []
    for name, rec in values().items():
        for f in ("description", "strMin", "stealth", "type", "name"):
            t = rec[f]
            if re.search(r"System Reference|\\[nrt]|—", t) or re.search(r"\d{3}$", t):
                problems.append(f"{name}.{f}: artifact in {t!r}")
    assert not problems, \
        f"{len(problems)} artifact(s):\n  " + "\n  ".join(problems)


def test_08_build_report_documents_missing_prose():
    """The build report must document the source gap (2024 dropped the
    per-armor prose) so a future reader knows the description is thin by
    design, not by oversight."""
    report_path = HERE.parent / "data" / "armor.build-report.json"
    with open(report_path, encoding="utf-8") as f:
        rep = json.load(f)
    joined = json.dumps(rep).lower()
    assert "description" in joined or "prose" in joined or \
        "flavor" in joined or "2010s" in joined, \
        "build report does not document the missing-description decision"


# ---------------------------------------------------------------------------
# Plain-python runner (no pytest required).
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if not V2_FILE.exists():
        print(f"  (no {V2_FILE.name} yet -- build_armor.py has not "
              f"produced output)")
        raise SystemExit(1)
    tests = [
        test_01_envelope_and_license,
        test_02_exact_v2_key_set_and_names,
        test_03_all_fields_match_source_table,
        test_04_description_is_source_supported_ac_line_only,
        test_05_roster_matches_2010s_roster,
        test_06_enum_invariants_and_currency,
        test_07_no_extraction_artifacts,
        test_08_build_report_documents_missing_prose,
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
