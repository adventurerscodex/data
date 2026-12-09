"""
Build 2024/data/features.json (v2-format) from the flat 2024 SRD PDF text
(SRD_CC_v5.2.1.pdf.txt), the 12 class chapters.

Scope (USER DECISION 2026-12-09: "Faithful 2024 rows" + "Reconstruct
faithfully"): one record per 2024 "Level N: <Feature>" row (232), plus one
level-less record per example subclass (12, carrying tagline + intro prose
and the class's chooser row as parent), plus one level-less record per
Metamagic option (10) and per Eldritch Invocation (28) with the owning row
as parent. Total 282. The 2010s file's non-example subclass rows and
die-tiered rows are out of scope (dropped set).

v2 record (the only list-valued, only id-carrying category):
  {"characterClass", "choices", "description", "displayName", "id",
   "level", "name", "parents"}

Rules:
  id  : uuid5(url, "adventurers-codex/srd-2024/features/<Class>/<lvl|node>/<name>")
  parents: subclass rows -> [node]; node -> [chooser row]; options -> [owner]
  choices: 24 pinned non-zero rows (see the choices table in the report)
  description: prose wrap-fused (soft hyphen drop-and-join), leading-space
    lines = new sub-paragraph, "•" lines = "* " bullets, tables one row per
    source line verbatim, fused running headers / bare page digits dropped,
    the two small-caps heading boxes normalized, one word repair
    ("Meta  magic Options" -> "Metamagic Options"). No trailing newline.

Run:  python3 build_features.py     (from scripts/; NOT -I)
"""
from __future__ import annotations

import json
import re
import sys
import uuid
from pathlib import Path

from build_spells import LICENSE_PARAGRAPHS  # same SRD 5.2.1 CC-BY text

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PDF = ROOT / "SRD_CC_v5.2.1.pdf.txt"
LEGACY = ROOT.parent / "SRD" / "features.json"
OUT_JSON = ROOT / "data" / "features.json"
OUT_REPORT = ROOT / "data" / "features.build-report.json"

ID_NS = uuid.NAMESPACE_URL
ID_BASE = "adventurers-codex/srd-2024/features/"

CLASSES = ["Barbarian", "Bard", "Cleric", "Druid", "Fighter", "Monk",
           "Paladin", "Ranger", "Rogue", "Sorcerer", "Warlock", "Wizard"]
REGION_START = {c: s for c, s in zip(CLASSES,
                 [2787, 3059, 3472, 3890, 4426, 4626, 4928, 5311, 5637,
                  5896, 6430, 7021])}
REGION_END_EXCL = 7541   # L[7540] " 83 "; L[7541] "Character Origins"
ROW_RE = re.compile(r"^Level (\d+): (.+)$")

# 12 "<Class> Features" tables: (header, last row line). The line after
# `last` is a bare page number (skipped); `last` itself carries the fused
# running header (stripped).
FEATURE_TABLES = {
    "Barbarian": (2831, 2858), "Bard": (3103, 3135), "Cleric": (3518, 3546),
    "Druid": (3930, 3962), "Fighter": (4471, 4498), "Monk": (4713, 4744),
    "Paladin": (4969, 4999), "Ranger": (5401, 5431), "Rogue": (5730, 5753),
    "Sorcerer": (5983, 6025), "Warlock": (6532, 6563), "Wizard": (7064, 7092),
}
# in-body tables: (header, last row line)
INLINE_TABLES = [
    (4064, 4075),   # Beast Shapes (in Wild Shape; page digit 4076)
    (4350, 4373),   # Arid/Polar/Temperate/Tropical (in Circle of the Land Spells)
    (4407, 4413),   # Nature's Ward (duplicated header line 4411 kept verbatim)
    (3858, 3866),   # Life Domain Spells
    (6059, 6070),   # Creating Spell Slots (in Font of Magic)
    (6396, 6403),   # Draconic Spells
    (5259, 5267),   # Oath of Devotion Spells
    (6983, 6989),   # Fiend Spells
]
ALL_TABLE_SPANS = list(FEATURE_TABLES.values()) + INLINE_TABLES
TSET: dict = {}
for _lo, _hi in ALL_TABLE_SPANS:
    for _i in range(_lo, _hi + 1):
        TSET[_i] = (_lo, _hi)

