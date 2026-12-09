"""
Build 2024/data/traits.json (v2-format) from the flat 2024 SRD PDF text
extraction (SRD_CC_v5.2.1.pdf.txt), the "Character Species" region
(lines 7650..7933, the 9 species blocks: Dragonborn, Dwarf, Elf, Gnome,
Goliath, Halfling, Human, Orc, Tiefling; the "Feats" chapter starts at
7934).

The 2024 SRD restructured the 2010s races: 13 separate races/subraces
(each carrying per-race Size/Speed/Age/Alignment/Ability Score Increase
records) became 9 "Character Species", each listing its special traits as
labeled sub-paragraphs ("  <Label>. <body>" -- the leading space is the
2024 marker that a line is a labeled trait, NOT a continuation).

v2 shape (per record):  key = "<Trait> (<Species>)"  ->
    {description, name, race}
with name = the 2024 trait label and race = the 2024 species (per user
decision 2026-12-08 "Fold options into the trait": one record per labeled
special trait; option tables are plain-text blocks in the description, and
the two prose-option systems -- Gnomish Lineage (Forest/Rock Gnome) and
Giant Ancestry (six Giant-ancestry boons) -- have their "Option." sub-
paragraphs kept as blank-line-separated blocks inside the owning trait).

DETECTION (oracle-verified every run by the test):
  * A trait label line = a leading-space line whose stripped text starts
    "Label." where Label is 1-3 Title-Case words (a leading-space line
    that fails this -- like a wrapped sentence continuation "You can use
    this trait a number of times..." -- is NOT a label).
  * Species = the latest species header line (col-0, exact name) at or
    before the trait line. This misattribution trap exists for exactly
    the misplaced-table lines, never for the trait lines themselves.

STRUCTURAL HAZARDS (pinned, 0-based line ranges in the flat text):
  1. Draconic Ancestors TABLE (7660..7666) sits IN-SPAN inside Dragonborn
     Draconic Ancestry (label at 7655; next trait Breath Weapon at 7667).
     Rendered in its physical position as a plain-text block.
  2. Elven Lineages TABLE (7821..7832) sits physically between Goliath's
     "Stone's Endurance (Stone Giant)." option (7817) and its "Storm's
     Thunder." option (7834): a two-column PDF extraction artifact.
     It belongs to Elf / Elven Lineage. The builder EXCLUDES
     lines 7821..7833 from the Giant Ancestry body range (7833 is the
     trailing page-number "86" line) and APPENDS the table to the
     Elven Lineage record.
  3. Fiendish Legacies TABLE (7922..7932) sits at the tail of the Tiefling
     region, AFTER the Otherworldly Presence text (7918..7921). It
     belongs to Fiendish Legacy. The builder EXCLUDES lines 7922..7933
     (7933 = "87" page number) from Otherworldly Presence and APPENDS
     the table to the Fiendish Legacy record.

The prose option-label lines (col-0, "Forest Gnome.", "Rock Gnome.",
"Cloud's Jaunt (Cloud Giant).", etc.) are detected as "OptionLabel." at
col-0 (1-3 words, optional parenthetical) and start a new blank-line-
separated block inside their owning trait rather than a new top-level
paragraph merge.

Prose cleaning (same conservative policy as the other 2024 builds):
  * trailing soft-hyphen drop-and-fuse ("sav -" + "ing" -> "saving")
  * fused "System Reference Document 5.2.1" header stripped
  * bare page-number lines dropped
  * no segmenter DP word-splitting (monster/lore-word safe policy)
  * no compound hyphen repairs -- the scanned species region contains no
    "N-foot-"-style numeric compound wrap (verified: 0 hits)

Emit data/traits.json + data/traits.build-report.json.
"""
from __future__ import annotations
import json
import re
from pathlib import Path

from build_spells import LICENSE_PARAGRAPHS  # same SRD 5.2.1 CC-BY text

