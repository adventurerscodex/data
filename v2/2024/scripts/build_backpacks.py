"""
Build 2024/data/backpacks.json (v2-format) from the flat 2024 SRD PDF
text extraction (SRD_CC_v5.2.1.pdf.txt).

The v2-format reference (data/v2/SRD/backpacks.json) is a *values-only*
envelope (NO "license" key, unlike the other categories):
    {"values": {"Burglar's Pack": [{"count": 1, "name": "Backpack"}, ...], ...}}

The 2024 SRD writes each of the seven packs as *prose* ("A Burglar's Pack
contains the following items: Backpack, Ball Bearings, Bell, 10 Candles,
...") rather than a structured list, and the 2024 pack contents differ
from the 2010s data (2024 Burglar's has 10 Candles + 7 Oil and no
String/Hammer/Piton). So, as with monsters/spells/languages/tools, the
count+name pairs come from the 2024 source prose, not the legacy file.

Pipeline:
  1. Locate the seven "…'s Pack (NN GP)" entries scattered (alphabetically,
     interleaved with single items) through the Adventuring Gear section.
  2. Cut each pack's prose at the next item-entry heading ("Name (NN GP)"
     or "Name (Varies)") or the next pack heading.
  3. Rejoin flat line-wrap hyphens (both "word-\\nword" and "word -
     \\nword" forms appear), strip the "contains the following items:"
     intro, and parse the comma list.
  4. For each token, derive (count, name): "10 Candles" -> (10, "Candle")
     (singularized for count > 1), "7 flasks of Oil" -> (7, "Oil") (the
     "of" form is already canonical, not singularized), a count-1 token is
     kept as printed ("Ball Bearings" stays plural). Names are v2-cased
     (first word capitalized, rest lower -- matching the v2 file's style).
     The Oxford-comma trailing "and X" is normalized to "X".
  5. Emit data/backpacks.json (values-only) plus a decision report.

Pack order follows the 2024 print (alphabetical) order of the section.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"
OUT_JSON = HERE.parent / "data" / "backpacks.json"
OUT_REPORT = HERE.parent / "data" / "backpacks.build-report.json"

# Seven pack entries live scattered through the Adventuring Gear section.
# The span brackets the first (Burglar's) and the last (Scholar's); the
# test oracle re-verifies the pack count from this span on every run.
SRC_PACK_START, SRC_PACK_END = 8760, 9090

PACK_RE = re.compile(r"^([A-Z][A-Za-z’ ]+)’s Pack \(\d+ GP\)$")
ITEM_HEAD_RE = re.compile(r".+ \((?:\d+\s*(?:GP|SP|CP)|Varies)\)$")


def v2case(name: str) -> str:
    words = name.split(" ")
    return " ".join(
        (w[0].upper() + w[1:].lower()) if i == 0 and w else w.lower()
        for i, w in enumerate(words)
    )


def _singularize(name: str) -> str:
    words = name.split(" ")
    w = words[-1]
    if w.endswith("es") and w[:-2].endswith(("ch", "sh", "ss", "x", "z")) \
            and len(w) > 3:
        words[-1] = w[:-2]
    elif w.endswith("s") and not w.endswith("ss") and len(w) > 2 and w != "s":
        words[-1] = w[:-1]
    return " ".join(words)


def _parse_token(tok: str):
    tok = tok.strip()
    m = re.match(r"^(\d+)\s+(.+)$", tok)
    if m:
        n = int(m.group(1))
        rest = m.group(2)
        if " of " in rest:                       # "7 flasks of Oil" -> "Oil"
            return n, v2case(rest.split(" of ", 1)[1].strip())
        if n > 1:
            rest = _singularize(rest)
        return n, v2case(rest)
    return 1, v2case(tok)


def _join_wraps(chunk: list) -> str:
    out = []
    for raw in chunk:
        s = raw.strip()
        if not s or re.fullmatch(r"System Reference Document 5\.2\.1", s) \
                or re.fullmatch(r"\d{1,3}", s):
            continue
        if out and out[-1][-1] == "-":
            out[-1] = out[-1][:-1].rstrip() + s   # fuse a wrapped word
            continue
        if out:
            out.append(" ")
        out.append(s)
    return "".join(out)


def main() -> None:
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    region = range(SRC_PACK_START, SRC_PACK_END)
    heads = [i for i in region if PACK_RE.match(lines[i].strip())]
    if len(heads) != 7:
        raise ValueError(
            f"expected 7 packs, found {len(heads)}: "
            f"{[lines[i].strip() for i in heads]}")

    values: dict = {}
    log: list = []
    for h in heads:
        pack = re.sub(r"\s+", " ", PACK_RE.match(lines[h].strip())
                      .group(1) + "’s Pack")
        block = [lines[h]]
        i = h + 1
        while i < SRC_PACK_END:
            l2 = lines[i].strip()
            if not l2:
                i += 1
                continue
            if PACK_RE.match(l2) or (ITEM_HEAD_RE.match(l2)
                                     and l2[0].isupper()):
                break
            block.append(l2)
            i += 1
        text = _join_wraps(block)
        if "System Reference" in text:
            raise ValueError(f"running header leaked into {pack}: {text!r}")
        m = re.search(r"contains the following items:\s*(.*)", text)
        if not m:
            raise ValueError(f"{pack}: no 'contains' intro: {text!r}")
        body = m.group(1).strip().rstrip(".")
        items = []
        for tok in [t for t in body.replace(" and,", ",").split(",")
                    if t.strip()]:
            tok = re.sub(r"^and\s+", "", tok.strip(), flags=re.IGNORECASE)
            c, nm = _parse_token(tok)
            items.append({"count": c, "name": nm})
            log.append(f"{pack}: {nm} x{c}")
        values[pack] = items

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"values": values}, f, indent=2, ensure_ascii=False)
        f.write("\n")
    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump({"pack_count": len(values),
                   "total_items": sum(len(v) for v in values.values()),
                   "note": "values-only envelope (no license key) to match "
                           "the v2 reference; contents from 2024 source "
                           "prose (differ from the 2010s file)",
                   "log": log},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {len(values)} packs "
          f"({sum(len(v) for v in values.values())} items) to {OUT_JSON}")
    print(f"Item log ({len(log)}) -> {OUT_REPORT}")


if __name__ == "__main__":
    main()
