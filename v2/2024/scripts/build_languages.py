"""
Build 2024/data/languages.json (v2-format) from the flat 2024 SRD PDF
text extraction (SRD_CC_v5.2.1.pdf.txt).

The v2-format reference stores values["languages"] as a plain list of name
strings. The 2024 SRD widened the roster versus the 2010s data: it keeps
the same standard languages but moves Draconic into the rollable Standard
Languages table, and adds three rare languages not in the 2010s list
(Common Sign Language, Thieves' Cant, Druidic) -- 19 languages total. As
with monsters and spells, the roster is taken from the 2024 source, not
the legacy 16-item list.

Pipeline:
  1. Read the "Standard Languages" table rows and drop the leading roll
     column ("1d12 Language" header, then "1", "3–4", "—", ...).
  2. Read the "Rare Languages" table rows, which are printed two-up in
     two columns, and read them left-then-right per row.
  3. Strip the footnote asterisk the printer appends to Primordial; keep
     every other name verbatim (including the soft apostrophe in
     Thieves’ Cant).
  4. Emit data/languages.json with the same {"license","values"} envelope
     and a decision report.

Order in the output follows the 2024 source: standard-table order first,
then rare-table order, exactly as printed.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from build_spells import LICENSE_PARAGRAPHS  # same SRD 5.2.1 CC-BY text

HERE = Path(__file__).resolve().parent
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"
OUT_JSON = HERE.parent / "data" / "languages.json"
OUT_REPORT = HERE.parent / "data" / "languages.build-report.json"

# Pinned table spans of the flat extraction (0-based slice indices).
STD_START, STD_END = 2041, 2053      # "Standard Languages" .. "12 Orc" row
RARE_START, RARE_END = 2058, 2065    # "Rare Languages" .. "Infernal" row


def clean(cell: str) -> str:
    # the printer appends a footnote asterisk to Primordial*
    return cell.strip().rstrip("*").strip()


def rare_cells(row: str) -> list:
    """Split a rare-table row into its (up to two) column entries.

    The table is two-column; in the 2024 source every rare-language name
    is a single word except Deep Speech (left) and Thieves' Cant (right),
    which share a line (4 tokens = split 2 + 2). Any other token count
    would be ambiguous, so fail loudly rather than guess.
    """
    cells = row.split()
    if not cells:
        return []
    if len(cells) == 1:
        return [cells[0]]
    if len(cells) == 2:
        return [cells[0], cells[1]]
    if len(cells) == 4:
        return [" ".join(cells[:2]), " ".join(cells[2:])]
    raise ValueError(f"ambiguous rare-table row: {row!r}")


def main() -> None:
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    log: list[str] = []
    langs: list[str] = []

    # ---- standard table -----------------------------------------------
    std = lines[STD_START:STD_END]
    assert std[0].strip() == "Standard Languages", f"{std[0]!r}"
    assert std[1].strip() == "1d12 Language", f"{std[1]!r}"
    for row in std[2:]:
        s = row.strip()
        m = re.match(r"^(1d12|—|\d+ ?(?:–|[-–]) ?\d+|\d+)\s+(.*)$", s)
        if not m:
            raise ValueError(f"unparseable standard row: {s!r}")
        name = clean(m.group(2))
        langs.append(name)
        log.append(f"standard: {name!r} (row {s!r})")

    # ---- rare table (two columns, left then right) ---------------------
    rare = lines[RARE_START:RARE_END]
    assert rare[0].strip() == "Rare Languages", f"{rare[0]!r}"
    for row in rare[2:]:
        for cell in rare_cells(row):
            name = clean(cell)
            langs.append(name)
            log.append(f"rare: {name!r} (cell {cell!r})")

    out = {"license": {"license": LICENSE_PARAGRAPHS},
           "values": {"languages": langs}}
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
        f.write("\n")
    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump({"language_count": len(langs),
                   "order": "standard-table order, then rare-table order",
                   "log": log},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {len(langs)} languages to {OUT_JSON}")
    print(f"Decision log ({len(log)}) -> {OUT_REPORT}")


if __name__ == "__main__":
    main()
