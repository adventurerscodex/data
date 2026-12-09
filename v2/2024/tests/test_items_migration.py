"""
Completeness tests for the 2024 SRD -> v2-JSON migration of *items*
(2024/data/items.json).

The v2-format reference (data/v2/SRD/items.json) is a
{"license","values"} envelope; values maps each item name to
    {cost, currencyDenomination, description, name, weight}
``cost`` is the NATIVE-denomination amount and ``currencyDenomination``
is the unit (Candle = cost 1.0 / "CP", Blanket = 5.0 / "SP") -- identical
convention to the 2010s file and the 2024 weapons build.

The 2024 SRD's "Adventuring Gear" section splits its data across FOUR
source structures, all re-parsed by this test's independent oracle:
  1. the weight/cost table (lines 8614..8696, "Acid" .. "Waterskin"):
     "Name  Wt  Cost" with NO description. 82 rows = 71 items + 7 travel
     Packs (their own category, tests/test_backpacks_migration.py) + 4
     "Varies" parent rows.
  2. the Ammunition table (8700..8704): "Name Amount Storage Wt Cost"
     -> "Arrows (20)" .. "Needles (50)" (5 items).
  3. three "Varies" sub-tables (Arcane Focuses 8716..8720, Druidic
     Focuses 8835..8837, Holy Symbols 8875..8877) -> 11 items in the
     2010s "Arcane Focus Crystal" key style (2024-cased).
  4. the prose glossary (8586..9132): one paragraph per item under a
     column-0 "Name (NN GP)" / "(Varies)" heading -- the SOURCE for
     every description. It has 80 paragraphs: 4 Varies-parent intros,
     7 pack paragraphs, and 69 gear paragraphs (the 2024-new Spell
     Scroll rows appear ONLY in the table, with no glossary text ->
     description "", a documented source gap).

ROSTER DELTA vs the 2010s file (141 -> 87), pinned both directions in
test_06 on normalized names (the partition balances EXACTLY):
    2010s 141 = 53 shared + 30 renamed + 35 moved-to-tools + 23 dropped
    2024   87 = 53 shared + 29 rename-targets + 5 added
2024 dropped unit parentheticals from most names ("Acid (vial)" ->
"Acid", "Flask or tankard" -> "Flask"); two 1010s names collapse into
the one 2024 "Rope" ("Rope hempen/silk (50 feet)"); the 2024 SRD
relocated 35 items (artisan kits, instruments, dice/cards) to the Tools
category (see data/tools.json).

Descriptions: the item's own glossary paragraph, verbatim after
wrap-fusion. Ammunition items share the "Ammunition" parent paragraph;
each focus / holy symbol shares its parent's paragraph.

Prose cleaning (anti-hallination): 38 of the 40 end-of-line hyphens in
the glossary are soft mid-word wraps (drop the hyphen, fuse: "Al -" +
"chemist's" -> "Alchemist's"); TWO are numeric compound modifiers where
the hyphen is REAL and must be kept ("10-foot-" + "square" ->
"10-foot-square" in Ball Bearings; "15-" + "foot" -> "15-foot radius"
in Lamp). Naive fusion yields "10-footsquare"/"15foot", repaired by the
verified PROSE_REPAIR table (exactly 2 hits in the whole range, scanned).
Fused "System Reference Document 5.2.1" headers and bare page-number
lines are dropped. test_08 pins independent verbatim source fragments so
a shared oracle/builder cleaning bug cannot silently pass.

Run with::

    python3 2024/tests/test_items_migration.py
    pytest 2024/tests/test_items_migration.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2_FILE = HERE.parent / "data" / "items.json"
V1_FILE = HERE.parent.parent / "SRD" / "items.json"          # v2-format ref
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"

# ---- source pins (0-based) --------------------------------------------
GEAR_A, GEAR_B = 8614, 8697        # gear table rows (Acid .. Waterskin)
AMMO_A, AMMO_B = 8700, 8705        # Ammunition table rows
SUBTABLES = [                      # (parent, a, b)
    ("Arcane Focus", 8716, 8721),
    ("Druidic Focus", 8835, 8838),
    ("Holy Symbol", 8875, 8878),
]
GLOSSARY_A, GLOSSARY_B = 8586, 9132

SRC_COUNT = 87
GEAR_COUNT = 71
AMMO_COUNT = 5
SUB_COUNT = 11
GLOSS_COUNT = 80                   # 4 parents + 7 packs + 69 gear

PKGS = {"Burglar’s Pack", "Diplomat’s Pack", "Dungeoneer’s Pack",
        "Entertainer’s Pack", "Explorer’s Pack", "Priest’s Pack",
        "Scholar’s Pack"}          # their own category (backpacks.json)
VARIES_PARENTS = {"Ammunition", "Arcane Focus", "Druidic Focus",
                  "Holy Symbol"}
EXPECTED_KEYS = {"cost", "currencyDenomination", "description", "name",
                 "weight"}

# Roster delta pinned vs the 2010s file (2010s key spelling -> 2024 key
# spelling). Two 2010s names map to ONE 2024 key ("Rope").
RENAMES = {
    "Acid (vial)": "Acid",
    "Alchemist's fire (flask)": "Alchemist’s fire",
    "Antitoxin (vial)": "Antitoxin",
    "Arcance Focus Wand": "Arcane focus wand",
    "Ball bearings (bag of 1000)": "Ball bearings",
    "Crossbow bolts (20)": "Bolts (20)",
    "Sling bullets (20)": "Bullets sling (20)",
    "Caltrops (bag of 20)": "Caltrops",
    "Chain (10 feet)": "Chain",
    "Clothes costume": "Costume",
    "Flask or tankard": "Flask",
    "Holy water (flask)": "Holy water",
    "Ink (1 ounce bottle)": "Ink",
    "Jug or pitcher": "Jug",
    "Ladder (10-foot)": "Ladder",
    "Mirror steel": "Mirror",
    "Blowgun needles (50)": "Needles (50)",
    "Oil (flask)": "Oil",
    "Paper (one sheet)": "Paper",
    "Parchment (one sheet)": "Parchment",
    "Perfume (vial)": "Perfume",
    "Poison basic (vial)": "Poison basic",
    "Pole (10-foot)": "Pole",
    "Rations (1 day)": "Rations",
    "Robes": "Robe",
    "Rope hempen (50 feet)": "Rope",
    "Rope silk (50 feet)": "Rope",
    "Spikes iron (10)": "Spikes iron",
    "String (10 feet)": "String",
    "Tent two-person": "Tent",
}
# 2010s items the 2024 SRD relocated to the TOOLS category (tools.json).
MOVED_TO_TOOLS = {
    "Alchemist's supplies", "Bagpipes", "Brewer's supplies",
    "Calligrapher's supplies", "Carpenter's tools", "Cartographer's tools",
    "Cobbler's tools", "Cook's utensils", "Dice set", "Disguise kit",
    "Drum", "Dulcimer", "Flute", "Forgery kit", "Glassblower's tools",
    "Herbalism kit", "Horn", "Jeweler's tools", "Leatherworker's tools",
    "Lute", "Lyre", "Mason's tools", "Navigator's tools", "Painter's supplies",
    "Pan flute", "Playing card set", "Poisoner's kit", "Potter's tools",
    "Shawm", "Smith's tools", "Thieves' tools", "Tinker's tools",
    "Viol", "Weaver's tools", "Woodcarver's tools",
}
# 2010s items the 2024 SRD genuinely dropped (not tools, no rename).
DROPPED = {
    "Abacus", "Alms box", "Bag of sand little", "Censer", "Chalk (1 piece)",
    "Clothes common", "Druidic focus Totem", "Fishing tackle", "Hammer",
    "Hammer sledge", "Hourglass", "Incense block", "Knife small",
    "Mess kit", "Pick miner's", "Piton", "Scale merchant's", "Sealing wax",
    "Signet ring", "Soap", "Spellbook", "Vestments", "Whetstone",
}
# 2024 items with no 2010s counterpart at all.
ADDED = {"Bullets firearm (10)", "Map", "Net", "Spell scroll (cantrip)",
         "Spell scroll (level 1)"}

# Verified real-hyphen compound repairs: the only 2 non-soft hyphen wraps
# in the glossary range (scanned); naive fuse makes "10-footsquare"/"15foot".
PROSE_REPAIR = {"10-footsquare": "10-foot-square",
                "15foot": "15-foot"}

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
    """'Lantern, Bullseye' -> 'Lantern bullseye'; 'Robe' -> 'Robe'
    (commas -> spaces, first word cap, rest lower)."""
    s = re.sub(r",", " ", s)
    s = re.sub(r"\s+", " ", s.strip())
    w = s.split(" ")
    return " ".join([w[0]] + [x.lower() for x in w[1:]])


# ---------------------------------------------------------------------------
# Independent source PDF oracle
# ---------------------------------------------------------------------------

def _wt(raw: str) -> float:
    """'1 lb.'->1.0, '1½ lb.'->1.5, '55½ lb.'->55.5, '1/2 lb.'->0.5,
    '—'->0.0, '5 lb. (full)'->5.0."""
    if raw == "—":
        return 0.0
    r = raw.replace("½", ".5").replace(" lb.", "").replace(" lb", "")
    r = re.sub(r"\(.*?\)", "", r).strip()
    if "/" in r:
        a, b = r.split("/")
        f = int(a) / int(b)
    else:
        f = float(r)
    return int(f) if f == int(f) else f


def _tail(row: str):
    """'Acid 1 lb. 25 GP' -> ('Acid 1 lb.', 25.0, 'GP'); None if not."""
    m = re.search(r"^(.*?) (?P<cost>\d[\d,]*) (?P<cur>GP|SP|CP)$", row)
    if not m:
        return None
    return m.group(1), float(m.group("cost").replace(",", "")), m.group("cur")


def _clean(s: str) -> str:
    return re.sub(r"System Reference[\s\S]*$", "", s).rstrip().strip()


WTRE = r"(?:^|\s)(?P<w>—|\d+[½]?(?:/\d+)?(?: lb\.)?(?: \(full\))?)$"


def _parse_gear(lines: list) -> dict:
    out = {}
    for i in range(GEAR_A, GEAR_B):
        s = _clean(lines[i])
        if not s or re.fullmatch(r"\d{1,3}", s) or s == "Item Weight Cost":
            continue
        if s.endswith(" Varies Varies"):        # the 4 Varies parent rows
            continue
        t = _tail(s)
        if t is None:
            raise AssertionError(f"gear row no cost, line {i}: {s!r}")
        prefix, cost, cur = t
        wm = re.search(WTRE, prefix)
        if wm is None:
            raise AssertionError(f"gear row no weight, line {i}: {s!r}")
        name = prefix[: wm.start() + 1].strip()
        if name in PKGS or name in VARIES_PARENTS:
            continue
        if name in out:
            raise AssertionError(f"duplicate gear item {name!r}")
        out[name] = {"weight": _wt(wm.group("w")), "cost": cost, "cur": cur}
    if len(out) != GEAR_COUNT:
        raise AssertionError(
            f"gear table yielded {len(out)} items, expected {GEAR_COUNT}: "
            f"{sorted(out)}")
    return out


def _parse_ammo(lines: list) -> dict:
    out = {}
    for i in range(AMMO_A, AMMO_B):
        s = _clean(lines[i])
        t = _tail(s)
        if t is None:
            raise AssertionError(f"ammo row no cost, line {i}: {s!r}")
        prefix, cost, cur = t
        m = re.match(r"^(?P<name>.+?) (?P<amt>\d+) (?:Quiver|Case|Pouch)"
                     r"(?:^|\s)(?P<w>—|\d+[½]?(?:/\d+)? lb\.)$", prefix)
        if m is None:
            raise AssertionError(f"ammo row no-parse, line {i}: {s!r}")
        key = v2case(f"{m.group('name')} ({m.group('amt')})")
        out[key] = {"weight": _wt(m.group("w")), "cost": cost, "cur": cur}
    if len(out) != AMMO_COUNT:
        raise AssertionError(
            f"ammo table yielded {len(out)} items, expected {AMMO_COUNT}: "
            f"{sorted(out)}")
    return out


def _parse_subtables(lines: list) -> dict:
    out = {}
    for parent, a, b in SUBTABLES:
        for i in range(a, b):
            s = _clean(lines[i])
            t = _tail(s)
            if t is None:
                raise AssertionError(
                    f"sub row no cost {parent}, line {i}: {s!r}")
            prefix, cost, cur = t
            m = re.match(r"^(?P<name>.+?)(?:\s*\([^)]*\))?"
                         r"(?:^|\s)(?P<w>—|\d+[½]?(?:/\d+)? lb\.)$", prefix)
            if m is None:
                raise AssertionError(
                    f"sub row no-parse {parent}, line {i}: {s!r}")
            key = v2case(f"{parent} {m.group('name')}")
            out[key] = {"weight": _wt(m.group("w")), "cost": cost,
                        "cur": cur, "parent": parent}
    if len(out) != SUB_COUNT:
        raise AssertionError(
            f"sub-tables yielded {len(out)} items, expected {SUB_COUNT}: "
            f"{sorted(out)}")
    return out


G_HEAD = re.compile(r"^([A-Za-z][A-Za-z’’, \-]*?)\s*\(([^)]*)\)\s*$")
# table DATA rows live inside the glossary span but are parsed elsewhere:
G_DATA_SKIP = (set(range(8612, 8705))        # "Adventuring Gear" hdr .. ammo
               | set(range(8716, 8721))      # Arcane Focuses data
               | set(range(8835, 8838))      # Druidic Focuses data
               | set(range(8875, 8878)))     # Holy Symbols data
G_STOP = {"Ammunition", "Arcane Focuses", "Druidic Focuses", "Holy Symbols",
          "Focus Weight Cost", "Symbol Weight Cost",
          "Type Amount Storage Weight Cost", "Mounts and Vehicles",
          "Item Weight Cost"}
# glossary heading: "Name (NN GP)" / "Name (Varies)" at line end
G_ISHEAD = re.compile(r"(\bGP|\bSP|\bCP|Varies)\)$")


def _fuse_para(lines: list) -> str:
    """Join wrapped lines; a trailing hyphen is a soft wrap (drop + fuse)
    except the two verified real-hyphen compounds (PROSE_REPAIR)."""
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
    t = re.sub(r"\s+", " ", " ".join(out)).strip()
    for bad, good in PROSE_REPAIR.items():
        t = t.replace(bad, good)
    return t


def _parse_glossary(lines: list) -> dict:
    """{source name: fused paragraph} -- 80 entries (4 parent intros +
    7 packs + 69 gear; the 2 new Spell Scrolls have no paragraph)."""
    out = {}
    cur = None
    buf: list = []

    def emit():
        nonlocal cur, buf
        if cur is not None:
            if cur in out:
                raise AssertionError(f"duplicate glossary entry {cur!r}")
            out[cur] = _fuse_para(buf)
            cur, buf = None, []

    for i in range(GLOSSARY_A, GLOSSARY_B):
        if i in G_DATA_SKIP:
            continue
        s = _clean(lines[i])
        if not s or re.fullmatch(r"\d{1,3}", s):
            continue
        if s in G_STOP:
            emit()
            continue
        m = G_HEAD.match(s)
        if m and G_ISHEAD.search(s):
            emit()
            cur = m.group(1).strip()
            continue
        if cur is not None:
            buf.append(s)
    emit()
    if len(out) != GLOSS_COUNT:
        raise AssertionError(
            f"glossary yielded {len(out)} entries, expected {GLOSS_COUNT}: "
            f"{sorted(out)}")
    for name, p in out.items():
        if not p.endswith("."):
            raise AssertionError(
                f"glossary {name!r} does not end with '.': {p[-40:]!r}")
    return out


def parse_source_oracle() -> dict:
    """Re-derive {v2name: {cost, cur, weight, description}} for all 87
    items from the flat 2024 source."""
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    gear = _parse_gear(lines)
    ammo = _parse_ammo(lines)
    subs = _parse_subtables(lines)
    gloss = _parse_glossary(lines)

    out: dict = {}
    no_gloss = []
    for name, g in gear.items():
        d = gloss.get(name)
        if d is None:
            no_gloss.append(name)
            d = ""
        out[v2case(name)] = {"cost": g["cost"],
                             "currencyDenomination": g["cur"],
                             "weight": g["weight"],
                             "description": d}
    # the only gear items with no glossary paragraph are the 2024-new
    # Spell Scrolls (documented source gap)
    if no_gloss != ["Spell Scroll (Cantrip)", "Spell Scroll (Level 1)"] \
            and sorted(no_gloss) != sorted(
                    ["Spell Scroll (Cantrip)", "Spell Scroll (Level 1)"]):
        raise AssertionError(f"unexpected items without glossary text: "
                             f"{no_gloss}")
    for key, a in ammo.items():
        out[key] = {"cost": a["cost"], "currencyDenomination": a["cur"],
                    "weight": a["weight"], "description": gloss["Ammunition"]}
    for key, a in subs.items():
        out[key] = {"cost": a["cost"], "currencyDenomination": a["cur"],
                    "weight": a["weight"],
                    "description": gloss[a["parent"]]}
    if len(out) != SRC_COUNT:
        raise AssertionError(f"oracle total {len(out)} != {SRC_COUNT}")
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
    """87 records; each has exactly the 5 v2 keys; name field == key."""
    v = values()
    assert len(v) == SRC_COUNT, f"expected {SRC_COUNT}, got {len(v)}"
    for name, rec in v.items():
        assert set(rec.keys()) == EXPECTED_KEYS, \
            f"{name} keys {sorted(rec.keys())}"
        assert rec["name"] == name, f"{name}: name field {rec['name']!r}"
        assert v2case(name) == name, f"key not v2cased: {name!r}"


def test_03_all_fields_match_source():
    """THE core contract: for EVERY item, cost, currency, and weight equal
    the 2024 oracle and description equals the oracle's fused glossary
    paragraph (only the two Spell Scrolls have "")."""
    src = oracle()
    got = values()
    assert set(got) == set(src), \
        f"built roster differs from oracle: {sorted(set(got) ^ set(src))[:8]}"
    problems = []
    for name, rec in got.items():
        s = src[name]
        if rec["cost"] != s["cost"]:
            problems.append(f"{name}: cost {rec['cost']} != source {s['cost']}")
        if rec["currencyDenomination"] != s["currencyDenomination"]:
            problems.append(f"{name}: currency {rec['currencyDenomination']!r}"
                            f" != source {s['currencyDenomination']!r}")
        if rec["weight"] != s["weight"]:
            problems.append(
                f"{name}: weight {rec['weight']} != source {s['weight']}")
        if rec["description"] != s["description"]:
            problems.append(f"{name}: description differs "
                            f"({rec['description'][:40]!r} vs "
                            f"{s['description'][:40]!r})")
    assert not problems, \
        f"{len(problems)} field(s) differ from 2024 source:\n  " \
        + "\n  ".join(problems[:15])


def test_04_varies_expansions_and_shared_parent_text():
    """The 4 'Varies' parents expand into 5 ammo + 5 arcane + 3 druidic +
    3 holy-symbol items; each expansion carries its PARENT's glossary
    paragraph verbatim; no parent itself is an output key."""
    v = values()
    ammo = {"Arrows (20)", "Bolts (20)", "Bullets firearm (10)",
            "Bullets sling (20)", "Needles (50)"}
    assert ammo <= set(v), f"ammo keys missing: {sorted(ammo - set(v))}"
    base = v["Arrows (20)"]["description"]
    for k in ammo:
        assert v[k]["description"] == base, \
            f"{k}: description is not the shared Ammunition paragraph"
    assert base.startswith("Ammunition is required"), "bad Ammunition text"
    for pref, n in (("Arcane focus", 5), ("Druidic focus", 3),
                    ("Holy symbol", 3)):
        keys = [k for k in v if k.startswith(pref + " ")]
        assert len(keys) == n, f"{pref}: {len(keys)} != {n}: {sorted(keys)}"
        for k in keys:
            assert v[k]["description"], f"{k}: empty description"
    for parent in ("Ammunition", "Arcane focus", "Druidic focus",
                   "Holy symbol"):
        assert parent not in v, f"parent {parent!r} leaked as an output key"
    # concrete expansion facts straight from the source sub-tables
    assert v["Arcane focus staff"]["weight"] == 4.0
    assert v["Arcane focus staff"]["cost"] == 5.0
    assert v["Arcane focus orb"]["cost"] == 20.0
    assert v["Druidic focus sprig of mistletoe"]["weight"] == 0.0
    assert v["Holy symbol reliquary"]["weight"] == 2.0
    assert v["Bolts (20)"]["weight"] == 1.5
    assert v["Bullets sling (20)"]["currencyDenomination"] == "CP"
    assert v["Bullets firearm (10)"]["cost"] == 3.0


def test_05_weights_and_costs_concretely_pinned():
    """Concrete spot-facts from the 2024 table (weight + cost + currency),
    incl. the odd cells: '1/2 lb.', '—' (0.0), '5 lb. (full)', '1,000
    GP'. Every listed key must actually exist (no silent skips)."""
    v = values()
    pins = {
        "Mirror": (0.5, 5.0, "GP"),
        "Sack": (0.5, 1.0, "CP"),
        "Potion of healing": (0.5, 50.0, "GP"),
        "Candle": (0.0, 1.0, "CP"),
        "Ink": (0.0, 10.0, "GP"),
        "Magnifying glass": (0.0, 100.0, "GP"),
        "Bucket": (2.0, 5.0, "CP"),
        "Rope": (5.0, 1.0, "GP"),
        "Spyglass": (1.0, 1000.0, "GP"),
        "Holy water": (1.0, 25.0, "GP"),
        "Lantern bullseye": (2.0, 10.0, "GP"),
        "Barrel": (70.0, 2.0, "GP"),
        "Lamp": (1.0, 5.0, "SP"),
        "Waterskin": (5.0, 2.0, "SP"),
    }
    for name, (w, c, cur) in pins.items():
        assert name in v, f"built items missing expected key {name!r}"
        rec = v[name]
        assert rec["weight"] == w, f"{name}: weight {rec['weight']} != {w}"
        assert rec["cost"] == c, f"{name}: cost {rec['cost']} != {c}"
        assert rec["currencyDenomination"] == cur, \
            f"{name}: currency {rec['currencyDenomination']!r} != {cur!r}"


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def test_06_roster_delta_vs_2010s_balanced():
    """The 141 -> 87 delta pinned in BOTH directions on normalized names;
    partitions balance exactly: 141 = 53 shared + 88 gone (30 renamed +
    35 moved-to-tools + 23 dropped); 87 = 53 shared + 34 added (5 new +
    29 rename targets; Rope hempen and Rope silk both map to one 'Rope').
    The documented sets are checked EQUALITY (no undocumented key may be
    missing or extra in either direction)."""
    with open(V1_FILE, encoding="utf-8") as f:
        ref = set(json.load(f)["values"].keys())
    got = set(values())
    assert len(ref) == 141 and len(got) == SRC_COUNT

    # every rename pair is real (source in 2010s, target in the build)
    for old, new in RENAMES.items():
        assert old in ref, f"rename source not a 2010s key: {old!r}"
        assert new in got, f"rename target missing from build: {new!r}"

    doc_gone = {_norm(k) for k in RENAMES} | { _norm(k) for k in MOVED_TO_TOOLS
              } | {_norm(k) for k in DROPPED}
    doc_added = {_norm(k) for k in ADDED} | {_norm(k) for k in RENAMES.values()}

    # NORMALIZE FIRST, then diff (13 keys differ only in case/casing
    # between the files, e.g. 2010s "Arcane Focus Crystal" vs 2024
    # "Arcane focus crystal", "Climber's kit" straight vs curly quote --
    # those are shared, not gone/added)
    nref = {_norm(k) for k in ref}
    ngot = {_norm(k) for k in got}
    gone = nref - ngot
    added = ngot - nref
    shared = nref & ngot

    assert gone == doc_gone, (
        f"gone sets differ: undocumented {sorted(gone - doc_gone)} "
        f"undocumented-doc {sorted(doc_gone - gone)}")
    assert added == doc_added, (
        f"added sets differ: undocumented {sorted(added - doc_added)} "
        f"undoc {sorted(doc_added - added)}")
    assert len(doc_gone) == 88, f"documented gone {len(doc_gone)} != 88"
    assert len(doc_added) == 34, f"documented added {len(doc_added)} != 34"
    assert len(shared) == 53, f"shared {len(shared)} != 53"


