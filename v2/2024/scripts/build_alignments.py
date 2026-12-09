"""
Build 2024/data/alignments.json (v2-format) from the flat 2024 SRD PDF
text extraction (SRD_CC_v5.2.1.pdf.txt).

This is the simplest category in the migration: the v2-format reference
(v2/SRD/alignments.json) stores values["alignments"] as a list of the nine
short label strings ("Lawful good (LG)" ...), with no per-record prose. So
the builder:

  1. Locates the "The Nine Alignments" block in the character-creation
     chapter (pinned line range, re-verified each run by the test oracle).
  2. Collects the nine entry header lines ("Lawful Good (LG). ..." --
     exactly one per alignment) and normalizes them to the v2 string
     convention: first word capitalized, remaining word lowercased, code
     in trailing parens, no trailing period. The 2024 source also prints
     the Neutral entry's prose in a different page position from the
     rest of its block, but only the header lines are used, so the
     page-break interleaving is irrelevant here.
  3. Emits data/alignments.json with the same {"license", "values"}
     envelope as the other categories, plus
     data/alignments.build-report.json documenting the decisions.

Values come from the 2024 source; the legacy v2/SRD file defines only the
string convention (which the 2024 source matches one-for-one).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from build_spells import LICENSE_PARAGRAPHS  # same SRD 5.2.1 CC-BY text

HERE = Path(__file__).resolve().parent
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"
OUT_JSON = HERE.parent / "data" / "alignments.json"
OUT_REPORT = HERE.parent / "data" / "alignments.build-report.json"

# "The Nine Alignments" block: heading .. final entry. Pinned by
# inspection; tests/test_alignments_migration.py re-verifies the entry
# count from this same span on every run.
SRC_START, SRC_END = 2156, 2211

# Canonical (name, code) pairs in the v2/SRD (and 2024) order:
# good row, neutral row, evil row.
ALIGNMENTS = [
    ("Lawful Good", "LG"), ("Neutral Good", "NG"), ("Chaotic Good", "CG"),
    ("Lawful Neutral", "LN"), ("Neutral", "N"), ("Chaotic Neutral", "CN"),
    ("Lawful Evil", "LE"), ("Neutral Evil", "NE"), ("Chaotic Evil", "CE"),
]

# An entry header line: "<Name> (<CODE>). " -- the name is printed in Title
# Case in the 2024 source, with the summary following the period.
ENTRY_RE = re.compile(
    r"^([A-Za-z]+(?: [A-Za-z]+)?) \(([A-Z]{1,2})\)\.")


def to_v2_string(name: str, code: str) -> str:
    """v2 convention: "First second (XX)" -- first word capitalized, any
    following word lowercased, code in trailing parens, no period."""
    words = name.split()
    norm = " ".join([words[0]] + [w.lower() for w in words[1:]])
    return f"{norm} ({code})"


def collect_entries() -> dict:
    """Return {code: name-printed-in-source} for the nine alignments,
    verifying each code appears exactly once as an entry header."""
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    found: dict = {}
    for line in lines[SRC_START:SRC_END]:
        m = ENTRY_RE.match(line.strip())
        if not m:
            continue
        name, code = m.group(1), m.group(2)
        if (name, code) not in ALIGNMENTS:
            raise ValueError(f"unexpected alignment entry {name!r} ({code})")
        if code in found:
            raise ValueError(f"duplicate alignment entry for code {code!r}")
        found[code] = name
    missing = [c for _, c in ALIGNMENTS if c not in found]
    if missing:
        raise ValueError(f"alignment entries missing from source: {missing}")
    return found


def build():
    log: list[str] = []
    source = collect_entries()

    # Verify the source spells all nine names in Title Case (as expected)
    # so the normalization below is a pure case/convention change.
    for name, code in ALIGNMENTS:
        if source[code].lower() != name.lower():
            raise ValueError(
                f"source name {source[code]!r} for code {code!r} does not "
                f"match canonical {name!r} even ignoring case")

    values = [to_v2_string(name, code) for name, code in ALIGNMENTS]
    for name, code in ALIGNMENTS:
        log.append(f"{to_v2_string(name, code)}: from source {source[code]!r} "
                   f"({code!r}) -- case normalized to v2 convention")

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"license": {"license": LICENSE_PARAGRAPHS},
                   "values": {"alignments": values}},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump({"alignment_count": len(values), "log": log},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {len(values)} alignments to {OUT_JSON}")
    print(f"Decision log ({len(log)}) -> {OUT_REPORT}")


if __name__ == "__main__":
    build()
