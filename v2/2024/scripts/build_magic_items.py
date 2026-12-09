"""
Build 2024/data/magic_items.json (v2-format) from the flat 2024 SRD PDF
text extraction (SRD_CC_v5.2.1.pdf.txt), the "Magic Items A–Z" section
(0-based lines 20324..24968, from "Adamantine Armor" to "Wings of Flying";
"Monsters" chapter starts at 24970).

The v2 reference (data/v2/SRD/magic_items.json) is a
{"license","values"} envelope mapping each item name to 8 fields:
{charges, description, maxCharges, name, rarity, requiresAttunement,
 type, weight}. In the 2010s file charges==maxCharges always and weight
is always 0 (no per-item weight in the source); both conventions carry
over.

ENTRY SHAPE in the 2024 source (one entry per item, alphabetical):

    <Name>                                  # column-0; may span 2 lines
                                            # if line 2 starts lowercase
                                            # ("Amulet of Proof against
                                            #  Detection" + "and Location")
    <Type>[ (<qualifier>)], <rarity...>     # META line: column-0, starts
                                            # with a TYPE word + top-level
                                            # comma. Rarity may wrap over
                                            # 0-2 continuation lines.
    <prose body; leading-space lines are
     labeled sub-paragraphs; the body may
     embed rules TABLES and, for two
     items, inline STAT BLOCKS>

DETECTION (meta-first):
  A candidate META line is a column-0 line in SRC_START..SRC_END that
  (1) is not in a pinned table range, (2) is not a bare 1-3 digit line,
  (3) matches META_RE = ^(Type)(?:\\s*\\([^)]*\\))?,
  with Type in TYPES. The NAME is L[meta-1] (merging L[meta-2] with it if
  L[meta-1] starts lowercase). Name is rejected if: empty, bare digits,
  lowercase-first, ends '.', or ends ','. This rejects the two phantoms:
    L[20446] "Armor, +1, +2, or +3"  (prev = "Levers table." -> '.')
    L[24911] "Weapon, +1, +2, or +3" (prev = "253"            -> digits)
  258 items result, re-verified every run by the test oracle. (The 258th set
  includes Dancing Sword, Frost Brand, Luck Blade, Sword of Life Stealing,
  and Sword of Wounding, whose meta first line is a WEAPON-qualifier list that
  wraps -- see the META_RE shape-(b) note above.)

META CONTINUATION:
  After the first meta line, consume L[m+1], L[m+2], ... while
  _meta_continues(acc, L[j+1]) is true:
    (a) acc has an unclosed '('  ->  "Attunement)" tails (e.g. Nine
        Lives Stealer: "Very Rare (Requires " / "Attunement)")
    (b) next line starts '(' and acc+next has "Requires Attunement"
        ->  parenthetical attunement clause on its own line
    (c) next line starts with "or "  ->  tiered-rarity "or Very Rare"
    (d) next line contains a RARITY word  ->  "Uncommon" / "Rare (+2)"
  45 of the 258 items wrap (1-3 continuation lines); the other 213 stop at
  0 continuations.

FIELD MAPPING (values are verbatim 2024 wording, never copied from the
2010s file):
  * type               <- meta text before the first top-level comma,
                          verbatim 2024 Title Case.
  * requiresAttunement <- True iff "Requires Attunement" appears in the
                          full meta text (140 of 258 items). The class
                          restriction ("by a Spellcaster" etc.) is NOT a
                          separate field.
  * rarity             <- meta text after the first top-level comma,
                          "(Requires Attunement ...)" parenthetical
                          removed, whitespace normalized. Multi-rarity
                          items keep full lists verbatim.
  * charges /
    maxCharges         <- first "\\b(?:has|starts with)\\s+(\\d+)\\s+
                          charges\\b" in NON-TABLE prose lines, else 0.
                          Die-based items (Lantern of Revealing 1d3,
                          Nine Lives Stealer 1d8+1) -> 0.
                          maxCharges mirrors charges.
  * weight             <- 0.
  * name               <- 2024 item name, Source Title Case, verbatim.
  * description        <- full 2024 body: prose (wrap-fused,
                          leading-space = new sub-paragraph) + every
                          embedded TABLE + two STAT BLOCKS (Giant Fly,
                          Avatar of Death) as plain text, blank-line
                          separated. Tables rows kept verbatim. Running
                          headers and page numbers stripped.

ROSTER DELTA vs 2010s file (236 -> 258): 228 shared + 30 added = 258;
236 = 228 shared + 8 dropped. The test pins this partition in both
directions. See data/magic_items.build-report.json for the full list.

Emit data/magic_items.json + data/magic_items.build-report.json.
"""
from __future__ import annotations
import json
import re
from pathlib import Path