# 8 "<Class> Spell List" (start, end) — table-only; excluded from prose.
SPELL_LISTS = [(3269, 3428), (3694, 3832), (4182, 4334), (5180, 5236),
               (5521, 5586), (6203, 6370), (6860, 6961), (7238, 7487)]
SL_SET: set = set()
for _lo, _hi in SPELL_LISTS:
    SL_SET.update(range(_lo, _hi + 1))

# 12 subclass blocks: (class, header_line, name, tagline, body_first)
SUBCLASS_BLOCKS = [
    ("Barbarian", 3017, "Path of the Berserker", 3019, 3020),
    ("Bard", 3429, "College of Lore", 3431, 3432),
    ("Cleric", 3833, "Life Domain", 3834, 3835),
    ("Druid", 4335, "Circle of the Land", 4337, 4338),
    ("Fighter", 4586, "Champion", 4587, 4588),
    ("Monk", 4878, "Warrior of the Open Hand", 4880, 4881),
    ("Paladin", 5237, "Oath of Devotion", 5238, 5239),
    ("Ranger", 5587, "Hunter", 5588, 5589),
    ("Rogue", 5845, "Thief", 5846, 5847),
    ("Sorcerer", 6371, "Draconic Sorcery", 6373, 6374),
    ("Warlock", 6962, "Fiend Patron", 6963, 6964),
    ("Wizard", 7488, "Evoker", 7489, 7490),
]
SUBHDR: dict = {c: h for c, h, *_ in SUBCLASS_BLOCKS}
# option sections: (header_line, first_option_name_line, last_option_line,
#   following_bound_line)
METAMAGIC_NAMES = [(6124, "Careful Spell"), (6136, "Distant Spell"),
                   (6143, "Empowered Spell"), (6152, "Extended Spell"),
                   (6160, "Heightened Spell"), (6166, "Quickened Spell"),
                   (6175, "Seeking Spell"), (6183, "Subtle Spell"),
                   (6190, "Transmuted Spell"), (6197, "Twinned Spell")]
INVOCS = [(6631, "Agonizing Blast"), (6640, "Armor of Shadows"),
          (6643, "Ascendant Step"), (6647, "Devil’s Sight"),
          (6652, "Devouring Blade"), (6657, "Eldritch Mind"),
          (6660, "Eldritch Smite"), (6670, "Eldritch Spear"),
          (6680, "Fiendish Vigor"), (6687, "Gaze of Two Minds"),
          (6702, "Gift of the Depths"), (6709, "Gift of the Protectors"),
          (6724, "Investment of the Chain Master"),
          (6743, "Lessons of the First Ones"), (6751, "Lifedrinker"),
          (6761, "Mask of Many Faces"), (6765, "Master of Myriad Forms"),
          (6770, "Misty Visions"), (6774, "One with Shadows"),
          (6779, "Otherworldly Leap"), (6783, "Pact of the Blade"),
          (6803, "Pact of the Chain"), (6815, "Pact of the Tome"),
          (6832, "Repelling Blast"), (6842, "Thirsting Blade"),
          (6849, "Visions of Distant Realms"), (6853, "Whispers of the Grave"),
          (6857, "Witch Sight")]
OPTION_SECTIONS = [(6120, 6121, 6203, METAMAGIC_NAMES, "Sorcerer",
                    "Metamagic Options"),
                   (6628, 6629, 6860, INVOCS, "Warlock",
                    "Eldritch Invocation Options")]
OPTION_HDR_SET: set = {6120, 6121, 6122, 6123, 6628, 6629, 6630}
OPTION_NAME_LINES: dict = {nm: ln for ln, nm in METAMAGIC_NAMES}
OPTION_NAME_LINES.update({nm: ln for ln, nm in INVOCS})

# The two small-caps heading boxes fused into feature bodies by the flat
# extraction (the mixed case is a small-caps artifact).
HEADINGS = {5001: "Breaking Your Oath",
            7094: "Expanding and Replacing a Spellbook"}

