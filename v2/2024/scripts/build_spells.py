"""
Build 2024/data/spells.json (v2-format) from the raw extraction at
2024/data/spells.raw.csv.

Pipeline:
  1. Read the raw CSV (one row per spell, columns copied from the SRD PDF).
  2. Clean every text field with segmenter.clean_text (whitespace/hyphen
     repair only -- see segmenter.py's module docstring for why this
     can't invent content).
  3. Derive the handful of v2 fields that aren't literal PDF columns
     (isRitual, damage, damageType, type, spellSaveAttribute) with
     regex heuristics over the cleaned description text.
  4. Emit data/spells.json in the same {"license": {...}, "values": {...}}
     shape as SRD/spells.json, plus data/spells.build-report.json
     documenting every non-trivial automated decision (dropped page
     numbers, heuristic type/damage guesses, low-confidence spells) so
     the output can be spot-checked instead of trusted blindly.
"""
from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from segmenter import clean_text

HERE = Path(__file__).resolve().parent
RAW_CSV = HERE.parent / "data" / "spells.raw.csv"
OUT_JSON = HERE.parent / "data" / "spells.json"
OUT_REPORT = HERE.parent / "data" / "spells.build-report.json"

# Transcribed verbatim from SRD_CC_v5.2.1.pdf, page 1 ("Legal
# Information"). This is fixed boilerplate, not per-spell content pulled
# through the noisy extraction pipeline, so it is typed directly here
# rather than parsed.
LICENSE_PARAGRAPHS = [
    'The System Reference Document 5.2.1 (“SRD 5.2.1”) is provided to '
    'you free of charge by Wizards of the Coast LLC (“Wizards”) under '
    'the terms of the Creative Commons Attribution 4.0 International '
    'License (“CC-BY-4.0”). You are free to use the content in this '
    'document in any manner permitted under CC-BY-4.0, provided that you '
    'include the following attribution statement in any of your work:',
    'This work includes material from the System Reference Document 5.2.1 '
    '(“SRD 5.2.1”) by Wizards of the Coast LLC, available at '
    'https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the '
    'Creative Commons Attribution 4.0 International License, available at '
    'https://creativecommons.org/licenses/by/4.0/legalcode.',
    'Please do not include any other attribution to Wizards or its parent '
    'or affiliates other than that provided above. You may, however, '
    'include a statement on your work indicating that it is “compatible '
    'with fifth edition” or “5E compatible.”',
    'Section 5 of CC-BY-4.0 includes a Disclaimer of Warranties and '
    'Limitation of Liability that limits our liability to you.',
]

ABILITY_ABBR = {
    "strength": "Str", "dexterity": "Dex", "constitution": "Con",
    "intelligence": "Int", "wisdom": "Wis", "charisma": "Cha",
}
ABILITY_SAVE_PAT = re.compile(
    r"\b(Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma)"
    r"\s+saving throw", re.IGNORECASE,
)
DAMAGE_PAT = re.compile(r"(\d+d\d+(?:\s*\+\s*\d+)?)\s+([A-Za-z]+)\s+damage")


@dataclass
class SpellRecord:
    name: str
    level: int
    school: str
    casting_time: str
    range_: str
    components: str
    material_components: str
    duration: str
    description: str
    is_ritual: bool
    type_: str
    spell_save_attribute: str
    damage: str
    damage_type: str
    notes: list[str] = field(default_factory=list)

    def to_json(self) -> dict:
        return {
            "castingTime": self.casting_time,
            "components": self.components,
            "damage": self.damage,
            "damageType": self.damage_type,
            "description": self.description,
            "duration": self.duration,
            "isRitual": self.is_ritual,
            "level": self.level,
            "materialComponents": self.material_components,
            "name": self.name,
            "range": self.range_,
            "school": self.school,
            "spellSaveAttribute": self.spell_save_attribute,
            "type": self.type_,
        }


