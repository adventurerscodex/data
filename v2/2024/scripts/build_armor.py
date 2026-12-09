"""
Build 2024/data/armor.json (v2-format) from the flat 2024 SRD PDF text
extraction (SRD_CC_v5.2.1.pdf.txt), the "Armor" table.

The v2-format reference (data/v2/SRD/armor.json) is a
{"license","values"} envelope mapping 13 armor names to
{armorClass, currencyDenomination, description, name, price, stealth,
strMin, type, weight}. The 2024 SRD has the same 13 entries as the 2010s
file; the numbers are still parsed from the 2024 table (values in this
project always come from the 2024 source), and the source shape is a flat
table row, not prose.

Source rows: one line per entry under a category heading
("Light Armor (1 Minute to Don or Doff)" etc.), columns "name, AC (+ Dex
modifier (max 2)?), Strength, Stealth, Weight, Cost". The Shield is its
own group with AC "+2".

KEY DECISION, DOCUMENTED (do not "fix" by inventing text): the 2010s
records carry per-armor flavor prose in `description` ("This armor
consists of a fitted metal chest piece ..."), but the 2024 SRD dropped
that prose -- the 2024 armor section is the table and NOTHING else
(verified: no 2010s flavor sentence occurs anywhere in the flat text).
Per the no-fabrication rule, `description` holds only the AC line
derivable from the 2024 table ("AC: N + Dex modifier (max 2)." for
light/medium, "AC: N." for heavy, "AC: +2." for Shield). The 2010s flavor
is not copied over (it is 2014 wording the 2024 SRD removed). Logged in
the build report.

Conventions:
  * v2 key/name: the 2024 table name minus " Armor", first word cap,
    rest lower ("Padded Armor" -> "Padded", "Half Plate Armor" ->
    "Half plate") -- exactly the 2010s key style.
  * em dash "—" in Strength / Stealth -> strMin "" / stealth "Normal".
  * price is a float (Plate 1,500 -> 1500.0), weight a float.

Emit data/armor.json + data/armor.build-report.json.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from build_spells import LICENSE_PARAGRAPHS  # same SRD 5.2.1 CC-BY text

HERE = Path(__file__).resolve().parent
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"
OUT_JSON = HERE.parent / "data" / "armor.json"
OUT_REPORT = HERE.parent / "data" / "armor.build-report.json"

SRC_START, SRC_END = 8398, 8418      # "Armor" heading .. "Tools" heading

ROW_RE = re.compile(
    r"^(?P<name>.*? )(?P<ac>1[1-8]|\+2)(?P<acmod> \+ Dex modifier(?: \(max 2\))?)?"
    r" (?P<str>—|Str \d+) (?P<stealth>—|Disadvantage) "
    r"(?P<w>\d+(?:/\d+)?) lb\. (?P<cost>\d[\d,]*) GP$")
TYPE_RE = re.compile(r"^(Light|Medium|Heavy) Armor \(")


def v2name(raw: str) -> str:
    base = re.sub(r"\s+Armor$", "", raw.strip())
    words = base.split(" ")
    return " ".join([words[0]] + [w.lower() for w in words[1:]])


def main() -> None:
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    values: dict = {}
    log: list = []
    cur_type = None
    for raw in lines[SRC_START:SRC_END]:
        line = re.sub(r"System Reference[\s\S]*$", "", raw).rstrip().strip()
        if not line or re.fullmatch(r"\d{1,3}", line):
            continue
        tm = TYPE_RE.match(line)
        if tm:
            cur_type = tm.group(1)
            continue
        if line.startswith("Shield ("):
            cur_type = "Shield"
            continue
        m = ROW_RE.match(line)
        if m is None:
            if cur_type is None:
                continue                     # the "Armor" section heading itself
            raise ValueError(f"unparsed armor table line: {line!r}")
        d = m.groupdict()
        name = v2name(d["name"])
        ac = 2 if d["ac"] == "+2" else int(d["ac"])
        acmod = (d["acmod"] or "").strip()
        # the documented description decision: 2024 source has only the
        # table -> description is exactly the AC line, no 2010s flavor
        desc = f"AC: {ac}" + (f" {acmod}" if acmod else "") + "."
        values[name] = {
            "armorClass": ac,
            "currencyDenomination": "GP",
            "description": desc,
            "name": name,
            "price": float(d["cost"].replace(",", "")),
            "stealth": "Normal" if d["stealth"] == "—" else d["stealth"],
            "strMin": "" if d["str"] == "—" else d["str"],
            "type": cur_type,
            "weight": float(d["w"]),
        }
        log.append(f"{name}: source row {line!r} -> desc {desc!r}")

    if Counter(v["type"] for v in values.values()) != Counter(
            {"Light": 3, "Medium": 5, "Heavy": 4, "Shield": 1}):
        raise ValueError(
            f"unexpected type mix: {Counter(v['type'] for v in values.values())}")

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"license": {"license": LICENSE_PARAGRAPHS},
                   "values": dict(sorted(values.items()))},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump({"armor_count": len(values),
                   "description_decision":
                       "2024 armor section is a data table with no per-armor "
                       "prose (the 2010s flavor sentences do not occur "
                       "anywhere in the 2024 flat text). Per the "
                       "no-fabrication rule, description holds only the "
                       "AC line derivable from the 2024 table; the 2010s "
                       "flavor prose is NOT copied.",
                   "log": log},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {len(values)} armors to {OUT_JSON}")
    print(f"Log ({len(log)}) -> {OUT_REPORT}")


if __name__ == "__main__":
    main()