# One verified word-level repair (documented in the report).
PROSE_REPAIR = {
    "“Meta magic Options”":
        "“Metamagic Options”",
}

# (choices are set on the records in build(); the 24 non-zero pins live in
# the report's decisions.choices and in the test's CHOICES dict)


def _scan_rows(L: list) -> dict:
    """All 232 "Level N: Name" rows per class: [(line, level, name)]."""
    rows: dict = {}
    for k, cls in enumerate(CLASSES):
        start = REGION_START[cls]
        end = (REGION_START[CLASSES[k + 1]] if k + 1 < len(CLASSES)
               else REGION_END_EXCL)
        rows[cls] = [(i, int(m.group(1)), m.group(2).strip())
                     for i in range(start, end) if (m := ROW_RE.match(L[i]))]
    return rows


def _region_end(cls: str, rows: dict) -> int:
    k = CLASSES.index(cls)
    return (REGION_START[CLASSES[k + 1]] if k + 1 < len(CLASSES)
            else REGION_END_EXCL)


def _bounds(cls: str) -> list:
    """All content-boundary lines for a class region."""
    out = [SUBHDR[cls]]
    for hdr, _i0, stop, _n, _c, _t in OPTION_SECTIONS:
        if REGION_START[cls] <= hdr < _region_end(cls, {}):
            out.append(hdr)
    for lo, hi in SPELL_LISTS:
        if REGION_START[cls] <= lo < _region_end(cls, {}):
            out.append(lo)
    return out


def _row_span(cls: str, rows: dict, line: int) -> tuple:
    after = [b for b in _bounds(cls) if b > line]
    after += [r[0] for r in rows[cls] if r[0] > line]
    stop = min(after) if after else _region_end(cls, rows)
    return line + 1, stop


def _node_span(cls: str, rows: dict) -> tuple:
    _c, _h, _n, tag, _b0 = next(b for b in SUBCLASS_BLOCKS if b[0] == cls)
    stop = min(r[0] for r in rows[cls] if r[0] > _h)
    return tag, stop


def _clean(s: str):
    s = re.sub(r"\s*System Reference Document 5\.2\.1\s*$", "", s).rstrip()
    if not s.strip() or re.fullmatch(r"\d{1,3}", s.strip()):
        return None
    return s


def _fuse(raw: list) -> str:
    out: list = []
    for ln in (x.strip() for x in raw):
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


def _assemble(L: list, a: int, b: int) -> str:
    units: list = []   # {"kind", "lines", "text"}
    i = a
    while i < b:
        raw = L[i]
        cs = _clean(raw)
        if cs is None:
            i += 1
            continue
        if i in TSET:
            lo, hi = TSET[i]
            rows: list = []
            j = i
            while j <= hi and j < b:
                c = _clean(L[j])
                if c is not None:
                    c = re.sub(r"\s+", " ", c.strip())
                    if rows and rows[-1].endswith("-"):
                        rows[-1] = rows[-1][:-1].rstrip() + c
                    else:
                        rows.append(c)
                j += 1
            units.append({"kind": "table", "lines": [],
                          "text": "\n".join(rows)})
            i = hi + 1
            continue
        if i in HEADINGS:
            units.append({"kind": "heading", "lines": [],
                          "text": HEADINGS[i]})
            i += 1
            continue
        st = cs.strip()   # cleaned (fused running header already stripped)
        last = units[-1] if units else None
        new_unit = True
        if not st.startswith("•") and not raw.startswith(" "):
            if last is not None:
                if last["kind"] in ("table", "heading"):
                    new_unit = True
                elif last["kind"] == "bullet":
                    new_unit = st[:1].isupper()
                elif last["kind"] == "cost":
                    new_unit = True
                elif last["kind"] == "pre":
                    new_unit = not last["lines"][-1].endswith("Cantrip")
                else:
                    new_unit = False
        if st.startswith("Cost: "):
            kind, new_unit = "cost", True
        elif st.startswith("Prerequisite: "):
            kind, new_unit = "pre", True
        elif st.startswith("•"):
            kind = "bullet"
        else:
            kind = "prose"
        if new_unit:
            units.append({"kind": kind, "lines": [st], "text": None})
        else:
            last["lines"].append(st)
        i += 1
    rendered = []
    for u in units:
        if u["text"] is not None:
            rendered.append(u["text"])
        elif u["kind"] == "bullet":
            first = u["lines"][0].lstrip("• ").strip()
            rendered.append("* " + _fuse([first] + u["lines"][1:]))
        else:
            rendered.append(_fuse(u["lines"]))
    return "\n\n".join(t for t in rendered if t)