def test_07_no_pack_items_spellscrews_only_empty_descs():
    """The 7 travel Packs are NOT in items.json (own category,
    backpacks.json); the ONLY empty descriptions are the two 2024-new
    Spell Scrolls (no glossary text exists for them -- documented gap,
    not fabrication)."""
    v = values()
    for stem in ("Burglar", "Diplomat", "Dungeoneer", "Entertainer",
                 "Explorer", "Priest", "Scholar"):
        assert f"{stem}’s pack" not in v and f"{stem}'s pack" not in v, \
            f"pack {stem!r} leaked into items"
    empty = {k for k, r in v.items() if not r["description"].strip()}
    assert empty == {"Spell scroll (cantrip)", "Spell scroll (level 1)"}, \
        f"empty-description items should be only the 2 Spell Scrolls: " \
        f"{sorted(empty)}"


def test_08_description_fragment_source_grounding():
    """Independent verbatim probes: exact source sentences (as read in the
    PDF) must appear in the built descriptions -- a shared cleaning bug
    in oracle+builder would not reproduce these literal fragments. Also:
    the two real-hyphen repairs landed and no un-fused wrap residue
    remains anywhere."""
    v = values()
    # the two real-hyphen compounds: hyphen KEPT, word fused
    assert "10-foot-square" in v["Ball bearings"]["description"], \
        f"Ball bearings repair failed: " \
        f"{v['Ball bearings']['description'][:120]!r}"
    assert "15-foot radius" in v["Lamp"]["description"], \
        f"Lamp repair failed: {v['Lamp']['description']!r}"
    # exact verbatim sentences straight from the 2024 source
    probes = [
        ("Vial", "A Vial holds up to 4 ounces."),
        ("Waterskin", "A Waterskin holds up to 4 pints."),
        ("Parchment",
         "One sheet of Parchment can hold about 250 handwritten words."),
        ("Torch", "On a hit, the target takes 1 Fire damage."),
        ("Map", "you gain a +5 bonus to Wisdom (Survival) checks"),
        ("Map", "the place represented on it."),
        ("Robe", "Some events and locations admit only people wearing a Robe"),
        ("Lock", "pick this Lock with a successful DC 15 Dexterity "
                 "(Sleight of Hand) check."),
        ("Lamp", "A Lamp burns Oil as fuel"),
        ("Backpack", "It can also serve as a saddlebag."),
        ("Arcane focus crystal",
         "A Sorcerer, Warlock, or Wizard can use such an item as a "
         "Spellcasting Focus."),
        ("Holy symbol amulet", "A Cleric or Paladin can use a Holy Symbol "
         "as a Spellcasting Focus."),
    ]
    for key, frag in probes:
        assert frag in v[key]["description"], \
            f"{key}: source fragment {frag!r} missing"
    # residue of naive mid-word fusion (these must NOT appear anywhere)
    residues = ("10-footsquare", "15foot", "Al chemist", "Wiz ard",
                "crea ture", "condi tion", "com ponents", "chan nel",
                "Dex terity", "hand written", "Uncon scious", "cos metics",
                "tab ard", "immo bile", "suc ceed", "spec ifies",
                "consecu tive", "ammu nition", "addi tional", "peop le",
                "re cover", "per son", "Dru idic", "Es caping", "Uti lize",
                "cre ator", "Rat ions")
    for k, r in v.items():
        d = r["description"]
        for residue in residues:
            if residue in d:
                raise AssertionError(f"{k}: un-fused wrap {residue!r} in "
                                     f"{d[:80]!r}")
    # the two new Spell Scrolls: empty description by documented gap
    assert v["Spell scroll (cantrip)"]["description"] == ""
    assert v["Spell scroll (level 1)"]["description"] == ""


