"""
Validate 2024/data/spells.json against two independent things:

  1. Format: does every record have the exact same shape (keys, types,
     enums) as the existing v2 data at SRD/spells.json?
  2. Content: are there leftover extraction artifacts (glued words,
     literal escape sequences, dropped page numbers that look wrong),
     and -- the important check against hallucination -- does a sample
     of each spell's description actually appear, verbatim modulo
     whitespace, in the raw PDF text? A description that can't be found
     in the source PDF was not faithfully extracted.

Run: python3 validate_spells.py [--sample N]
Exit code is non-zero if any FAIL-level check fails.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
V1_SPELLS = HERE.parent.parent / "SRD" / "spells.json"
V2_JSON = HERE.parent / "data" / "spells.json"
PDF_TEXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"

EXPECTED_KEYS = {
    "castingTime", "components", "damage", "damageType", "description",
    "duration", "isRitual", "level", "materialComponents", "name",
    "range", "school", "spellSaveAttribute", "type",
}
SCHOOLS = {
    "Abjuration", "Conjuration", "Divination", "Enchantment",
    "Evocation", "Illusion", "Necromancy", "Transmutation",
}
TYPES = {
    "Automatic", "Savings Throw", "Ability Check", "Attack Roll",
    "Contest", "Ranged Spell Attack", "Melee Spell Attack",
}
SAVE_ATTRS = {"", "Str", "Dex", "Con", "Int", "Wis", "Cha"}


class Report:
    def __init__(self):
        self.failures: list[str] = []
        self.warnings: list[str] = []

    def fail(self, msg: str):
        self.failures.append(msg)

    def warn(self, msg: str):
        self.warnings.append(msg)

    def ok(self) -> bool:
        return not self.failures


def load_v2() -> dict:
    with open(V2_JSON, encoding="utf-8") as f:
        return json.load(f)


def check_top_level_shape(data: dict, report: Report):
    if set(data.keys()) != {"license", "values"}:
        report.fail(f"top-level keys {sorted(data.keys())} != " "{'license', 'values'}")
        return
    if "license" not in data.get("license", {}):
        report.fail("data['license'] missing nested 'license' list (v1 shape is "
                     "{'license': {'license': [...]}})")
    if not isinstance(data["license"].get("license"), list) or not data["license"]["license"]:
        report.fail("license paragraphs list is empty or not a list")


def check_record_schema(name: str, rec: dict, report: Report):
    keys = set(rec.keys())
    if keys != EXPECTED_KEYS:
        missing = EXPECTED_KEYS - keys
        extra = keys - EXPECTED_KEYS
        report.fail(f"{name}: schema mismatch (missing={missing}, extra={extra})")
        return

    if not isinstance(rec["level"], int) or not (0 <= rec["level"] <= 9):
        report.fail(f"{name}: level {rec['level']!r} not an int in 0-9")
    if rec["school"] not in SCHOOLS:
        report.fail(f"{name}: unknown school {rec['school']!r}")
    if not isinstance(rec["isRitual"], bool):
        report.fail(f"{name}: isRitual is not a bool")
    if rec["type"] not in TYPES:
        report.fail(f"{name}: unknown type {rec['type']!r}")
    if rec["spellSaveAttribute"] not in SAVE_ATTRS:
        report.fail(f"{name}: unknown spellSaveAttribute {rec['spellSaveAttribute']!r}")
    if rec["type"] == "Savings Throw" and not rec["spellSaveAttribute"]:
        report.warn(f"{name}: type is 'Savings Throw' but spellSaveAttribute is empty")
    if rec["spellSaveAttribute"] and rec["type"] != "Savings Throw":
        report.warn(f"{name}: spellSaveAttribute set but type is {rec['type']!r}")
    if not rec["name"].strip():
        report.fail(f"{name}: empty name")
    if not rec["description"].strip():
        report.fail(f"{name}: empty description")
    comps = [c.strip() for c in rec["components"].split(",") if c.strip()]
    if not comps or any(c not in ("V", "S", "M") for c in comps):
        report.fail(f"{name}: malformed components {rec['components']!r}")
    if rec["damage"] and not re.fullmatch(r"\d+d\d+(\s*\+\s*\d+)?", rec["damage"]):
        report.warn(f"{name}: unusual damage expression {rec['damage']!r}")


ARTIFACT_CHECKS = [
    (re.compile(r"\\[nrt]"), "literal backslash-escape sequence"),
    (re.compile(r"[A-Za-z] -[A-Za-z]"), "un-rejoined hyphen (possible line-wrap artifact)"),
    (re.compile(r"  +"), "double space"),
    (re.compile(r"(?<=\s)\d{3}(?=[a-zA-Z])"), "possible leftover page number glued to a word"),
    (re.compile(r",[a-zA-Z]"), "comma glued to next word"),
    (re.compile(r"[a-zA-Z]\("), "missing space before parenthesis"),
]


def check_text_artifacts(name: str, rec: dict, report: Report):
    for field in ("description", "materialComponents", "range", "duration"):
        text = rec[field]
        for pat, label in ARTIFACT_CHECKS:
            if pat.search(text):
                report.warn(f"{name}.{field}: {label}")


def normalize(text: str) -> str:
    # Keep only letters/digits: the raw PDF dump has stray line-wrap
    # hyphens inside words (e.g. "mean-\ning") and inconsistent curly vs.
    # straight quotes/apostrophes, neither of which should cause a
    # verbatim-content check to report a false mismatch.
    return re.sub(r"[^a-z0-9]", "", text.lower())


def check_against_pdf(records: list[dict], pdf_norm: str, report: Report, sample_size: int, seed: int):
    rng = random.Random(seed)
    sample = rng.sample(records, min(sample_size, len(records)))
    misses = []
    for rec in sample:
        words = rec["description"].split()
        snippet = " ".join(words[:12]) if len(words) >= 12 else rec["description"]
        if normalize(snippet) not in pdf_norm:
            misses.append(rec["name"])
    if misses:
        report.fail(
            f"{len(misses)}/{len(sample)} sampled spells' description opening "
            f"could not be found verbatim in the source PDF text: {misses}"
        )
    return len(sample) - len(misses), len(sample)


def check_against_v1(v2_values: dict, report: Report):
    if not V1_SPELLS.exists():
        report.warn("no v1 SRD/spells.json found to diff spell-name coverage against")
        return
    with open(V1_SPELLS, encoding="utf-8") as f:
        v1 = json.load(f)
    v1_names = set(v1["values"].keys())
    v2_names = set(v2_values.keys())
    dropped = v1_names - v2_names
    added = v2_names - v1_names
    if dropped:
        report.warn(f"{len(dropped)} spell(s) present in the 2014 SRD but not in the "
                     f"2024 build (expected for some -- 2024 removed/renamed a few): "
                     f"{sorted(dropped)[:15]}{'...' if len(dropped) > 15 else ''}")
    report.warn(f"{len(added)} spell(s) new in the 2024 SRD vs. the 2014 data "
                 f"(expected)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, default=40)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()

    report = Report()
    data = load_v2()
    check_top_level_shape(data, report)
    values = data["values"]

    names = list(values.keys())
    if len(names) != len(set(n.lower() for n in names)):
        report.fail("duplicate spell names (case-insensitive)")

    for name, rec in values.items():
        check_record_schema(name, rec, report)
        check_text_artifacts(name, rec, report)

    check_against_v1(values, report)

    pdf_text = PDF_TEXT.read_text(encoding="utf-8")
    pdf_norm = normalize(pdf_text)
    records = list(values.values())
    hits, total = check_against_pdf(records, pdf_norm, report, args.sample, args.seed)

    print(f"Spells checked: {len(values)}")
    print(f"PDF cross-check: {hits}/{total} sampled descriptions found verbatim in source PDF")
    print(f"Warnings: {len(report.warnings)}")
    for w in report.warnings[:50]:
        print(f"  WARN: {w}")
    if len(report.warnings) > 50:
        print(f"  ... and {len(report.warnings) - 50} more warnings")
    print(f"Failures: {len(report.failures)}")
    for f in report.failures:
        print(f"  FAIL: {f}")

    sys.exit(0 if report.ok() else 1)


if __name__ == "__main__":
    main()
