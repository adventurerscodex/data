"""
Build 2024/data/feats.json (v2-format) from the flat 2024 SRD PDF text
extraction (SRD_CC_v5.2.1.pdf.txt), the "Feat Descriptions" chapter.

The v2-format reference (data/v2/SRD/feats.json) is a {"license","values"}
envelope; values maps each feat name to {"description", "name"}. The legacy
2010s file ships only ONE feat (Grappler), but the 2024 SRD has a full
chapter: 4 Origin + 2 General + 4 Fighting Style + 7 Epic Boon = 17 feats.
As with conditions (14->15), the roster is taken from the 2024 source, not
the legacy file; the feat's *category* is not a v2 field (only the
Prerequisite, inside the description, is preserved).

Source shape of one feat:
    <Name>
    <X [Feat] (Prerequisite: ...)     # may wrap to 2 lines
    <intro lines or "You gain the following benefits.">
     <Label.  effect text...>          # leading-space effect bullets
    ...
A "X Feats" column-0 category heading (e.g. "General Feats") ends the
current feat; a bare 1-3 digit line is a page number; a fused "System
Reference Document 5.2.1" is dropped. No trailing-digit strip is done -- a
line legitimately ends in "D20".

The v2 `description` convention (matching the legacy Grappler):
    "Prerequisite: ...\n\n"   (only when a prerequisite exists)
    <intro>
    "\n\n* " + <bullet1>  ... one per effect, "\\n\n* " separated
    (single trailing newline)
Intro and bullets are joined across wraps (soft-hyphen forms); the one
verified mid-word artifact "Dexterit y" -> "Dexterity" is repaired.

Emit data/feats.json + data/feats.build-report.json.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from build_spells import LICENSE_PARAGRAPHS  # same SRD 5.2.1 CC-BY text

HERE = Path(__file__).resolve().parent
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"
OUT_JSON = HERE.parent / "data" / "feats.json"
OUT_REPORT = HERE.parent / "data" / "feats.build-report.json"

# The "Feat Descriptions" chapter: from "Origin Feats" .. before
# "sEllinG EquipMEnt". The test oracle re-verifies the feat count from
# this span on every run.
SRC_START, SRC_END = 7958, 8125

CATFEAT = re.compile(r"^(Origin|General|Fighting Style|Epic Boon) Feat\b")
CATHEAD = re.compile(r"^(Origin|General|Fighting Style|Epic Boon) Feats$")
BARE_PAGE = re.compile(r"^\d{1,3}$")

# Verified mid-word wrap artifacts in the feats chapter (scanned full
# range; "Dexterity" -> "Dexterit y" is the only one).
FEAT_REPAIR = {"Dexterit y": "Dexterity"}


def _fuse(prev: str, cur: str) -> str:
    a = prev.rstrip()
    if a.endswith("-"):
        return a[:-1].rstrip() + cur
    return a + " " + cur


def _repair(text: str) -> str:
    for bad, good in FEAT_REPAIR.items():
        text = text.replace(bad, good)
    return text


def parse_feats() -> dict:
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    heads = [i for i in range(SRC_START, SRC_END)
             if i + 1 < len(lines) and CATFEAT.match(lines[i + 1].strip())]
    if len(heads) != 17:
        raise ValueError(
            f"expected 17 feats, found {len(heads)}: "
            f"{[lines[i].strip() for i in heads]}")

    feats: dict = {}
    log: list = []
    for k, h in enumerate(heads):
        name = lines[h].strip()
        i = h + 1
        cat_text = lines[i].rstrip().strip()
        i += 1
        while "(" in cat_text and not cat_text.rstrip().endswith(")") \
                and i < len(lines):
            cat_text = cat_text.rstrip() + " " + lines[i].strip().rstrip()
            i += 1
        category = CATFEAT.match(cat_text).group(1)
        pm = re.search(r"\((.*?)\)\s*$", cat_text)
        if pm:
            # the parenthetical carries a "Prerequisite:" label; strip it so
            # the description prepends the label exactly once
            prereq = _repair(re.sub(r"^Prerequisite:\s*", "",
                                    re.sub(r"\s+", " ", pm.group(1).strip())))
        else:
            prereq = ""

        body_lines = []
        for j in range(i, heads[k + 1] if k + 1 < len(heads) else SRC_END):
            s = lines[j].rstrip()
            if BARE_PAGE.match(s.strip()):
                continue
            body_lines.append(s)

        intro = []
        bullets = []
        cur = None
        for ln in body_lines:
            if ln.startswith(" "):
                if cur is not None:
                    bullets.append(cur)
                cur = ln[1:].strip()
            else:
                s = re.sub(r"System Reference[\s\S]*$", "", ln)
                s = s.rstrip().strip()
                if not s:
                    continue
                if CATHEAD.match(s):
                    break
                if cur is None:
                    intro.append(s)
                else:
                    cur = _fuse(cur, s)
        if cur is not None:
            bullets.append(cur)

        parts = []
        if prereq:
            parts.append(f"Prerequisite: {prereq}")
        intro_text = _repair(re.sub(r"\s+", " ", " ".join(intro)).strip())
        if intro_text:
            parts.append(intro_text)
        for b in bullets:
            bb = _repair(re.sub(r"\s{2,}", " ", b))
            parts.append(f"* {bb}")
        feats[name] = {
            "name": name,
            "description": "\n\n".join(parts) + "\n",
        }
        log.append(f"{name} ({category}): prereq={prereq!r}, "
                   f"bullets={len(bullets)}")

    return feats, log


def main() -> None:
    feats, log = parse_feats()

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"license": {"license": LICENSE_PARAGRAPHS},
                   "values": dict(sorted(feats.items()))},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump({"feat_count": len(feats),
                   "note": "2024 chapter has 17 feats (4 Origin, 2 General, "
                           "4 Fighting Style, 7 Epic Boon); the 2010s file "
                           "carried only 1 (Grappler). Category is not a "
                           "v2 field; the Prerequisite is kept in the "
                           "description.",
                   "log": log},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {len(feats)} feats to {OUT_JSON}")
    print(f"Log ({len(log)}) -> {OUT_REPORT}")


if __name__ == "__main__":
    main()