from build_spells import LICENSE_PARAGRAPHS  # same SRD 5.2.1 CC-BY text

HERE = Path(__file__).resolve().parent
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"
OUT_JSON = HERE.parent / "data" / "magic_items.json"
OUT_REPORT = HERE.parent / "data" / "magic_items.build-report.json"

# "Magic Items A-Z" listing: from "Adamantine Armor" through
# "Wings of Flying", exclusive of "Monsters" chapter.
SRC_START, SRC_END = 20324, 24969
SRC_COUNT = 258

# Pinned in-section TABLE and STAT-BLOCK ranges (0-based lines, inclusive).
# Each range is a block of contiguous column-0 table/stat lines; they are
# NOT item names. Verified by hand-reading every range boundary.
TABLES = [
    (20355, 20362),   # Ammunition of Slaying - creature types
    (20384, 20401),   # Amulet of the Planes - destinations
    (20468, 20473),   # Armor of Resistance - damage types
    (20474, 20501),   # Apparatus of the Crab - levers
    (20544, 20601),   # Bag of Beans - 1d100 effects
    (20678, 20695),   # Bag of Tricks - 3 x 2-col 1d8
    (20753, 20760),   # Belt of Giant Strength - belt/Str/rarity
    (20908, 20916),   # Candle of Invocation - outer planes
    (20939, 20943),   # Carpet of Flying - size/capacity/speed
    (21074, 21081),   # Cube of Force - faces spell/charge
    (21184, 21221),   # Deck of Illusions - 1d100 effects
    (21293, 21301),   # Dragon Orb - spells/charges
    (21334, 21339),   # Dragon Scale Mail - dragon/resistance
    (21435, 21450),   # Efreeti Bottle - 1d10 effects
    (21465, 21469),   # Elemental Gem - gem/elemental
    (21622, 21629),   # Feather Token - token/rarity
    (21665, 21675),   # Figurine - Giant Fly stat block
    (21975, 22023),   # Hat of Many Spells - 1d100 effects
    (22139, 22146),   # Horn of Valhalla - horn type/spirits/req
    (22489, 22493),   # Manual of Golems - golem/time/cost
    (22627, 22665),   # Mysterious Deck - 1d100 cards
    (22783, 22807),   # Mysterious Deck - Avatar of Death stat block
    (22844, 22853),   # Necklace of Prayer Beads - bead/spell 1d20
    (23114, 23121),   # Potion of Giant Strength - Str/rarity
    (23139, 23149),   # Potions of Healing - HP/rarity
    (23203, 23208),   # Potion of Resistance - damage type
    (23340, 23351),   # Ring of Elemental Command - plane/spells
    (23454, 23463),   # Ring of Shooting Stars - spheres/damage
    (23634, 23658),   # Robe of Useful Items - 1d100 patches
    (24020, 24031),   # Spell Scroll - level/rarity/DC/bonus
    (24076, 24082),   # Sphere of Annihilation - 1d100 result
    (24115, 24124),   # Staff of Fire - spells/charges
    (24139, 24148),   # Staff of Frost - spells/charges
    (24161, 24166),   # Staff of Healing - spells/charges
    (24184, 24196),   # Staff of Power - spells/charges
    (24246, 24249),   # Staff of Swarming Insects - spells/charges
    (24275, 24302),   # Staff of the Magi - spells/charges
    (24353, 24362),   # Staff of the Woodlands - spells/charges
    (24668, 24671),   # Wand of Binding - spells/charges
    (24697, 24702),   # Wand of Fear - spells/charges
    (24812, 24910),   # Wand of Wonder - 1d100 effects
]
_TSET: set = set()
for _a, _b in TABLES:
    _TSET.update(range(_a, _b + 1))