HERE = Path(__file__).resolve().parent
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"
OUT_JSON = HERE.parent / "data" / "traits.json"
OUT_REPORT = HERE.parent / "data" / "traits.build-report.json"
LEGACY = HERE.parent.parent / "SRD" / "traits.json"  # data/v2/SRD

REGION_START, REGION_END = 7650, 7934  # Dragonborn .. 'Feats' (exclusive)
SPECIES_HDR = {"Dragonborn": 7650, "Dwarf": 7698, "Elf": 7720, "Gnome": 7751,
               "Goliath": 7791, "Halfling": 7850, "Human": 7866, "Orc": 7878,
               "Tiefling": 7896}

# Pinned option-table ranges (0-based, inclusive): caption..last row.
TABLES = {
    "Draconic Ancestry (Dragonborn)": (7660, 7666),
    "Elven Lineage (Elf)":            (7821, 7832),
    "Fiendish Legacy (Tiefling)":     (7922, 7932),
}
# Lines to EXCLUDE from the trait that physically contains them
# (the foreign table + its glued/following page-number line).
EXCLUDE = {
    "Giant Ancestry (Goliath)":       [(7821, 7833)],
    "Otherworldly Presence (Tiefling)": [(7922, 7933)],
}

# Pinned 33 (species, trait-name) expectations.
EXPECTED_TRAITS = [
    ("Dragonborn", "Draconic Ancestry"), ("Dragonborn", "Breath Weapon"),
    ("Dragonborn", "Damage Resistance"), ("Dragonborn", "Darkvision"),
    ("Dragonborn", "Draconic Flight"),
    ("Dwarf", "Darkvision"), ("Dwarf", "Dwarven Resilience"),
    ("Dwarf", "Dwarven Toughness"), ("Dwarf", "Stonecunning"),
    ("Elf", "Darkvision"), ("Elf", "Elven Lineage"), ("Elf", "Fey Ancestry"),
    ("Elf", "Keen Senses"), ("Elf", "Trance"),
    ("Gnome", "Darkvision"), ("Gnome", "Gnomish Cunning"),
    ("Gnome", "Gnomish Lineage"),
    ("Goliath", "Giant Ancestry"), ("Goliath", "Large Form"),
    ("Goliath", "Powerful Build"),
    ("Halfling", "Brave"), ("Halfling", "Halfling Nimbleness"),
    ("Halfling", "Luck"), ("Halfling", "Naturally Stealthy"),
    ("Human", "Resourceful"), ("Human", "Skillful"), ("Human", "Versatile"),
    ("Orc", "Adrenaline Rush"), ("Orc", "Darkvision"),
    ("Orc", "Relentless Endurance"),
    ("Tiefling", "Darkvision"), ("Tiefling", "Fiendish Legacy"),
    ("Tiefling", "Otherworldly Presence"),
]

_LABEL_RE = (r"[A-Z][A-Za-z’'-\-]*"
             r"(?: [A-Z][A-Za-z’'-\-]*){0,2}"
             r"(?:\s\([^)]*\))?")
TRAIT_LABEL = re.compile(r"^\s*(" + _LABEL_RE + r")\. ")
OPTION_LABEL = re.compile(r"^(" + _LABEL_RE + r")\. ")
PAGE_NO = re.compile(r"\d{1,3}")
HEADER_RE = re.compile(r"System Reference[\s\S]*$")


def _order():
    return sorted(SPECIES_HDR.items(), key=lambda kv: kv[1])


def _species_of(x: int) -> str:
    for sp, ln in reversed(_order()):
        if ln <= x:
            return sp
    return None


def _clean_line(s: str):
    """Strip a fused running header and trailing page-number glue; return
    stripped text, or None if the line is a bare page number."""
    s = HEADER_RE.sub("", s).strip()
    if not s or PAGE_NO.fullmatch(s):
        return None
    return s


