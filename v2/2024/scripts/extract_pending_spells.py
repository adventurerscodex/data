"""
Parse the ~15 spells staged in 2024/spells-needs-processing.txt (a
semi-structured dump mixed in with a few monster/summon stat blocks that
aren't spells) and append them to 2024/data/spells.raw.csv in the same
column shape build_spells.py already reads, so they flow through the
same cleaning + schema pipeline as everything else.

The source format here is one blank-line-delimited block per spell:
    <Name>
    Cantrip <School> (<Class list>)      # or a quoted "Name","Level","School" line
    Casting Time: <value>
    Range: <value>
    Components: <value>
    Duration: <value>
    <description, possibly wrapped across multiple lines>

Blocks that don't match this shape (stat blocks like "Animated Object")
are skipped -- they're not spells and were never meant to be migrated
this way.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

from segmenter import clean_text

HERE = Path(__file__).resolve().parent
SRC_TXT = HERE.parent / "spells-needs-processing.txt"
RAW_CSV = HERE.parent / "data" / "spells.raw.csv"

FIELD_PAT = re.compile(r"^(Casting Time|Range|Components|Duration):\s*(.*)$")
CANTRIP_PAT = re.compile(r"^Cantrip\s+(\w+)\s*\(")
QUOTED_NAME_PAT = re.compile(r'^"([^"]+)","(\d+)","(\w+)"')


def split_blocks(text: str) -> list[list[str]]:
    blocks, current = [], []
    for line in text.split("\n"):
        if line.strip() == "":
            if current:
                blocks.append(current)
                current = []
        else:
            current.append(line)
    if current:
        blocks.append(current)
    return blocks


def parse_block(lines: list[str]) -> dict | None:
    m = QUOTED_NAME_PAT.match(lines[0])
    if m:
        name, level, school = m.group(1), m.group(2), m.group(3)
        rest = lines[1:]
    else:
        name = lines[0].strip()
        level, school = "", ""
        rest = lines[1:]
        if rest:
            cm = CANTRIP_PAT.match(rest[0])
            if cm:
                level = ""
                school = cm.group(1)
                rest = rest[1:]
                # The class list in parens can wrap onto the next line
                # (e.g. "Cantrip Transmutation (Bard, Cleric, Druid,\n
                # Wizard)") -- skip any such continuation before fields.
                while rest and not FIELD_PAT.match(rest[0]):
                    rest = rest[1:]
            else:
                # school/class line may wrap onto the next line before
                # "Casting Time:" -- consume lines until we hit a field.
                while rest and not FIELD_PAT.match(rest[0]):
                    rest = rest[1:]

    fields: dict[str, str] = {}
    i = 0
    while i < len(rest):
        fm = FIELD_PAT.match(rest[i])
        if not fm:
            break
        key, val = fm.group(1), fm.group(2)
        # A field's value can spill onto the next line if it wasn't a
        # recognized field line (rare in this file, but Mending/Message
        # wrap their class list, not a field, so this loop only ever
        # consumes true "Field: value" lines here).
        fields[key] = val
        i += 1

    if not fields:
        return None  # not a spell block (e.g. a monster stat block)

    description = " ".join(l.strip() for l in rest[i:] if l.strip())
    if not description:
        return None

    components = fields.get("Components", "")
    material = ""
    cm = re.match(r"^(.*?)\s*\(([^)]*)\)\s*$", components)
    if cm:
        components, material = cm.group(1).strip(), cm.group(2).strip()

    # A handful of short (< 6 char) glued-word pairs in this file's
    # sentences fall below segmenter.fix_glued_words's min_len threshold
    # (chosen there to avoid ambiguous short splits across the whole
    # corpus) and so pass through untouched. Verified by hand against
    # the source lines above; each is an unambiguous single fix.
    SHORT_GLUE_FIXES = {
        "ofthe": "of the", "ofa": "of a", "oryou": "or you", "ifit": "if it",
        "inany": "in any", "butit": "but it", "itis": "it is",
        "itto": "it to", "letgo": "let go",
    }

    def strip_artifacts(value: str) -> str:
        value = value.replace("`", "").strip()
        value = clean_text(value)
        value = re.sub(r"\(120feet\)", "(120 feet)", value)
        for glued, fixed in SHORT_GLUE_FIXES.items():
            value = re.sub(rf"\b{glued}\b", fixed, value)
        # A PDF page-footer number glued straight onto the end of a
        # field with no separating space or unit (e.g. "60 feet172",
        # "...(4d8).158") -- confirmed by inspection to be a stray page
        # number in every occurrence in this file, never a real value.
        # clean_text's own page-number stripper requires a preceding
        # space, which an end-of-field glue doesn't have.
        value = re.sub(r"(?<=[a-zA-Z)])\s?(\d{2,3})$", "", value)
        value = re.sub(r"\.\s?(\d{2,3})$", ".", value)
        return value.strip()

    return {
        "Name": name,
        "Level": level,
        "School": school,
        "Casting Time": strip_artifacts(fields.get("Casting Time", "")),
        "Range": strip_artifacts(fields.get("Range", "")),
        "Components": components.strip(),
        "Material Component": material,
        "Duration": strip_artifacts(fields.get("Duration", "")),
        "Description": strip_artifacts(description),
    }


def main() -> None:
    text = SRC_TXT.read_text(encoding="utf-8")
    # "Mending" and "Message" are the one pair of spell blocks in this
    # file with no blank line between them (Mending's description runs
    # straight into "Message" on the next line), which would otherwise
    # get merged into a single, corrupted "Mending" record.
    marker = "such an object.\nMessage\n"
    assert marker in text, "expected Mending/Message boundary text not found"
    text = text.replace(marker, "such an object.\n\nMessage\n")
    blocks = split_blocks(text)

    parsed = []
    for block in blocks:
        if block[0].startswith('x"') or block[0].startswith('"Acid Arrow"'):
            continue  # the already-migrated Acid Arrow JSON scratch block
        rec = parse_block(block)
        if rec:
            parsed.append(rec)

    print(f"Parsed {len(parsed)} spell block(s):")
    for r in parsed:
        print(f"  {r['Name']!r} (level={r['Level'] or '0'}, school={r['School']})")

    with open(RAW_CSV, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        existing_names = {row["Name"] for row in reader}

    new_rows = [r for r in parsed if r["Name"] not in existing_names]
    skipped = [r["Name"] for r in parsed if r["Name"] in existing_names]
    if skipped:
        print(f"Already present, skipping: {skipped}")

    with open(RAW_CSV, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        for r in new_rows:
            writer.writerow(r)

    print(f"Appended {len(new_rows)} new row(s) to {RAW_CSV}")


if __name__ == "__main__":
    main()
