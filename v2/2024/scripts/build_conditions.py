"""
Build 2024/data/conditions.json (v2-format) from the flat 2024 SRD PDF
text extraction (SRD_CC_v5.2.1.pdf.txt).

The v2-format reference (data/v2/SRD/conditions.json) is a
{"license","values"} envelope; values maps each condition name to
{"conditionName": <name>, "conditionDescription": <prose>}. The 2010s file
has 14 conditions; the 2024 SRD lists 15 (it adds *Unconscious*). The 2024
wording is restructured into labeled effect bullets, so the description
text is the 2024 text (NOT the legacy text): each source effect bullet
(" Label.  text") becomes "* Label.  text", joined with newlines, and the
"While you have the X condition..." intro is dropped.

Source: the 15 "Name [Condition]" entries, scattered (alphabetically)
through the Rules Glossary and interleaved with non-condition entries. A
condition's prose runs from its own entry line to the next glossary
heading. The flat extraction keeps effect bullets indented with a leading
space and wraps/continuations at column 0, so:
  * leading-space line  -> a new effect bullet ("Label.  text")
  * column-0 line       -> the intro (before the first bullet; dropped) or
                           a wrap-continuation of the current bullet
  * a soft end-of-line hyphen wrap ("num-/ber") is fused; other wraps
    become a space. A running header (+page number) fused onto the last
    bullet is stripped.

Emit data/conditions.json + data/conditions.build-report.json. Names are
used verbatim as the record key and conditionName field (Title Case, as
printed). The description is "\\n".join("* " + bullet for each) + "\\n",
matching the v2 file's bullet format exactly.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from build_spells import LICENSE_PARAGRAPHS  # same SRD 5.2.1 CC-BY text

HERE = Path(__file__).resolve().parent
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"
OUT_JSON = HERE.parent / "data" / "conditions.json"
OUT_REPORT = HERE.parent / "data" / "conditions.build-report.json"

# The 15 "Name [Condition]" entries live in the Rules Glossary. The span
# brackets the first (Blinded) and last (Unconscious); the test oracle
# re-verifies the count from this span on every run.
SRC_START, SRC_END = 17320, 18760

COND_HEAD = re.compile(r"^([A-Z][A-Za-z]+) \[Condition\]$")
GLOSS_HEAD = re.compile(
    r"^[A-Z][A-Za-z'’\-]+(?: [A-Z][A-Za-z'’\-]+){0,3}(?: \[[A-Za-z /]+\])?$")


def _fuse(prev: str, cur: str) -> str:
    a = prev.rstrip()
    if a.endswith("-"):
        return a[:-1].rstrip() + cur
    return a + " " + cur


def _clean_bullet(text: str) -> str:
    text = re.sub(r"\s*System Reference[\s\S]*$", "", text)
    text = re.sub(r"\s*\d{1,3}$", "", text)
    return text.strip()


def _block_end(lines: list, h: int, heads: list) -> int:
    for i in range(h + 1, min(h + 90, len(lines))):
        l = lines[i]
        if not l.startswith(" ") and GLOSS_HEAD.match(l.strip()):
            return i
    nxt = [hh for hh in heads if hh > h]
    return min(nxt) if nxt else min(h + 90, len(lines))


def parse_condition(name: str, lines: list, h: int, end: int) -> list:
    bullets: list[str] = []
    cur: str | None = None
    for line in lines[h + 1:end]:
        if line.startswith(" "):
            if cur is not None:
                bullets.append(cur)
            cur = line[1:].strip()
        else:
            s = line.rstrip()
            if not s.strip():
                continue
            if cur is None:
                continue                     # the intro line
            if GLOSS_HEAD.match(s.strip()):
                break
            cur = _fuse(cur, s.strip())
    if cur is not None:
        bullets.append(cur)
    return [_clean_bullet(b) for b in bullets if _clean_bullet(b)]


def description(bullets: list) -> str:
    return "\n".join(f"* {b}" for b in bullets) + "\n"


def main() -> None:
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    heads = [i for i in range(SRC_START, SRC_END)
             if COND_HEAD.match(lines[i].strip())]
    if len(heads) != 15:
        raise ValueError(
            f"expected 15 conditions, found {len(heads)}: "
            f"{[lines[i].strip() for i in heads]}")

    values: dict = {}
    log: list = []
    for h in heads:
        name = COND_HEAD.match(lines[h].strip()).group(1)
        end = _block_end(lines, h, heads)
        bullets = parse_condition(name, lines, h, end)
        if not bullets:
            raise ValueError(f"{name}: parsed to no bullets")
        values[name] = {
            "conditionName": name,
            "conditionDescription": description(bullets),
        }
        log.append(f"{name}: {len(bullets)} effect bullet(s)")

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"license": {"license": LICENSE_PARAGRAPHS},
                   "values": dict(sorted(values.items()))},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump({"condition_count": len(values),
                   "note": "names are the 2024 source's 15 conditions "
                           "(adds Unconscious vs the 2010s 14); "
                           "descriptions are the 2024 effect bullets "
                           "(reworded vs the 2010s prose)",
                   "log": log},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {len(values)} conditions to {OUT_JSON}")
    print(f"Log ({len(log)}) -> {OUT_REPORT}")


if __name__ == "__main__":
    main()