def _fuse(words_lines: list) -> str:
    out: list = []
    for ln in words_lines:
        if not ln:
            continue
        if out and out[-1].endswith("-"):
            out[-1] = out[-1][:-1].rstrip() + ln
        elif out:
            out[-1] = out[-1] + " " + ln
        else:
            out.append(ln)
    return re.sub(r"\s+", " ", " ".join(out)).strip()


def _table_block(lines: list, lo: int, hi: int) -> str:
    rows = []
    for i in range(lo, hi + 1):
        c = _clean_line(lines[i])
        rows.append(re.sub(r"\s+", " ", c) if c else "")
    return "\n".join(rows)


def _detect_traits(lines: list) -> list:
    """Return [(species, trait_name, label_line)] for all 33 trait labels."""
    out = []
    for x in range(REGION_START, REGION_END):
        raw = lines[x]
        if not raw.startswith(" "):
            continue
        m = TRAIT_LABEL.match(raw)
        if m:
            out.append((_species_of(x), m.group(1), x))
    return out


def _build_description(lines: list, key: str, species: str,
                       label_line: int, trait_list: list) -> str:
    """Assemble the description for one trait: its own prose (fused), any
    embedded option-label sub-paragraphs as blocks, and its designated
    option table (in-span in-place or foreign appended at the end)."""
    nxt = [tl for (sp, _, tl) in trait_list if sp == species and tl > label_line]
    end = (min(nxt) - 1) if nxt else (REGION_END - 1)
    excl = set()
    for lo, hi in EXCLUDE.get(key, []):
        excl.update(range(lo, hi + 1))
    tbl = TABLES.get(key)
    tbl_lines = set(range(tbl[0], tbl[1] + 1)) if tbl else set()
    in_flow = bool(tbl) and tbl[0] >= label_line and tbl[1] <= end

    blocks: list = []            # strings, blank-line-joined
    para: list = []

    def flush_para():
        if para:
            blocks.append(_fuse(para))
            para.clear()

    for i in range(label_line, end + 1):
        if i in excl:
            continue
        c = _clean_line(lines[i])
        if c is None:
            continue
        if i in tbl_lines and i == tbl[0]:
            # in-flow table: render once
            if in_flow:
                flush_para()
                blocks.append(_table_block(lines, tbl[0], tbl[1]))
            first = False
            continue
        if i in tbl_lines:
            continue  # remaining table rows already folded above
        st = c
        if i == label_line:
            # keep everything after the "Name.  " label. m.end() is a
            # source offset measured on the RAW line (which has a leading
            # space), so we must NOT strip() before applying it -- stripping
            # would drop the first character of the body text.
            m = TRAIT_LABEL.match(lines[i])
            para = [lines[i][m.end():]]
            continue
        # col-0 "OptionLabel." sub-paragraph (Forest Gnome., Cloud's Jaunt...)
        if OPTION_LABEL.match(st) and not st.startswith("You ") :
            flush_para()
            para = [st]
            continue
        # leading-space continuation line: only happens when a line is a
        # wrap-continuation inside a table -- but in this region every
        # col-0 non-label line is either a continuation or an option label.
        para.append(st)
    flush_para()
    if tbl and not in_flow:
        blocks.append(_table_block(lines, tbl[0], tbl[1]))
    return "\n\n".join(b for b in blocks if b)


def build() -> dict:
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    traits = _detect_traits(lines)
    if len(traits) != len(EXPECTED_TRAITS):
        raise ValueError(f"expected {len(EXPECTED_TRAITS)} traits, "
                         f"found {len(traits)}: {[(s, n) for s, n, _ in traits]}")
    expected = set((s, n) for s, n in EXPECTED_TRAITS)
    got = set((s, n) for s, n, _ in traits)
    if expected != got:
        raise ValueError(f"trait roster mismatch: only-expected="
                         f"{expected - got} only-got={got - expected}")

    values: dict = {}
    log: list = []
    for sp, name, ll in traits:
        key = f"{name} ({sp})"
        desc = _build_description(lines, key, sp, ll, traits)
        values[key] = {"description": desc, "name": name, "race": sp}
        log.append(f"{key}: {len(desc)} chars, "
                   f"table={'yes' if key in TABLES else 'no'}")
    return values, log