TYPES = ("Wondrous Item", "Armor", "Weapon", "Potion", "Ring", "Rod",
         "Wand", "Staff", "Scroll", "Tool")
# Two anchor shapes for a META first line:
#   (a)  <Type>[ (<qualifier>)],   -- qualifier list closes on the line and a
#        top-level comma is present (the common case, e.g. "Weapon (Mace), Rare
#        (Requires Attunement)"); OR
#   (b)  <Type> ( ...              -- the qualifier list OPENS but does NOT
#        close on this line (no ')' yet). This happens for five weapon items
#        whose long weapon list wraps ("Weapon (Glaive, Greatsword, Longsword,
#        Rapier," / "Scimitar, or Shortsword), Rare (...)"). _meta_continues
#        rule (a) then consumes the tail. Shape (b) matches exactly these 5
#        lines in the section and nothing else (scanned).
META_RE = re.compile(
    r"^(?:" + "|".join(re.escape(t) for t in TYPES) +
    r")(?:\s*\([^)]*\))?,|^(?:" +
    "|".join(re.escape(t) for t in TYPES) + r")\s*\([^)]*$")
RARITY_RE = re.compile(
    r"\b(Common|Uncommon|Rare|Very\s+Rare|Legendary|Varies|Artifact)")
CHARGES_RE = re.compile(r"\b(?:has|starts with)\s+(\d+)\s+charges\b")

# One genuine compound-unit hyphen in the body range that naive
# drop-and-fuse breaks ("50-foot-" + "long" -> "50-footlong").
# Scanned: this is the only non-soft numeric-hyphen wrap in the section.
PROSE_REPAIR = {"50-footlong": "50-foot-long"}


def _in_table(i: int) -> bool:
    return i in _TSET


def _clean(s: str) -> str:
    """Strip a fused 'System Reference Document 5.2.1' running header."""
    return re.sub(r"System Reference[\s\S]*$", "", s).strip()


def _fuse(lines: list) -> str:
    """Join prose lines: soft-hyphen drop-and-fuse; else space-join.
    Apply PROSE_REPAIR for the one genuine compound-unit hyphen."""
    out: list = []
    for ln in lines:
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


def _meta_continues(acc: str, nxt: str) -> bool:
    """True if `nxt` (already stripped) continues the accumulated meta."""
    s = nxt.strip()
    if not s:
        return False
    if acc.count("(") > acc.count(")"):
        return True  # unclosed paren -- tail like "Attunement)"
    if s.startswith("(") and "Requires Attunement" in (acc + " " + s):
        return True  # parenthetical attunement on its own line
    if s.lower().startswith("or ") or s.lower() == "or":
        return True  # tiered-rarity "or Very Rare (+3)"
    if RARITY_RE.search(s):
        return True  # "Uncommon" / "Rare (+2)" / "Legendary (Iron)"
    return False


def detect(L: list) -> list:
    """Return [(name, meta_start, meta_end)] in source (alphabetical)
    order. meta_start is the first meta line; meta_end is the last
    continuation line (same as meta_start if no wrap)."""
    items = []
    for i in range(SRC_START, SRC_END):
        s = L[i].rstrip()
        # must be column-0 (no leading spaces)
        if not s or s != s.lstrip(" ") or _in_table(i):
            continue
        if re.fullmatch(r"\d{1,3}", s.strip()):
            continue
        if not META_RE.match(s.strip()):
            continue
        # reconstruct name from lines before i
        prev = L[i - 1].strip()
        if re.match(r"^[a-z]", prev):
            name = re.sub(
                r"\s+", " ",
                (L[i - 2].strip() if i - 2 >= SRC_START else "") +
                " " + prev)
        else:
            name = prev
        if (not name or re.fullmatch(r"\d{1,3}", name) or
                name[0].islower() or
                name.endswith(".") or name.endswith(",")):
            continue
        # consume meta continuation lines
        acc = L[i].strip()
        j = i
        while j + 1 < SRC_END and _meta_continues(acc, L[j + 1]):
            j += 1
            acc = acc + " " + L[j].strip()
        items.append((name, i, j))
    return items


