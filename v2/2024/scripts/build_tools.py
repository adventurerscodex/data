"""
Build 2024/data/tools.json (v2-format) from the flat 2024 SRD PDF text
extraction (SRD_CC_v5.2.1.pdf.txt), the "Tools" section.

The v2-format reference stores values["tools"] as a plain list of name
strings. The 2024 SRD changed the roster versus the 2010s data:
  * The 17 artisan crafts and the kits keep their 2024 nouns
    ("Alchemist's Supplies", "Cook's Utensils", "Forgery Kit", ...).
  * Gaming Set and Musical Instrument are *parent* categories carrying a
    "Variants:" list; the individual variants are what the 2010s file
    listed directly. We expand the parents to their variants.
  * 2024 uses "Dice" (not 'Dice set') and drops the legacy
    "Vehicles (land or water)" entry.
So the concrete facts come from the 2024 source, not the legacy 36-item
list (see tests/test_tools_migration.py for the full rationale).

Pipeline:
  1. Read the 25 top-level "Name (price)" entries in the Tools section.
  2. For the two parent entries, expand the "Variants:" list (unwrapping
     flat line-wrap hyphens, e.g. "dul-cimer" -> "dulcimer"), splitting
     off variant names from their prices.
  3. Normalize every name to the v2 casing convention (first word
     capitalized, rest lower-cased -- a pure case change that reproduces
     the 2010s casing for all shared tools). The soft apostrophe (')
     from the 2024 source is kept verbatim, consistent with spells/
     monsters.
  4. Emit data/tools.json with the {"license","values"} envelope plus a
     decision report.

Order in the output follows the 2024 print order of the Tools section,
with variants expanded in place of their parent entry.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from build_spells import LICENSE_PARAGRAPHS  # same SRD 5.2.1 CC-BY text

HERE = Path(__file__).resolve().parent
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"
OUT_JSON = HERE.parent / "data" / "tools.json"
OUT_REPORT = HERE.parent / "data" / "tools.build-report.json"

# "Tools" section (0-based slice indices): heading "Tools" .. just before
# the "Adventuring Gear" heading. Pinned by inspection; the test oracle
# re-verifies the top-level entry count from this span on every run.
SRC_START, SRC_END = 8418, 8581

ENTRY_RE = re.compile(r"^([A-Z][A-Za-z’' \-]*?) \((\d+\s*(?:SP|GP)|Varies)\)$")
VARIANT_RE = re.compile(r"([A-Za-z][A-Za-z\- ]*?)\s*\(")


def v2case(name: str) -> str:
    """First space-separated word capitalized, rest lower-cased; apostrophe
    / hyphen preserved. A pure case change -- never alters a word."""
    words = name.split(" ")
    return " ".join(
        (w[0].upper() + w[1:].lower()) if i == 0 and w else w.lower()
        for i, w in enumerate(words)
    )


def join_wraps(chunk: list) -> str:
    """Rejoin flat-extraction line wraps: a soft end-of-line hyphen
    ("dul-\\ncimer") is dropped and the halves fused; every other wrap
    becomes a space. Skips a running header / bare page number that can
    interleave a wrap."""
    out = []
    for raw in chunk:
        s = raw.strip()
        if not s or re.fullmatch(r"System Reference Document 5\.2\.1", s) \
                or re.fullmatch(r"\d{1,3}", s):
            continue
        if out and out[-1].endswith("-"):
            out[-1] = out[-1][:-1] + s
            continue
        if out:
            out.append(" ")
        out.append(s)
    return "".join(out)


def variant_names(variants_line: str) -> list:
    """Extract variant *names* (not prices) from a joined
    "Variants:  A (price), B (price), ..." line. Each name is the run of
    name chars immediately before "("; price tokens never sit directly
    before "(" so they are excluded for free."""
    body = variants_line.split(":", 1)[1]
    return [m.group(1).strip() for m in VARIANT_RE.finditer(body)]


def main() -> None:
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    sec = lines[SRC_START:SRC_END]
    if sec[0].strip() != "Tools":
        raise ValueError(f"section start is not 'Tools': {sec[0]!r}")

    tops = [i for i in range(len(sec)) if ENTRY_RE.match(sec[i].strip())]
    if len(tops) != 25:
        raise ValueError(
            f"expected 25 top-level entries, found {len(tops)}: "
            f"{[sec[i].strip() for i in tops]}")

    out: list[str] = []
    log: list[str] = []
    for k, i in enumerate(tops):
        name = ENTRY_RE.match(sec[i].strip()).group(1)
        block_end = tops[k + 1] if k + 1 < len(tops) else len(sec)
        block = sec[i + 1:block_end]

        if name in ("Gaming Set", "Musical Instrument"):
            variants = None
            for j, line in enumerate(block):
                if line.strip().startswith("Variants:"):
                    chunk = [line]
                    for l2 in block[j + 1:]:
                        s2 = l2.strip()
                        if not s2 or ENTRY_RE.match(s2) \
                                or s2.startswith("Variants:"):
                            break
                        chunk.append(l2)
                    variants = variant_names(join_wraps(chunk))
                    break
            if not variants:
                raise ValueError(f"{name!r} block has no parseable Variants")
            log.append(f"{name!r} (parent) -> expanded to variants "
                       f"{variants}")
            out.extend(variants)
        else:
            out.append(name)
            log.append(f"{name!r}: name kept verbatim from source")

    tools = [v2case(n) for n in out]
    if len(set(tools)) != len(tools):
        raise ValueError(f"duplicate tool after casing: "
                         f"{[n for n in tools if tools.count(n) > 1]}")

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"license": {"license": LICENSE_PARAGRAPHS},
                   "values": {"tools": tools}},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump({"tool_count": len(tools),
                   "order": "2024 print order, variants expanded in place of"
                            " the Gaming Set / Musical Instrument parents",
                   "log": log},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {len(tools)} tools to {OUT_JSON}")
    print(f"Decision log ({len(log)}) -> {OUT_REPORT}")


if __name__ == "__main__":
    main()