def main() -> None:
    values, log = build()
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"license": {"license": LICENSE_PARAGRAPHS},
                   "values": dict(sorted(values.items()))},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")

    legacy = {k: None for k in json.loads(LEGACY.read_text(encoding="utf-8"))
              ["values"]}
    lset = set(legacy)
    bset = set(values)
    def fold(s):
        return s.replace("’", "'")
    lf, bf = {fold(k) for k in lset}, {fold(k) for k in bset}
    shared, dropped, added = lf & bf, sorted(lf - bf), sorted(bf - lf)

    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump({
            "record_count": len(values),
            "source":
                "2024 'Character Species' region, lines 7650..7933 "
                "(9 species: Dragonborn, Dwarf, Elf, Gnome, Goliath, "
                "Halfling, Human, Orc, Tiefling; 'Feats' chapter starts at "
                "7934). One record per leading-space labeled special "
                "trait; race = the 2024 species (the 2010s separate "
                "subrace records -- High Elf, Hill Dwarf, Rock Gnome, "
                "Lightfoot Halfling, Half-Elf, Half-Orc -- have no 2024 "
                "counterpart and are dropped).",
            "fold_options_decision":
                "USER DECISION 2026-12-08 (Recommended option): fold "
                "options into the trait. A 'choose a lineage/ancestry' "
                "system (Dragonborn Draconic Ancestors, Elf Elven "
                "Lineages, Tiefling Fiendish Legacies tables; Gnome "
                "Forest/Rock Gnome and Goliath six Giant-ancestry boon "
                "prose options) is part of its owning trait's "
                "description -- tables as plain-text blocks (same "
                "convention as magic_items' embedded tables), prose "
                "options as blank-line-separated blocks. No per-option "
                "records are synthesized.",
            "misplaced_tables":
                "Three option-table pin ranges in the flat text: "
                "Draconic Ancestors (7660..7666) sits IN-SPAN inside "
                "Dragonborn/Draconic Ancestry and renders in place. "
                "Elven Lineages (7821..7832) sits physically between "
                "Goliath's own Giant-ancestry option sub-paragraphs "
                "(a two-column PDF artifact); the builder EXCLUDES it "
                "from Goliath/Giant Ancestry's body (lines 7821..7833, "
                "7833 = the glued page number '86') and APPENDS it to "
                "Elf/Elven Lineage. Fiendish Legacies (7922..7932) sits "
                "at the tail of the Tiefling region after Otherworldly "
                "Presence; the builder EXCLUDES lines 7922..7933 from "
                "Tiefling/Otherworldly Presence and APPENDS the table "
                "to Tiefling/Fiendish Legacy.",
            "dropped_2010s_records":
                "The 2024 SRD dropped the 2010s per-race structural "
                "records: 13 species x {Ability Score Increase, Age, "
                "Alignment, Size, Speed} = 65, plus 26 subrace-specific "
                "trait records (High Elf, Hill Dwarf, Rock Gnome, "
                "Lightfoot Halfling, Half-Elf, Half-Orc; e.g. 'Cantrip "
                "(High Elf)', 'Tinker (Rock Gnome)', 'Lucky (Halfling)' "
                "is now 'Luck (Halfling)').",
            "roster_delta_vs_2010s":
                f"115 (2010s) -> 33 (2024), apostrophe-folded: "
                f"{len(shared)} shared + {len(dropped)} dropped = 115; "
                f"{len(shared)} shared + {len(added)} added = 33.",
            "dropped": dropped,
            "added": added,
            "log": log,
        }, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {len(values)} trait records to {OUT_JSON}")
    print(f"delta: {len(shared)} shared, {len(dropped)} dropped, "
          f"{len(added)} added")


if __name__ == "__main__":
    main()