def _parse_meta(meta: str) -> dict:
    """Split full meta text into {type, rarity, requiresAttunement}."""
    depth, idx = 0, -1
    for k, ch in enumerate(meta):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            idx = k
            break
    if idx < 0:
        raise ValueError(f"no top-level comma in meta: {meta!r}")
    typ = re.sub(r"\s+", " ", meta[:idx]).strip()
    rest = meta[idx + 1:].strip()
    requires = "Requires Attunement" in rest
    # remove "(Requires Attunement ...)" parenthetical(s)
    rar = re.sub(r"\(Requires\s+Attunement[^)]*\)", " ", rest)
    rar = re.sub(r"\s+", " ", rar).strip().rstrip(",")
    return {"type": typ, "rarity": rar, "requires": requires}


def _build_body(L: list, start: int, end: int) -> str:
    """Assemble description from L[start:end].
    Prose: wrap-fused; leading-space line = new sub-paragraph.
    Tables/stat-blocks: one row per source line, verbatim,
    blank-line separated from prose.
    """
    blocks: list = []
    prose: list = []
    table: list = []

    def flush_prose():
        if prose:
            blocks.append(_fuse(prose))
            prose.clear()

    def flush_table():
        if table:
            blocks.append("\n".join(table))
            table.clear()

    for x in range(start, end):
        raw = L[x]
        cs = _clean(raw)
        if not cs or re.fullmatch(r"\d{1,3}", cs):
            continue
        if _in_table(x):
            flush_prose()
            t = re.sub(r"\s+", " ", cs)
            if table and table[-1].endswith("-"):
                table[-1] = table[-1][:-1].rstrip() + t
            else:
                table.append(t)
            continue
        flush_table()
        if raw.startswith(" "):
            flush_prose()
            prose = [cs]
        elif prose:
            prose.append(cs)
        else:
            prose = [cs]
    flush_prose()
    flush_table()

    # strip fused trailing page-number digit from each block
    out = []
    for b in blocks:
        b = re.sub(r"\d{2,3}$", "", b)
        if b:
            out.append(b)
    return "\n\n".join(out)


def _find_charges(L: list, meta_end: int, end: int) -> int:
    """First fixed-integer charge count in non-table lines after meta_end.
    Die-based items (1d3, 1d8+1) yield 0 (documented, not fabricated)."""
    for x in range(meta_end + 1, end):
        if _in_table(x):
            continue
        t = re.sub(r"\s+", " ", _clean(L[x]))
        m = CHARGES_RE.search(t)
        if m:
            return int(m.group(1))
    return 0


def _name_line_start(meta_idx: int, L: list) -> int:
    """Index of the NAME line for an item whose META starts at meta_idx."""
    if re.match(r"^[a-z]", L[meta_idx - 1].strip()):
        return meta_idx - 2
    return meta_idx - 1


def build() -> tuple:
    L = PDF_TXT.read_text(encoding="utf-8").split("\n")
    items = detect(L)
    if len(items) != SRC_COUNT:
        raise ValueError(
            f"expected {SRC_COUNT} items, found {len(items)}: "
            f"{[n for n, _, _ in items]}")
    names = [n for n, _, _ in items]
    if len(set(names)) != len(names):
        dups = sorted({n for n in names if names.count(n) > 1})
        raise ValueError(f"duplicate item names: {dups}")

    values: dict = {}
    log: list = []
    for k, (name, mi, meta_end) in enumerate(items):
        # body ends just before next entry's NAME line (not its meta)
        if k + 1 < len(items):
            nmi = items[k + 1][1]
            end = _name_line_start(nmi, L)
        else:
            end = SRC_END
        meta = " ".join(L[x].strip() for x in range(mi, meta_end + 1))
        mf = _parse_meta(meta)
        body = _build_body(L, meta_end + 1, end)
        charges = _find_charges(L, meta_end, end)

        values[name] = {
            "charges": charges,
            "description": body,
            "maxCharges": charges,
            "name": name,
            "rarity": mf["rarity"],
            "requiresAttunement": mf["requires"],
            "type": mf["type"],
            "weight": 0,
        }
        log.append(
            f"{name}: type={mf['type']!r} rarity={mf['rarity']!r} "
            f"att={mf['requires']} ch={charges}")
    return values, log