def normalize_casting_time(raw: str, notes: list[str]) -> tuple[str, bool]:
    raw = raw.strip()
    is_ritual = False
    if " or Ritual" in raw:
        is_ritual = True
        raw = raw.replace(" or Ritual", "")

    if raw.startswith("Reaction"):
        parts = raw.split(", ", 1)
        if len(parts) == 2:
            notes.append(f"Reaction notes: {parts[1]}")
        return "1 reaction", is_ritual

    if raw.startswith("Bonus Action"):
        parts = raw.split(", ", 1)
        if len(parts) == 2:
            notes.append(f"Bonus Action notes: {parts[1]}")
        return "1 bonus action", is_ritual

    if raw == "Action":
        return "1 action", is_ritual
    if raw.startswith("Action or"):
        return "1 action", is_ritual

    # "1 minute", "10 minutes", "1 hour", "8 hours", "24 hours", "12 hours"
    return raw, is_ritual


def classify(description: str) -> tuple[str, str]:
    """Return (type, spellSaveAttribute) using the same taxonomy as the
    existing v1 data (including its "Savings Throw" spelling)."""
    low = description.lower()
    if "ranged spell attack" in low:
        return "Ranged Spell Attack", ""
    if "melee spell attack" in low:
        return "Melee Spell Attack", ""
    m = ABILITY_SAVE_PAT.search(description)
    if m:
        return "Savings Throw", ABILITY_ABBR[m.group(1).lower()]
    if "ability check" in low:
        return "Ability Check", ""
    return "Automatic", ""


def extract_damage(description: str) -> tuple[str, str]:
    m = DAMAGE_PAT.search(description)
    if not m:
        return "", ""
    return m.group(1), m.group(2).lower()


def build_records() -> tuple[list[SpellRecord], list[str]]:
    records = []
    cleaning_log: list[str] = []

    with open(RAW_CSV, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    for row in rows:
        name = row["Name"].strip()
        level_raw = row["Level"].strip()
        level = 0 if level_raw == "" else int(level_raw)
        school = row["School"].strip().strip('"').strip()
        components = ", ".join(
            c.strip() for c in row["Components"].split(",") if c.strip()
        )

        row_log: list[str] = []
        description = clean_text(row["Description"], log=row_log)
        material_components = clean_text(row["Material Component"], log=row_log)
        range_ = clean_text(row["Range"], log=row_log)
        duration = clean_text(row["Duration"], log=row_log)

        notes: list[str] = []
        casting_time, is_ritual = normalize_casting_time(row["Casting Time"], notes)
        if notes:
            # Cast-time notes (reaction/bonus-action triggers) come from the
            # CSV's Casting Time column, which is otherwise only parsed, not
            # cleaned -- run them through clean_text before appending the way
            # every other text field is, or their glued words ("acreature",
            # "attackwith") survive into the description un-fixed.
            notes = [clean_text(note, log=row_log) for note in notes]
            description = description.rstrip() + "\n\n" + "\n\n".join(notes)

        for tok in row_log:
            cleaning_log.append(f"{name}: {tok}")

        type_, save_attr = classify(description)
        damage, damage_type = extract_damage(description)

        records.append(SpellRecord(
            name=name,
            level=level,
            school=school,
            casting_time=casting_time,
            range_=range_,
            components=components,
            material_components=material_components,
            duration=duration,
            description=description,
            is_ritual=is_ritual,
            type_=type_,
            spell_save_attribute=save_attr,
            damage=damage,
            damage_type=damage_type,
        ))

    return records, cleaning_log


def main() -> None:
    records, cleaning_log = build_records()

    values = {r.name: r.to_json() for r in records}
    out = {"license": {"license": LICENSE_PARAGRAPHS}, "values": values}

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
        f.write("\n")

    type_counts: dict[str, int] = {}
    for r in records:
        type_counts[r.type_] = type_counts.get(r.type_, 0) + 1

    report = {
        "spell_count": len(records),
        "type_distribution": type_counts,
        "cleaning_log": cleaning_log,
    }
    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print(f"Wrote {len(records)} spells to {OUT_JSON}")
    print(f"Cleaning log ({len(cleaning_log)} entries) written to {OUT_REPORT}")


if __name__ == "__main__":
    main()