def _display(cls: str, name: str, level) -> str:
    if level is None:
        return f"{name} ({cls})"
    return f"{name} ({cls}, Lvl. {level})"


def _fid(cls: str, name: str, level) -> str:
    lvl = str(level) if level is not None else "node"
    return str(uuid.uuid5(ID_NS, f"{ID_BASE}{cls}/{lvl}/{name}"))


def build() -> dict:
    L = PDF.read_text(encoding="utf-8").split("\n")
    rows = _scan_rows(L)
    log: list = []

    # --- verify the structural pins against the scanned rows --------------
    # per-region totals (core rows + the class's example-subclass rows)
    expect_rows = {
        "Barbarian": 24, "Bard": 16, "Cleric": 16, "Druid": 18,
        "Fighter": 21, "Monk": 26, "Paladin": 22, "Ranger": 22,
        "Rogue": 23, "Sorcerer": 15, "Warlock": 14, "Wizard": 15,
    }
    for cls in CLASSES:
        assert len(rows[cls]) == expect_rows[cls], \
            f"{cls}: {len(rows[cls])} rows != {expect_rows[cls]}"
    assert sum(expect_rows.values()) == 232

    recs: list = []
    by_key: dict = {}

    def add(cls: str, name: str, level, desc: str, choice=0,
            parents: list | None = None):
        r = {
            "characterClass": cls,
            "choices": choice,
            "description": desc,
            "displayName": _display(cls, name, level),
            "id": _fid(cls, name, level),
            "level": level if level is not None else "",
            "name": name,
            "parents": parents or [],
        }
        recs.append(r)
        by_key[(cls, None if level is None else level, name)] = r
        log.append(f"{cls} {name} (lvl {level if level is not None else 'node'}"
                   f"): {len(desc)} chars, ch {choice}, "
                   f"{len(r['parents'])} parent(s)")
        return r

    chooser_lvl = {}
    for cls in CLASSES:
        for line, lvl, name in rows[cls]:
            if name == cls + " Subclass":
                chooser_lvl[cls] = lvl

    # 1) the 232 rows
    for cls in CLASSES:
        for line, lvl, name in rows[cls]:
            a, b = _row_span(cls, rows, line)
            add(cls, name, lvl, _assemble(L, a, b))

    # 2) the 12 subclass nodes (tagline + intro prose)
    node_rec: dict = {}
    for cls, hdr, name, tag, _b0 in SUBCLASS_BLOCKS:
        a, b = _node_span(cls, rows)
        r = add(cls, name, None, _assemble(L, a, b),
                choice=1 if name == "Draconic Sorcery" else 0,
                parents=[by_key[(cls, chooser_lvl[cls], cls + " Subclass")]["id"]])
        node_rec[cls] = r["id"]
    # 3) subclass rows take the node as parent
    for cls, hdr, name, _t, _b in SUBCLASS_BLOCKS:
        for line, lvl, nm in rows[cls]:
            if line > hdr:
                by_key[(cls, lvl, nm)]["parents"] = [node_rec[cls]]
    # 4) Metamagic + invocation options, parented to their owning rows
    mm_id = by_key[("Sorcerer", 2, "Metamagic")]["id"]
    for i, (ln, nm) in enumerate(METAMAGIC_NAMES):
        stop = (METAMAGIC_NAMES[i + 1][0]
                if i + 1 < len(METAMAGIC_NAMES) else 6203)
        add("Sorcerer", nm, None, _assemble(L, ln + 1, stop), parents=[mm_id])
    ei_id = by_key[("Warlock", 1, "Eldritch Invocations")]["id"]
    for i, (ln, nm) in enumerate(INVOCS):
        stop = INVOCS[i + 1][0] if i + 1 < len(INVOCS) else 6860
        add("Warlock", nm, None, _assemble(L, ln + 1, stop), parents=[ei_id])

    # 5) choices (24 pinned non-zero; everything else remains 0)
    for cls in CLASSES:
        lv = chooser_lvl[cls]
        by_key[(cls, lv, cls + " Subclass")]["choices"] = 1
    for c in (("Fighter", 1, "Fighting Style"), ("Paladin", 2, "Fighting Style"),
              ("Ranger", 2, "Fighting Style"), ("Fighter", 7, "Additional Fighting Style"),
              ("Cleric", 7, "Blessed Strikes"), ("Druid", 7, "Elemental Fury"),
              ("Ranger", 3, "Hunter’s Prey"), ("Ranger", 7, "Defensive Tactics")):
        by_key[c]["choices"] = 1
    by_key[("Sorcerer", 2, "Metamagic")]["choices"] = 2
    by_key[("Warlock", 1, "Eldritch Invocations")]["choices"] = 1

    assert len(recs) == 282, len(recs)

    # deterministic output order: class, then source position (node sits at
    # its header line; options at their name lines)
    def _pos(r: dict) -> int:
        if r["level"] != "":
            for ln, lvl, nm in rows[r["characterClass"]]:
                if nm == r["name"] and lvl == r["level"]:
                    return ln
        else:
            hdr = SUBHDR[r["characterClass"]]
            nm = next(b[2] for b in SUBCLASS_BLOCKS
                      if b[0] == r["characterClass"])
            if r["name"] == nm:
                return hdr
            if r["name"] in OPTION_NAME_LINES:
                return OPTION_NAME_LINES[r["name"]]
        raise KeyError(r["name"])
    recs.sort(key=lambda r: (CLASSES.index(r["characterClass"]), _pos(r)))

    out = {"license": {"license": LICENSE_PARAGRAPHS}, "values": recs}
    OUT_JSON.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8")

    # roster delta vs 2010s (on class, folded name pairs)
    legacy = [(x["characterClass"], x["name"].replace("’", "'"))
              for x in json.loads(LEGACY.read_text(encoding="utf-8"))["values"]]
    lset = set(legacy)
    vset = {(r["characterClass"], r["name"].replace("’", "'")) for r in recs}
    shared, dropped, added = vset & lset, lset - vset, vset - lset
    report = {
        "category": "features",
        "record_count": 282,
        "record_breakdown": ("232 'Level N: <Feature>' rows + 12 example-subclass "
                             "nodes + 10 Metamagic options + 28 Eldritch Invocations"),
        "source": str(PDF.name),
        "field_mapping": "1:1 from the 2024 class chapters: level/name from the "
                         "row; characterClass from the owning chapter; "
                         "displayName = '<Name> (<Class>, Lvl. N)' / "
                         "'<Name> (<Class>)' (2010s convention); id = uuid5 "
                         "(new in the 2024 output -- no other category has ids); "
                         "parents reconstructed per the 2010s graph shape; "
                         "description = the row's full body (sub-class feature "
                         "bodies included for the 12 example subclasses)",
        "decisions": {
            "scope": "USER DECISION 'Faithful 2024 rows' + 'Reconstruct "
                     "faithfully': one record per 2024 row; level-less records "
                     "only for the 12 example subclasses (tagline+intro prose, "
                     "parent = the class's '<Class> Subclass' chooser row), the "
                     "10 Metamagic options (parent = Metamagic) and the 28 "
                     "Eldritch Invocations (parent = Eldritch Invocations). "
                     "The 2010s file listed only the example subclasses too "
                     "(e.g. Barbarian had only Path of the Berserker); the "
                     "roster delta is driven by 2024 renames/chooser-row "
                     "names (Primal Path -> Barbarian Subclass, Draconic "
                     "Bloodline -> Draconic Sorcery, Lay on Hands -> Lay On "
                     "Hands), die-tiered rows, and the per-patron invocation "
                     "sets",
            "id": "uuid5(NAMESPACE_URL, adventurers-codex/srd-2024/features/"
                  "<Class>/<level|node>/<name>); the 2010s file contains one "
                  "broken record (Warlock Eldritch Invocations Lvl. 15, id='') "
                  "-- no 2024 record replicates a defect",
            "choices": "0 except where 2024 prose directs choosing: 12 "
                       "'<Class> Subclass' rows (1), 3 Fighting Style rows (1) "
                       "+ Additional Fighting Style (1), Metamagic (2 options), "
                       "Eldritch Invocations (1), 'gain one of the following' "
                       "rows Blessed Strikes / Elemental Fury / Hunter's Prey / "
                       "Defensive Tactics (1 each), and the Draconic Sorcery "
                       "node (1, mirroring the 2010s Draconic Bloodline). "
                       "ASI and Epic Boon rows ('or another feat of your "
                       "choice') stay 0, matching the 2010s",
            "feature_tables": "the 12 '<Class> Features' tables sit mid-body in "
                              "the flat extraction and are kept verbatim (one "
                              "row per source line) inside the owning feature's "
                              "description (Rage, ...; the table spans are "
                              "pinned per class; the fused running header on the "
                              "final row is stripped, the page-digit line dropped)",
            "inline_tables": "8 in-body tables (Beast Shapes, the four "
                             "Circle-of-the-Land tables, Nature's Ward -- "
                             "including its duplicated 'Land Type Resistance' "
                             "header line, kept verbatim -- Life Domain Spells, "
                             "Creating Spell Slots, Draconic Spells, Oath of "
                             "Devotion Spells, Fiend Spells) kept verbatim the "
                             "same way",
            "spell_lists": "each of the 8 caster classes has a '<Class> Spell "
                           "List' table section inside its last core feature's "
                           "body span; those sections are EXCLUDED from "
                           "descriptions -- the listed spells already exist in "
                           "the spells migration, and class affiliation is not "
                           "a field there (the 2010s features carried the same "
                           "information redundantly)",
            "option_sections": "'Metamagic Options' and 'Eldritch Invocation "
                               "Options' section headings + intro lines are "
                               "meta-prose (not assigned to any record); the "
                               "38 entries become level-less records with Cost: "
                               "/Prerequisite: kept as labeled sub-paragraphs",
            "headings": "two small-caps heading boxes fused into bodies by the "
                        "flat extraction are normalized (L[5001] 'BrEakinG "
                        "your oatH' -> 'Breaking Your Oath' inside Lay On "
                        "Hands; L[7094] 'ExpandinG and rEplacinG a spEllBook' "
                        "-> 'Expanding and Replacing a Spellbook' inside "
                        "Wizard Spellcasting); their bodies are kept",
            "prose_repair": "'\\u201cMeta magic Options\\u201d' -> '\\u201cMetamagic "
                            "Options\\u201d' (the extraction dropped the 't' of "
                            "Metamagic at the line-6074 wrap; the section "
                            "heading proves intent); the only repair in the category",
            "description_format": "paragraphs joined by blank lines; sub-"
                                  "paragraphs (leading-space lines) become "
                                  "separate paragraphs; '\\u2022' lines become "
                                  "'* ' bullets (2010s style); no trailing "
                                  "newline; fused running headers, bare page "
                                  "numbers and soft-hyphen wraps stripped "
                                  "everywhere",
        },
        "roster_delta_vs_2010s": {
            "note": "compared on (characterClass, apostrophe-folded name) "
                    "pairs; the 2010s file has 345 records over 280 pairs "
                    "(one pair per die/level tier, e.g. Bardic Inspiration "
                    "d6/d8/d10, Brutal Critical 1-3 dice). The 2024 file has "
                    "282 records over 281 pairs (Improved Brutal Strike "
                    "appears at L13 and L17 under one name).",
            "pairs_2010s": 280,
            "pairs_2024": 281,
            "shared_pairs": len(shared),
            "dropped_pairs": len(dropped),
            "added_pairs": len(added),
            "dropped_sample": sorted(dropped)[:12],
            "added_sample": sorted(added)[:12],
        },
        "logs": log,
    }
    OUT_REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")
    print(f"Wrote {len(recs)} feature records to {OUT_JSON}")
    print(f"delta: {len(shared)} shared pairs, {len(dropped)} dropped, "
          f"{len(added)} added")


if __name__ == "__main__":
    build()