def test_09_no_extraction_artifacts():
    """No running header, no em-dash residue, no double spaces, no
    literal escapes in any item description."""
    problems = []
    for name, rec in values().items():
        d = rec["description"]
        if "System Reference" in d:
            problems.append(f"{name}: running header")
        # legitimate text: Tinderbox's sentence uses a prose em dash
        # ("Lantern, or Torch—or anything else") from the 2024 source;
        # only flag em dashes in a table-cell position (isolated " — ")
        if re.search(r"\s—\s", d) or d.startswith("—") or d.endswith("—"):
            problems.append(f"{name}: stray table em dash in {d[:40]!r}")
        if "  " in d:
            problems.append(f"{name}: double space in {d[:40]!r}")
        if re.search(r"\\[nrt]", d):
            problems.append(f"{name}: literal escape")
    assert not problems, \
        f"{len(problems)} artifact(s):\n  " + "\n  ".join(problems[:10])


def test_10_build_report_documents_roster_and_gaps():
    """The build report documents the roster delta (moves/renames/drops)
    and the Spell-Scroll description gap, plus the Varies expansions."""
    report = HERE.parent / "data" / "items.build-report.json"
    with open(report, encoding="utf-8") as f:
        rep = json.load(f)
    joined = json.dumps(rep).lower()
    for token in ("tools", "renam", "spell scroll", "varies"):
        assert token in joined, \
            f"build report missing note about {token!r}"


# ---------------------------------------------------------------------------
# Plain-python runner (no pytest required).
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if not V2_FILE.exists():
        print(f"  (no {V2_FILE.name} yet -- build_items.py has not "
              f"produced output)")
        raise SystemExit(1)
    tests = [
        test_01_envelope_and_license,
        test_02_exact_v2_key_set_and_names,
        test_03_all_fields_match_source,
        test_04_varies_expansions_and_shared_parent_text,
        test_05_weights_and_costs_concretely_pinned,
        test_06_roster_delta_vs_2010s_balanced,
        test_07_no_pack_items_spellscrews_only_empty_descs,
        test_08_description_fragment_source_grounding,
        test_09_no_extraction_artifacts,
        test_10_build_report_documents_roster_and_gaps,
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