def main() -> None:
    values, log = build()
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"license": {"license": LICENSE_PARAGRAPHS},
                   "values": dict(sorted(values.items()))},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump({
            "item_count": len(values),
            "field_mapping":
                "type / rarity / requiresAttunement from the 2024 meta "
                "line, verbatim 2024 Title Case. charges / maxCharges "
                "from first 'has N charges' / 'starts with N charges' "
                "in non-table prose (44 items); die-based charge items "
                "(Lantern of Revealing 1d3, Nine Lives Stealer 1d8+1) "
                "-> 0. weight = 0 (no per-item weight in the source).",
            "description_format":
                "Full 2024 body: prose paragraphs (wrap-fused) + every "
                "embedded rules TABLE + two inline STAT BLOCKS (Giant "
                "Fly, Avatar of Death), as plain text - one row per "
                "logical line, blank-line separated. Table rows kept "
                "verbatim (no HTML, no column re-split). Running "
                "headers and page numbers stripped. The 2010s file "
                "rendered its tables as <table> markup; this is the "
                "one deliberate format change, matching the traps "
                "build's plain-text table convention.",
            "charges_notes":
                "Fixed integer from 'has N charges' / 'starts with N "
                "charges' in non-table prose (44 items). Die-based "
                "charge items left at 0: Lantern of Revealing (1d3 "
                "charges), Nine Lives Stealer (1d8 + 1 charges). "
                "Documented, not fabricated.",
            "attunement_restrictions":
                "140 of 258 items have requiresAttunement=true. The "
                "'(Requires Attunement by a <class>)' restriction is "
                "stripped from the rarity field and is intentionally "
                "not stored anywhere else (no v2 field for it).",
            "roster_delta_vs_2010s":
                "236 (2010s) -> 258 (2024): 228 shared verbatim + 30 "
                "added; 236 = 228 shared + 8 dropped. Dropped (absent "
                "from the 2024 SRD): Arrow of Slaying, Deck of Many "
                "Things, Iron Bands of Binding, Potion of Healing, "
                "Restorative Ointment, Wand of the War Mage +1/+2/+3 "
                "(three separate entries now consolidated into one "
                "tiered entry 'Wand of the War Mage, +1, +2, or +3'). "
                "Dropped are renames/consolidations of added 2024 "
                "names (Arrow of Slaying -> Ammunition of Slaying, Deck "
                "of Many Things -> Mysterious Deck, Iron Bands of "
                "Binding -> Iron Bands, Potion of Healing -> Potions of "
                "Healing, the 3 Wand of the War Mage tiers -> one "
                "tiered entry); Restorative Ointment is absent from the "
                "2024 SRD outright. NOTE: an earlier revision of this "
                "report (253 items) wrongly listed Dancing Sword, Frost "
                "Brand, Luck Blade, Sword of Life Stealing, and Sword "
                "of Wounding as absent; that was a false negative -- "
                "their meta first line is a wrapping weapon-type list "
                "the old META_RE did not match, so all 5 were silently "
                "dropped. They ARE in the 2024 source and are now "
                "present (258 total).",
            "prose_repair":
                "PROSE_REPAIR = {'50-footlong':'50-foot-long'} - the "
                "single genuine compound-unit hyphen wrap in the body "
                "range (Feather Token swan boat). All other wrap "
                "hyphens are soft (drop-and-fuse). Scanned.",
            "log": log,
        }, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {len(values)} magic items to {OUT_JSON}")
    print(f"Log ({len(log)}) -> {OUT_REPORT}")


if __name__ == "__main__":
    main()
