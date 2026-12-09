"""
Build 2024/data/traps.json (v2-format) from the flat 2024 SRD PDF text
extraction (SRD_CC_v5.2.1.pdf.txt), the "Example Traps" section
(lines 19411..19688 -- before "Combat Encounters").

The v2-format reference (data/v2/SRD/traps.json) is a
{"license","values"} envelope mapping each trap name to 12 fields:
{activeElements, constantElements, countermeasure, description,
 dynamicElements, effect, initiative, isActive, level, name, threat,
trigger}. The 2010s file used only name + isActive (False) + description;
the other 9 fields were all "".

The 2024 SRD restructured traps with explicit metadata per entry:

    <Name>
    <Deadly|Nuisance> Trap (Levels N–M)     # may wrap 2 lines; Rolling
                                            # Stone: "Deadly ... or
                                            # Nuisance Trap (Levels 17–20)"
    Trigger:  ...                           # may wrap over lower-case lines
    Duration: ...                           # may wrap over lower-case lines
    <prose; leading-space lines = labeled sub-paragraphs
     (Detect and Disarm. / Escape. / Destroy the Stone. ...)>
    [At Higher Levels: "Levels ..." header + "N–M ..." rows, rows may
     wrap and may end in a fused running header]

KEY DOCUMENTED FIELD MAPPING (source is richer than the 2010s file ever
populated; every fill is verbatim 2024 text, nothing invented):
  * threat  <- severity word(s) from the "(Deadly|Nuisance) Trap" line:
    "Deadly" / "Nuisance" / "Deadly or Nuisance" (Rolling Stone is
    both). This is NEW data the 2010s file left empty.
  * level   <- level range(s), en-dash kept, " or "-joined: "1–4",
    "11–16 or 17–20" (Rolling Stone). NEW.
  * trigger <- "Trigger:" line, label dropped, wraps fused. NEW.
  * description <- "Trigger: <t>\n\nDuration: <d>\n\n<entry body>" where
    the body is the full 2024 prose: main paragraph, each
    leading-space sub-paragraph (Detect and Disarm. etc.) as its own
    "\\n\\n"-paragraph, and the At-Higher-Levels scaling table as one
    "header\\nrow\\nrow..." block. Strictly richer than the 2010s
    freeform descriptions; 2024 wording throughout.
  * isActive <- False (same convention: inert until triggered).
  * activeElements, constantElements, countermeasure, dynamicElements,
    effect, initiative <- "" (no 2024 source for them, as in the 2010s
    file; documented, not fabricated).

ROSTER DELTA vs the 2010s file (11 -> 8): 2 verbatim (Collapsing Roof,
Falling Net) + 6 renamed + 3 dropped. 2024 renames: Fire-Breathing
Statue -> Fire-Casting Statue, Pit (Hidden) -> Hidden Pit, Pit (Spiked)
-> Spiked Pit, Poison Darts -> Poisoned Darts, Poison Needle -> Poisoned
Needle, Rolling Sphere -> Rolling Stone. Dropped: Pit (Locking), Pit
(Simple), Sphere of Annihilation. Names keep Source Title Case (as the
2010s file did).

Cleaning: right-side running headers fused onto lines are stripped by
`System Reference` (the Spiked Pit table row fuses "...System Reference
Document 5.2.1" + page number after it); trailing soft-hyphen wraps are
fused; bare page-number lines dropped. Trap entries keep their names.

Emit data/traps.json + data/traps.build-report.json.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from build_spells import LICENSE_PARAGRAPHS  # same SRD 5.2.1 CC-BY text

HERE = Path(__file__).resolve().parent
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"
OUT_JSON = HERE.parent / "data" / "traps.json"
OUT_REPORT = HERE.parent / "data" / "traps.build-report.json"

SRC_START, SRC_END = 19411, 19689    # "Example Traps" .. "Combat Encounters"

NAME_LINE = re.compile(r"^[A-Z][A-Za-z’’,\- ]+$")
SEV_LINE = re.compile(r"^(Deadly|Nuisance) Trap \(Levels")
LEVELS = re.compile(r"(\d+–\d+)")
SEVWORD = re.compile(r"\b(Deadly|Nuisance) Trap\b")
TABLE_ROW = re.compile(r"^\d+–\d+")


def _clean(s: str) -> str:
    return re.sub(r"System Reference[\s\S]*$", "", s).rstrip()


def _fuse_para(lines: list) -> str:
    out: list = []
    for ln in lines:
        ln = ln.rstrip()
        if not ln:
            continue
        if out and out[-1].endswith("-"):
            out[-1] = out[-1][:-1].rstrip() + ln
        elif out:
            out[-1] = out[-1] + " " + ln
        else:
            out.append(ln)
    return re.sub(r"\s{2,}", " ", " ".join(out)).strip()


def _read_labeled(lines: list, i: int) -> tuple:
    text = re.sub(r"^(Trigger|Duration):\s*", "", lines[i].strip())
    i += 1
    while i < len(lines):
        s = lines[i].strip()
        if not s or re.fullmatch(r"\d{1,3}", s):
            break
        if s.startswith("Trigger:") or s.startswith("Duration:") \
                or SEV_LINE.match(s):
            break
        if s and s[0].islower():
            text = text.rstrip() + " " + s
            i += 1
            continue
        break
    return re.sub(r"\s{2,}", " ", text).strip(), i


def _assemble_body_raw(raw_parts: list) -> list:
    paragraphs: list = []
    cur: list = []
    table: list = []
    in_table = False

    def flush():
        if cur:
            paragraphs.append(_fuse_para(cur))
            cur.clear()

    def flush_table():
        nonlocal in_table
        if in_table:
            paragraphs.append("\n".join(table))
            table.clear()
            in_table = False

    for s in raw_parts:
        t = s.strip()
        if not t or re.fullmatch(r"\d{1,3}", t):
            continue
        if t.startswith("Levels "):
            flush()
            in_table = True
            table = [re.sub(r"\s{2,}", " ", t)]
            continue
        if in_table:
            if TABLE_ROW.match(t):
                table.append(re.sub(r"\s{2,}", " ", t))
            else:
                last = table[-1]
                if last.endswith("-"):
                    last = last[:-1].rstrip()
                table[-1] = re.sub(r"\s{2,}", " ", last + " " + t).strip()
            continue
        if s.startswith(" "):
            flush()
            cur = [s[1:]]
        elif cur:
            cur.append(t)
        else:
            cur = [t]
    flush()
    flush_table()
    return paragraphs


def parse_traps() -> dict:
    lines = [_clean(l) for l in
             Path(PDF_TXT).read_text(encoding="utf-8").split("\n")[
                 SRC_START:SRC_END]]
    starts = [i for i in range(len(lines) - 1)
              if NAME_LINE.match(lines[i].strip())
              and SEV_LINE.match(lines[i + 1].strip())]
    if len(starts) != 8:
        raise ValueError(
            f"expected 8 traps, found {len(starts)}: "
            f"{[lines[i].strip() for i in starts]}")

    out: dict = {}
    for k, st in enumerate(starts):
        name = lines[st].strip()
        end = starts[k + 1] if k + 1 < len(starts) else len(lines)

        sev = lines[st + 1].strip()
        j = st + 2
        while not sev.endswith(")") and j < end:
            sev = sev + " " + lines[j].strip()
            j += 1
        threat = " or ".join(SEVWORD.findall(sev))
        level = " or ".join(LEVELS.findall(sev))

        ti = next(i for i in range(j, end)
                  if lines[i].strip().startswith("Trigger:"))
        trigger, j = _read_labeled(lines, ti)

        di = next(i for i in range(j, end)
                  if lines[i].strip().startswith("Duration:"))
        duration, j = _read_labeled(lines, di)

        body_raw = []
        for ln in lines[j:end]:
            s = ln.rstrip()
            if not s.strip() or re.fullmatch(r"\d{1,3}", s.strip()):
                continue
            t = s.strip()
            if t.startswith("Trigger:") or t.startswith("Duration:"):
                continue
            body_raw.append(s)
        body = _assemble_body_raw(body_raw)

        out[name] = {
            "name": name,
            "isActive": False,
            "threat": threat,
            "level": level,
            "trigger": trigger,
            "description": "\n\n".join(
                [f"Trigger: {trigger}", f"Duration: {duration}", *body]),
        }
    return out


def main() -> None:
    parsed = parse_traps()
    values: dict = {}
    log: list = []
    for name in sorted(parsed):
        p = parsed[name]
        values[name] = {
            "activeElements": "",
            "constantElements": "",
            "countermeasure": "",
            "description": p["description"],
            "dynamicElements": "",
            "effect": "",
            "initiative": "",
            "isActive": False,
            "level": p["level"],
            "name": name,
            "threat": p["threat"],
            "trigger": p["trigger"],
        }
        log.append(f"{name}: threat={p['threat']!r} level={p['level']!r} "
                   f"trigger={p['trigger']!r}")

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"license": {"license": LICENSE_PARAGRAPHS},
                   "values": values},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump({
            "trap_count": len(values),
            "field_mapping":
                "2024 restructured traps with explicit metadata; NEW "
                "verbatim fills: threat <- '(Deadly|Nuisance) Trap' "
                "severity word(s) (Rolling Stone: 'Deadly or Nuisance'); "
                "level <- level range(s) (en-dash kept, ' or '-joined); "
                "trigger <- 'Trigger:' line (label dropped, wraps "
                "fused). description = 'Trigger: ...' + 'Duration: ...' "
                "+ full 2024 entry body (prose, leading-space sub-"
                "paragraphs, At-Higher-Levels scaling table as "
                "header\\nrow\\n... block) -- strictly richer than the "
                "2010s freeform descriptions, 2024 wording. isActive "
                "stays False; activeElements/constantElements/"
                "countermeasure/dynamicElements/effect/initiative stay "
                "'\"\"' (no 2024 data, as in the 2010s file).",
            "roster_delta_vs_2010s":
                "11 (2010s) -> 8 (2024): 2 verbatim (Collapsing Roof, "
                "Falling Net); renamed: Fire-Breathing Statue -> "
                "Fire-Casting Statue, Pit (Hidden) -> Hidden Pit, "
                "Pit (Spiked) -> Spiked Pit, Poison Darts -> Poisoned "
                "Darts, Poison Needle -> Poisoned Needle, Rolling "
                "Sphere -> Rolling Stone; dropped: Pit (Locking), "
                "Pit (Simple), Sphere of Annihilation (no 2024 "
                "entry).",
            "log": log,
        }, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {len(values)} traps to {OUT_JSON}")
    print(f"Log ({len(log)}) -> {OUT_REPORT}")


if __name__ == "__main__":
    main()
