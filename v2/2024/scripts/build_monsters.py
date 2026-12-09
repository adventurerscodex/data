"""
Build 2024/data/monsters.json (v2-format) from the flat 2024 SRD PDF
text extraction (SRD_CC_v5.2.1.pdf.txt), the "Monsters A-Z" section.

Pipeline:
  1. Split the section into stat blocks: a Title-case name line followed
     by a size/type/alignment line, each block ending at the next one.
  2. Parse the fixed header fields (AC + Initiative / HP / Speed /
     MOD SAVE ability grid / Skills / Senses / Languages / Immunities /
     Resistances / Vulnerabilities / Gear / CR) and the free-form
     trait & action prose that follows the CR line.
  3. Clean the prose with a *conservative* pass: kill the running
     header + page numbers, re-space punctuation, rejoin the verified
     SHORT_GLUE word pairs. It deliberately does NOT run the segmenter's
     dictionary word-splitting on the prose: monster text is full of
     lore words (kraken, erinyes, necrotic, pseudopod) that the DP
     would mangle ("erinyes" -> "erin yes"). Rare unsplit fusions are
     logged instead, per the segmenter's own fail-loud policy.
  4. Emit data/monsters.json with the same {"license","values"}
     envelope and per-record key set as v2/SRD/monsters.json, plus
     data/monsters.build-report.json documenting non-trivial decisions.

The 2024 SRD intentionally re-rolled many monster statistics, so values
come from the 2024 source only; the legacy files define the schema,
not the data.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from build_spells import LICENSE_PARAGRAPHS  # same SRD 5.2.1 CC-BY text
from segmenter import SHORT_GLUE, fix_punctuation_spacing, fix_glued_words

HERE = Path(__file__).resolve().parent
PDF_TXT = HERE.parent / "SRD_CC_v5.2.1.pdf.txt"
OUT_JSON = HERE.parent / "data" / "monsters.json"
OUT_REPORT = HERE.parent / "data" / "monsters.build-report.json"

# "Monsters A-Z" section of the flat extraction: heading line .. end of
# the final (Wolf) stat block. Pinned by inspection; the test suite
# re-verifies the block count from this same span on every run.
SRC_START, SRC_END = 25358, 35322

ABILITY_ORDER = ["Str", "Dex", "Con", "Int", "Wis", "Cha"]
ABILITY_NAME = {"Str": "strength", "Dex": "dexterity", "Con": "constitution",
                "Int": "intelligence", "Wis": "wisdom", "Cha": "charisma"}
DAMAGE_TYPES = {"acid", "bludgeoning", "cold", "fire", "force",
                "lightning", "necrotic", "piercing", "poison", "psychic",
                "radiant", "slashing", "thunder"}
DAMAGE_CANON = {d: d.capitalize() for d in DAMAGE_TYPES}
SIZE_LINE = re.compile(
    r"^(Tiny|Small|Medium|Large|Huge|Gargantuan)"
    r"(?: or [A-Z][a-z]+)? (?P<type>.+?), (?P<align>[A-Z][A-Za-z \-]+)$")
HEADER_RE = re.compile(r"^[A-Z][A-Za-z0-9 /'’\-]*$")
AC_RE = re.compile(r"^AC (\d+)")
HP_RE = re.compile(r"^HP (\d+) \((\d+d\d+)(?: (−|\+|-) (\d+))?\)$")
# CR value is "n" or "n/D"; the XP appears as "XP 700" or "700 XP",
# possibly followed by "or D in lair" and a trailing page number.
CR_RE = re.compile(r"^CR (\d+(?:/\d+)?) \(")
XP_RE = re.compile(r"(?:XP ([\d,]+)|([\d,]+) XP)")
AB_CELL = re.compile(
    r"([sS]tr|[dD]ex|[cC]on|[iI]nt|[wW][iI][sS]|[cC][hH][aA])"
    r"[\s\t]*(\d{1,2})\s*([+−-])\s*(\d+)(?:\s+([+−-])\s*(\d+))?")
AB_KEY = {"str": "Str", "dex": "Dex", "con": "Con", "int": "Int",
          "wis": "Wis", "cha": "Cha"}
# key -> (display label, prefix regex)
FIELD_LABELS = {
    "speed": "Speed",
    "skills": "Skills",
    "senses": "Senses",
    "languages": "Languages",
    "immunities": "Immunities",
    "resistances": "Resistances",
    "vulnerabilities": "Vulnerabilities",
    "gear": "Gear",
}
SECTION_HEADINGS = ("Traits", "Actions", "Bonus Actions", "Reactions",
                    "Legendary Actions")
# Continuation lines that start like an entry but aren't ("Hit: ...",
# "Success: Half damage.").
_ENTRY_STOP = {"Hit", "Failure", "Success"}
ENTRY_START = re.compile(r"^[A-Z][A-Za-z\-]+(?: [A-Z][A-Za-z\-]+)*"
                         r"(?:\s\([^)]*\))?(?=[.:])")

# The 2024 flat extraction interleaves the running header and the page
# footer ("...336\nSystem Reference Document 5.2.1") into wrapped prose.
PAGE_MARK_RE = re.compile(r"\s*\d{3}\s*System Reference Document 5\.2\.1\b")


def is_entry_start(line: str) -> bool:
    if line in SECTION_HEADINGS:
        return True
    if not ENTRY_START.match(line) or ": " in line[:4]:
        return False
    first = line.split()[0].rstrip(".:")
    return first not in _ENTRY_STOP


def _short_glue(text: str) -> str:
    for fused, spaced in SHORT_GLUE.items():
        def repl(m):
            tok = m.group(0)
            out, pos = [], 0
            for word in spaced.split():
                piece = tok[pos:pos + len(word)]
                if piece.isupper():
                    out.append(word.upper())
                elif piece[:1].isupper():
                    out.append(word[0].upper() + word[1:])
                else:
                    out.append(word)
                pos += len(word)
            return " ".join(out)
        text = re.sub(r"\b" + fused + r"\b", repl, text,
                      flags=re.IGNORECASE)
    return text


def clean_prose(text: str, log: list[str]) -> str:
    """Rejoin wrapped lines and make light, verifiable repairs only.

    Line joins: a soft end-of-line hyphen ("Exhaus-\\ntion") is dropped
    and the halves fused (the segmenter's proven, dictionary-checked
    rule for the header-less case); every other wrap becomes a space.
    Paragraph structure is rebuilt from entry/section starts by the
    caller, so the raw line grouping here only needs to be lossless.
    """
    joined: list[str] = []
    lines = text.split("\n")
    fused_next = False
    hyphens = 0
    for i, raw_line in enumerate(lines):
        line = raw_line.strip()
        if not line:
            continue
        if fused_next:
            fused_next = False             # fuse directly: no separator
        elif joined:
            joined.append(" ")
        joined.append(line)
        # "Soft-\\nnext" line-wrap hyphen: drop it, fuse with the next line
        if line.endswith("-") and i + 1 < len(lines) and lines[i + 1].strip():
            joined[-1] = line[:-1]
            fused_next = True
            hyphens += 1
    text = "".join(joined)
    if hyphens:
        log.append(f"rejoined {hyphens} soft-hyphen line wrap(s)")

    # running header + page number, possibly mid-sentence
    nh = len(PAGE_MARK_RE.findall(text))
    if nh:
        text = PAGE_MARK_RE.sub(" ", text)
        log.append(f"removed {nh} running header/page marker(s)")
    # a bare page number fused onto prose at the end of a field, e.g.
    # "...condition.336", "...condition 336" or "...Clairvoyance353".
    # The Monsters A-Z section occupies printed pages 254-361, so a
    # trailing 3-digit number glued to punctuation, a word, or the end
    # of a paragraph in that range is always the footer, never a game
    # value.
    m = re.search(r"(\d{3})\s*$", text)
    if m and 250 <= int(m.group(1)) <= 370:
        text = text[:m.start(1)].rstrip()
        log.append(f"dropped trailing page number {m.group(1)!r}")

    text = fix_punctuation_spacing(text)
    text = _short_glue(text)
    text = re.sub(r"\s{2,}", " ", text).strip()
    return text


def clean_field(raw: str, log: list[str]) -> str:
    return clean_prose(raw, log)


def _ft_unit(text: str) -> str:
    """v2 unit convention: normalize to 30 Ft. style (Ft capitalized),
    including ft. followed by punctuation (",", ";")."""
    return re.sub(r"\bft\.", "Ft.", text)


@dataclass
class Monster:
    name: str
    size: str
    type: str
    alignment: str
    armor_class: int
    initiative: str
    hit_points: str
    max_hit_points: int
    speed: str
    abilities: dict
    saving_throws: list
    skills: str
    senses: str
    languages: str
    challenge: str
    experience: int
    damage_immunities: str
    condition_immunities: str
    damage_resistances: str
    damage_vulnerabilities: str
    gear: str
    description: str
    notes: list = field(default_factory=list)


def find_blocks(section: list[str]) -> list[tuple[int, int]]:
    starts = [
        n for n in range(len(section) - 1)
        if HEADER_RE.match(section[n].strip())
        and SIZE_LINE.match(section[n + 1].strip())
    ]
    return [(s, starts[i + 1] if i + 1 < len(starts) else len(section))
            for i, s in enumerate(starts)]


def _normalize_type(type_raw: str) -> str:
    """'Giant' -> 'Giant'; 'Swarm of Tiny Beasts' -> 'Swarm Of Tiny Beasts'
    (legacy convention); drop parenthetical role/variant tags."""
    if type_raw.startswith("Swarm"):
        return type_raw.title()
    return re.match(r"^[A-Za-z]+", type_raw).group(0)


def parse_block(name: str, lines: list[str]) -> Monster:
    log: list[str] = []
    size_m = SIZE_LINE.match(lines[1].strip())
    type_raw = size_m.group("type")
    alignment = size_m.group("align").strip()

    abilities: dict = {}
    saves: dict = {}
    fields: dict[str, str] = {}
    ac = initiative = None
    hp = None
    cr_str = xp = None

    i, n = 2, len(lines)
    label = None          # current header field, for continuation lines
    cr_index = None
    while i < n:
        t = lines[i].strip()
        if not t:
            i += 1
            continue
        m = AC_RE.match(t)
        if m:
            ac = int(m.group(1))
            im = re.search(r"Initiative\s*([+-]\d+ \(\d+\))", t[m.end():])
            initiative = im.group(1) if im else t[m.end():].strip()
            i += 1
            continue
        m = HP_RE.match(t)
        if m:
            hp = m
            i += 1
            continue
        m = CR_RE.match(t)
        if m:
            cr_str = m.group(1)
            xpm = XP_RE.search(t[m.end():])
            if xpm:
                xp = int((xpm.group(1) or xpm.group(2)).replace(",",""))
            cr_index = i + 1
            break
        if t.startswith("MOD SAVE"):
            for nxt in lines[i + 1:i + 3]:
                for c in AB_CELL.finditer(nxt):
                    key = AB_KEY[c.group(1).lower()]
                    sign = -1 if c.group(3) == "−" else 1
                    modifier = sign * int(c.group(4))
                    abilities.setdefault(key, int(c.group(2)))
                    if c.group(5) is not None:
                        ssign = -1 if c.group(5) == "−" else 1
                        save = ssign * int(c.group(6))
                        if save != modifier:
                            saves.setdefault(key, save)
            i += 3
            continue
        fl = next((k for k in FIELD_LABELS
                   if FIELD_LABELS[k] in t and
                   t.startswith(FIELD_LABELS[k])), None)
        if fl:
            label = fl
            fields[fl] = t[len(FIELD_LABELS[fl]):].strip()
            i += 1
            continue
        if label:
            fields[label] += "\n" + t
        i += 1

    if ac is None or hp is None or cr_str is None or cr_index is None \
            or len(abilities) != 6:
        raise ValueError(
            f"{name}: incomplete block (ac={ac}, hp={hp is not None}, "
            f"cr={cr_str!r}, abilities={sorted(abilities)})")

    def cf(key: str) -> str:
        return clean_prose(fields[key], log) if key in fields else ""

    languages = cf("languages")
    if re.fullmatch(r"[Nn]one", languages):
        languages = ""
    senses = _ft_unit(cf("senses"))

    imm = fields.get("immunities", "")
    if ";" in imm:
        dmg_seg, con_seg = imm.split(";", 1)
        dmg = [p.strip() for p in dmg_seg.split(",") if p.strip()]
        con = [p.strip() for p in con_seg.split(",") if p.strip()]
    else:
        dmg, con = [], []
        for p in imm.split(","):
            p = p.strip()
            if p:
                (dmg if p.lower() in DAMAGE_TYPES else con).append(p)
    damage_immunities = ", ".join(DAMAGE_CANON.get(d.lower(), d) for d in dmg)
    condition_immunities = ", ".join(con)

    hp_str = f"{hp.group(1)} ({hp.group(2)}"
    if hp.group(4):
        hp_str += f" - {hp.group(4)}" if hp.group(3) == "−" else f" + {hp.group(4)}"
    hp_str += ")"

    # ---- description: the prose after the CR line --------------------
    # Rebuild the legacy paragraph shape: the "Traits" section emits bare
    # one-trait paragraphs (no heading line in v1); Actions / Bonus
    # Actions / Reactions / Legendary Actions emit their heading as a
    # standalone line, then one paragraph per entry.
    desc_lines = list(lines[cr_index:])
    # The flat extraction drops a floating label as its own line at the
    # tail of each block: the next monster's name ("Azer", or "Minotaur
    # of Baphomet"), a family label ("Goblins", "Red Dragons"), the
    # running header, and/or a page number. A real description line
    # always ends in sentence punctuation (.",:;") or a digit; a label
    # is a short run of proper-noun words (possibly with a lowercase
    # connector like "of"/"and") and none of those, so drop labels from
    # the tail before joining.
    _CONNECTORS = {"of", "and", "the"}
    def _is_label(s: str) -> bool:
        words = s.split()
        if not (1 <= len(words) <= 5):
            return False
        if re.search(r"[.,:;]|\d", s):
            return False
        return all(
            re.fullmatch(r"[A-Z][A-Za-z\-’']+", w) or w in _CONNECTORS
            for w in words)
    def _is_trailing_junk(s: str) -> bool:
        if not s:
            return True
        if re.fullmatch(r"System Reference Document 5\.2\.1", s):
            return True
        if re.fullmatch(r"\d{1,3}", s):
            return True
        return _is_label(s)
    while len(desc_lines) and _is_trailing_junk(desc_lines[-1].strip()):
        desc_lines.pop()
    parts: list[str] = []           # finished blocks (headings & paras)
    cur: list[str] = []
    for raw_line in desc_lines:
        s = raw_line.strip()
        if not s:
            continue
        # running header is its own line right after a page break
        if re.fullmatch(r"System Reference Document 5\.2\.1", s):
            continue
        # a bare page number on its own line (or fused: ").349")
        if re.fullmatch(r"\d{1,3}", s):
            continue
        s = re.sub(r"\d{3}$", "", s) if re.search(r"[\.\)]\d{3}$", s) else s
        if s in SECTION_HEADINGS:
            if cur:
                parts.append("\n".join(cur))
                cur = []
            if s != "Traits":
                parts.append(s)     # legacy shape: bare heading lines
            continue
        if s and is_entry_start(s) and cur:
            parts.append("\n".join(cur))
            cur = []
        cur.append(s)
    if cur:
        parts.append("\n".join(cur))
    description = "\n\n".join(
        clean_prose(p, log) for p in parts).strip()

    return Monster(
        name=name,
        size=size_m.group(1),
        type=_normalize_type(type_raw),
        alignment=alignment,
        armor_class=ac,
        initiative=initiative or "",
        hit_points=hp_str,
        max_hit_points=int(hp.group(1)),
        speed=_ft_unit(cf("speed")),
        abilities=abilities,
        saving_throws=[(k, saves[k]) for k in ABILITY_ORDER if k in saves],
        skills=cf("skills"),
        senses=senses,
        languages=languages,
        challenge=cr_str,
        experience=xp or 0,
        damage_immunities=damage_immunities,
        condition_immunities=condition_immunities,
        damage_resistances=cf("resistances"),
        damage_vulnerabilities=cf("vulnerabilities"),
        gear=cf("gear"),
        description=description,
        notes=log,
    )


def monster_to_json(mo: Monster) -> dict:
    saves = ", ".join(f"{k} {'+' if v >= 0 else '-'}{abs(v)}"
                      for k, v in mo.saving_throws)
    desc = mo.description
    if mo.gear:
        desc = f"Gear. {re.sub(r'\\.?$', '', mo.gear)}\n\n{desc}"
    return {
        "abilityScores": [{"name": ABILITY_NAME[k], "value": mo.abilities[k]}
                          for k in ABILITY_ORDER],
        "alignment": mo.alignment,
        "armorClass": mo.armor_class,
        "challenge": mo.challenge,
        "conditionImmunities": mo.condition_immunities,
        "damageImmunities": mo.damage_immunities,
        "damageResistances": mo.damage_resistances,
        "damageVulnerabilities": mo.damage_vulnerabilities,
        "description": desc.rstrip(),
        "experience": mo.experience,
        "hitPoints": mo.hit_points,
        "languages": mo.languages,
        "maxHitPoints": mo.max_hit_points,
        "name": mo.name,
        "savingThrows": saves,
        "senses": mo.senses,
        "size": mo.size,
        "skills": mo.skills,
        "speed": mo.speed,
        "type": mo.type,
    }


def build():
    lines = PDF_TXT.read_text(encoding="utf-8").split("\n")
    section = lines[SRC_START:SRC_END]
    blocks = find_blocks(section)
    values: dict = {}
    report_log: dict = {}
    for start, end in blocks:
        name = section[start].strip()
        if name in values:
            raise ValueError(f"duplicate stat block {name!r}")
        mo = parse_block(name, section[start:end])
        values[name] = monster_to_json(mo)
        if mo.notes:
            report_log[name] = mo.notes

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"license": {"license": LICENSE_PARAGRAPHS},
                   "values": dict(sorted(values.items()))},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        json.dump({"monster_count": len(values),
                   "cleaning_log": report_log},
                  f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {len(values)} monsters to {OUT_JSON}")
    print(f"Cleaning log ({len(report_log)}) -> {OUT_REPORT}")


if __name__ == "__main__":
    build()
