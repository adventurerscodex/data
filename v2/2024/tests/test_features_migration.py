"""
Completeness tests for the 2024 SRD -> v2-JSON migration of *features*
(2024/data/features.json). The final legacy category (16/16).

SOURCE: the 2024 SRD's 12 class chapters (flat text, 0-based L[]). Each class's
features appear as "Level N: <Name>" rows; the 2024 SRD has NO level-less
nodes of its own -- so the v2 graph is reconstructed around the faithful row
roster (USER DECISION 2026-12-09: "Faithful 2024 rows" + "Reconstruct
faithfully"):

  * one record per "Level N: <Name>" row            -> 232 records
  * one level-less record per 2024 subclass heading block (the 12 example
    subclasses), carrying the tagline + intro prose and the class's
    "<Class> Subclass" chooser row as parent  -> 12 records
  * one level-less record per Metamagic option     -> 10 records (parent:
    Sorcerer Metamagic row)
  * one level-less record per Eldritch Invocation  -> 28 records (parent:
    Warlock Eldritch Invocations row)
  TOTAL 282.

  Roster delta vs the 2010s (apostrophe-folded (class, name) pairs):
  2010s 280 = 160 shared + 120 dropped; 2024 281 = 160 shared + 121 added.
  The 2010s file did not list the non-example subclasses at all (it never
  had "Path of the Totem Warrior"), so most of the delta is: 2010s
  chooser-named rows whose names changed (Primal Path -> Barbarian
  Subclass, Draconic Bloodline -> Draconic Sorcery, ...), die-tiered rows
  (Bardic Inspiration d6/d8/d12, Brutal Critical 1-3 dice, ...), and the
  per-patron invocation sets.

v2 shape (per record, the ONLY list-valued and ONLY id-carrying category):
  {"characterClass", "choices", "description", "displayName", "id",
   "level", "name", "parents"}
  level: int for rows, "" for nodes/options
  displayName: "<Name> (<Class>, Lvl. N)" / "<Name> (<Class>)"
  id: uuid5(NAMESPACE_URL, "adventurers-codex/srd-2024/features/<Class>/<lvl|node>/<name>")
  parents: subclass feature rows -> [subclass node id]; node -> [chooser
  row id]; options -> [owner row id]; everything else -> []

GRAPH PINS (2010s conventions, verified against 2010s features.json):
  choose rows (ch=1): the 12 "<Class> Subclass" rows, 3 Fighting Style rows,
  Additional Fighting Style (Fighter L7), Eldritch Invocations (Warlock L1),
  + "gain one of the following" rows: Blessed Strikes (Cleric L7), Elemental
  Fury (Druid L7), Hunter's Prey (Ranger L3), Defensive Tactics (Ranger L7)
  Metamagic (Sorcerer L2): ch=2
  node "Draconic Sorcery" (2010s Draconic Bloodline was ch=1): ch=1
  ALL other records ch=0 -- in particular the ASI/Epic Boon rows
  ("or another feat of your choice") are 0, matching the 2010s.

STRUCTURAL HAZARDS (pinned 0-based; counts re-verified every run):
  1. Each class's "<Class> Features" table sits mid-body inside an early
     feature (FEATURE_TABLES, 12 ranges hdr..last-row-line; the following
     bare page-digit line is skipped). Renderer: one row per source line.
  2. Eight in-body tables (INLINE_TABLES): Beast Shapes, the four
     Circle-of-the-Land tables, Nature's Ward (incl. its duplicated
     "Land Type Resistance" header line -- kept verbatim, it is real
     source), Life Domain Spells, Creating Spell Slots, Draconic Spells,
     Oath of Devotion Spells, Fiend Spells.
  3. Each of the 8 caster classes has a "<Class> Spell List" section
     (table only) sitting inside its LAST core feature's body span
     (SPELL_LISTS). The list spells already exist in the spells migration;
     their class affiliation is NOT a field there, so these sections are
     excluded from feature descriptions (documented decision).
  4. Option sections: "Metamagic Options" (L[6120], intro 6121..6123)
     and "Eldritch Invocation Options" (L[6628], intro 6629..6630).
     Section heading + intro lines are meta-prose and are NOT assigned to
     any record; the 38 option entries are records.
  5. Two small-caps heading boxes fused into feature bodies by the flat
     extraction: L[5001] "BrEakinG your oatH" (inside Lay On Hands) and
     L[7094] "ExpandinG and rEplacinG a spEllBook" (inside Wizard
     Spellcasting). The mixed case is a small-caps extraction artifact;
     the builder normalizes each to a plain paragraph ("Breaking Your
     Oath" / "Expanding and Replacing a Spellbook") and keeps the body.
  6. Wrapped soft-hyphen lines ("at -\ntack"), fused running headers
     ("...4System Reference Document 5.2.1") and bare page-number lines
     appear everywhere, including mid-body; the assembler strips/fuses.
  7. The 2010s file contains ONE broken record (Warlock Eldritch
     Invocations Lvl. 15, id == ""). The 2024 build replicates no defect:
     all 282 ids are real uuid5 strings.

RUNNER:  python3 -I 2024/tests/test_features_migration.py
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PDF = ROOT / "SRD_CC_v5.2.1.pdf.txt"
V2_FILE = ROOT / "data" / "features.json"
REPORT = ROOT / "data" / "features.build-report.json"
LEGACY = ROOT.parent / "SRD" / "features.json"
BUILDER = ROOT / "scripts" / "build_features.py"

EXPECTED_KEYS = {"characterClass", "choices", "description", "displayName",
                 "id", "level", "name", "parents"}
CLASSES = ["Barbarian", "Bard", "Cleric", "Druid", "Fighter", "Monk",
           "Paladin", "Ranger", "Rogue", "Sorcerer", "Warlock", "Wizard"]
REGIONS = {"Barbarian": 2787, "Bard": 3059, "Cleric": 3472, "Druid": 3890,
           "Fighter": 4426, "Monk": 4626, "Paladin": 4928, "Ranger": 5311,
           "Rogue": 5637, "Sorcerer": 5896, "Warlock": 6430, "Wizard": 7021}
REGION_END_EXCL = 7541          # L[7540] " 83 " page digit; L[7541] "Character Origins"
ROW_RE = re.compile(r"^Level (\d+): (.+)$")
ID_NS = uuid.NAMESPACE_URL
ID_BASE = "adventurers-codex/srd-2024/features/"

# --------------------------------------------------------------------------
# Pinned row roster: (line, level, name) per class -- 232 rows.
# Class order in the PDF; row order within each class = source order.
# --------------------------------------------------------------------------
ROWS = {
    "Barbarian": [
        (2820, 1, "Rage"), (2885, 1, "Unarmored Defense"), (2890, 1, "Weapon Mastery"),
        (2901, 2, "Danger Sense"), (2906, 2, "Reckless Attack"), (2914, 3, "Barbarian Subclass"),
        (2922, 3, "Primal Knowledge"), (2934, 4, "Ability Score Improvement"),
        (2939, 5, "Extra Attack"), (2942, 5, "Fast Movement"),
        (2945, 7, "Feral Instinct"), (2948, 7, "Instinctive Pounce"), (2951, 9, "Brutal Strike"),
        (2969, 11, "Relentless Rage"), (2979, 13, "Improved Brutal Strike"),
        (2991, 15, "Persistent Rage"), (3001, 17, "Improved Brutal Strike"),
        (3006, 18, "Indomitable Might"), (3010, 19, "Epic Boon"), (3014, 20, "Primal Champion"),
        (3025, 3, "Frenzy"), (3033, 6, "Mindless Rage"), (3038, 10, "Retaliation"),
        (3043, 14, "Intimidating Presence"),
    ],
    "Bard": [
        (3096, 1, "Bardic Inspiration"), (3153, 1, "Spellcasting"),
        (3202, 2, "Expertise"), (3209, 2, "Jack of All Trades"), (3217, 3, "Bard Subclass"),
        (3224, 4, "Ability Score Improvement"), (3229, 5, "Font of Inspiration"),
        (3236, 7, "Countercharm"), (3243, 10, "Magical Secrets"),
        (3254, 18, "Superior Inspiration"), (3258, 19, "Epic Boon"),
        (3262, 20, "Words of Creation"),
        (3440, 3, "Bonus Proficiencies"), (3442, 3, "Cutting Words"),
        (3453, 6, "Magical Discoveries"), (3464, 14, "Peerless Skill"),
    ],
    "Cleric": [
        (3506, 1, "Spellcasting"), (3584, 1, "Divine Order"), (3595, 2, "Channel Divinity"),
        (3635, 3, "Cleric Subclass"), (3642, 4, "Ability Score Improvement"),
        (3647, 5, "Sear Undead"), (3655, 7, "Blessed Strikes"),
        (3666, 10, "Divine Intervention"), (3674, 14, "Improved Blessed Strikes"),
        (3684, 19, "Epic Boon"), (3688, 20, "Greater Divine Intervention"),
        (3846, 3, "Disciple of Life"), (3852, 3, "Life Domain Spells"),
        (3867, 3, "Preserve Life"), (3876, 6, "Blessed Healer"), (3882, 17, "Supreme Healing"),
    ],
    "Druid": [
        (3926, 1, "Spellcasting"), (4010, 1, "Druidic"), (4021, 1, "Primal Order"),
        (4032, 2, "Wild Shape"), (4109, 2, "Wild Companion"), (4116, 3, "Druid Subclass"),
        (4123, 4, "Ability Score Improvement"), (4128, 5, "Wild Resurgence"),
        (4136, 7, "Elemental Fury"), (4147, 15, "Improved Elemental Fury"),
        (4155, 18, "Beast Spells"), (4160, 19, "Epic Boon"), (4164, 20, "Archdruid"),
        (4344, 3, "Circle of the Land Spells"), (4374, 3, "Land’s Aid"),
        (4387, 6, "Natural Recovery"), (4402, 10, "Nature’s Ward"),
        (4414, 14, "Nature’s Sanctuary"),
    ],
    "Fighter": [
        (4464, 1, "Fighting Style"), (4500, 1, "Second Wind"), (4512, 1, "Weapon Mastery"),
        (4522, 2, "Action Surge"), (4530, 2, "Tactical Mind"), (4538, 3, "Fighter Subclass"),
        (4545, 4, "Ability Score Improvement"), (4550, 5, "Extra Attack"),
        (4553, 5, "Tactical Shift"), (4557, 9, "Indomitable"), (4565, 9, "Tactical Master"),
        (4569, 11, "Two Extra Attacks"), (4572, 13, "Studied Attacks"),
        (4578, 19, "Epic Boon"), (4582, 20, "Three Extra Attacks"),
        (4595, 3, "Improved Critical"), (4599, 3, "Remarkable Athlete"),
        (4605, 7, "Additional Fighting Style"), (4607, 10, "Heroic Warrior"),
        (4611, 15, "Superior Critical"), (4615, 18, "Survivor"),
    ],
    "Monk": [
        (4664, 1, "Martial Arts"), (4688, 1, "Unarmored Defense"), (4692, 2, "Monk’s Focus"),
        (4753, 2, "Unarmored Movement"), (4758, 2, "Uncanny Metabolism"),
        (4765, 3, "Deflect Attacks"), (4781, 3, "Monk Subclass"),
        (4788, 4, "Ability Score Improvement"), (4793, 4, "Slow Fall"),
        (4797, 5, "Extra Attack"), (4800, 5, "Stunning Strike"), (4810, 6, "Empowered Strikes"),
        (4814, 7, "Evasion"), (4821, 9, "Acrobatic Movement"),
        (4826, 10, "Heightened Focus"), (4843, 10, "Self-Restoration"),
        (4850, 13, "Deflect Energy"), (4854, 14, "Disciplined Survivor"),
        (4860, 15, "Perfect Focus"), (4864, 18, "Superior Defense"), (4870, 19, "Epic Boon"),
        (4874, 20, "Body and Mind"),
        (4885, 3, "Open Hand Technique"), (4895, 6, "Wholeness of Body"),
        (4905, 11, "Fleet Step"), (4909, 17, "Quivering Palm"),
    ],
    "Paladin": [
        (4963, 1, "Lay On Hands"), (5022, 1, "Spellcasting"), (5060, 1, "Weapon Mastery"),
        (5069, 2, "Fighting Style"), (5081, 2, "Paladin’s Smite"),
        (5086, 3, "Channel Divinity"), (5112, 3, "Paladin Subclass"),
        (5119, 4, "Ability Score Improvement"), (5124, 5, "Extra Attack"),
        (5127, 5, "Faithful Steed"), (5133, 6, "Aura of Protection"),
        (5143, 9, "Abjure Foes"), (5155, 10, "Aura of Courage"),
        (5160, 11, "Radiant Strikes"), (5165, 14, "Restoring Touch"),
        (5174, 18, "Aura Expansion"), (5176, 19, "Epic Boon"),
        (5254, 3, "Oath of Devotion Spells"), (5268, 3, "Sacred Weapon"),
        (5282, 7, "Aura of Devotion"), (5288, 15, "Smite of Protection"),
        (5294, 20, "Holy Nimbus"),
    ],
    "Ranger": [
        (5350, 1, "Spellcasting"), (5389, 1, "Favored Enemy"), (5398, 1, "Weapon Mastery"),
        (5439, 2, "Deft Explorer"), (5448, 2, "Fighting Style"),
        (5460, 3, "Ranger Subclass"), (5467, 4, "Ability Score Improvement"),
        (5472, 5, "Extra Attack"), (5475, 6, "Roving"), (5479, 9, "Expertise"),
        (5483, 10, "Tireless"), (5496, 13, "Relentless Hunter"),
        (5499, 14, "Nature’s Veil"), (5507, 17, "Precise Hunter"),
        (5510, 18, "Feral Senses"), (5513, 19, "Epic Boon"), (5517, 20, "Foe Slayer"),
        (5593, 3, "Hunter’s Lore"), (5600, 3, "Hunter’s Prey"),
        (5617, 7, "Defensive Tactics"), (5627, 11, "Superior Hunter’s Prey"),
        (5632, 15, "Superior Hunter’s Defense"),
    ],
    "Rogue": [
        (5676, 1, "Expertise"), (5682, 1, "Sneak Attack"), (5697, 1, "Thieves’ Cant"),
        (5703, 1, "Weapon Mastery"), (5712, 2, "Cunning Action"),
        (5717, 3, "Rogue Subclass"), (5724, 3, "Steady Aim"),
        (5755, 4, "Ability Score Improvement"), (5760, 5, "Cunning Strike"),
        (5788, 5, "Uncanny Dodge"), (5792, 7, "Evasion"), (5800, 7, "Reliable Talent"),
        (5804, 11, "Improved Cunning Strike"), (5808, 14, "Devious Strikes"),
        (5825, 15, "Slippery Mind"), (5829, 18, "Elusive"),
        (5834, 19, "Epic Boon"), (5838, 20, "Stroke of Luck"),
        (5852, 3, "Fast Hands"), (5860, 3, "Second-Story Work"),
        (5867, 9, "Supreme Sneak"), (5873, 13, "Use Magic Device"),
        (5890, 17, "Thief’s Reflexes"),
    ],
    "Sorcerer": [
        (5929, 1, "Spellcasting"), (5978, 1, "Innate Sorcery"),
        (6033, 2, "Font of Magic"), (6071, 2, "Metamagic"),
        (6086, 3, "Sorcerer Subclass"), (6094, 4, "Ability Score Improvement"),
        (6099, 5, "Sorcerous Restoration"), (6105, 7, "Sorcery Incarnate"),
        (6112, 19, "Epic Boon"), (6116, 20, "Arcane Apotheosis"),
        (6382, 3, "Draconic Resilience"), (6392, 3, "Draconic Spells"),
        (6404, 6, "Elemental Affinity"), (6412, 14, "Dragon Wings"),
        (6421, 18, "Dragon Companion"),
    ],
    "Warlock": [
        (6464, 1, "Eldritch Invocations"), (6487, 1, "Pact Magic"),
        (6576, 2, "Magical Cunning"), (6582, 3, "Warlock Subclass"),
        (6590, 4, "Ability Score Improvement"), (6595, 9, "Contact Patron"),
        (6605, 11, "Mystic Arcanum"), (6621, 19, "Epic Boon"),
        (6625, 20, "Eldritch Master"),
        (6971, 3, "Dark One’s Blessing"), (6978, 3, "Fiend Spells"),
        (6990, 6, "Dark One’s Own Luck"), (7000, 10, "Fiendish Resilience"),
        (7005, 14, "Hurl Through Hell"),
    ],
    "Wizard": [
        (7053, 1, "Spellcasting"), (7173, 1, "Ritual Adept"),
        (7178, 1, "Arcane Recovery"), (7191, 2, "Scholar"),
        (7197, 3, "Wizard Subclass"), (7205, 4, "Ability Score Improvement"),
        (7210, 5, "Memorize Spell"), (7215, 18, "Spell Mastery"),
        (7226, 19, "Epic Boon"), (7230, 20, "Signature Spells"),
        (7497, 3, "Evocation Savant"), (7506, 3, "Potent Cantrip"),
        (7514, 6, "Sculpt Spells"), (7523, 10, "Empowered Evocation"),
        (7527, 14, "Overchannel"),
    ],
}
EXPECTED_ROWS = sum(len(v) for v in ROWS.values())          # 232

# 12 "<Class> Features" tables: (header_line, last_row_line) -- the following
# bare page-digit line is skipped by the assembler.
FEATURE_TABLES = {
    "Barbarian": (2831, 2858), "Bard": (3103, 3135), "Cleric": (3518, 3546),
    "Druid": (3930, 3962), "Fighter": (4471, 4498), "Monk": (4713, 4744),
    "Paladin": (4969, 4999), "Ranger": (5401, 5431), "Rogue": (5730, 5753),
    "Sorcerer": (5983, 6025), "Warlock": (6532, 6563), "Wizard": (7064, 7092),
}
# in-body tables: (header_line, last_row_line)
INLINE_TABLES = [
    (4064, 4075),   # Beast Shapes (Wild Shape; page digit 4076)
    (4350, 4373),   # Arid/Polar/Temperate/Tropical Circle-of-the-Land tables
    (4407, 4413),   # Nature's Ward (incl. duplicated header line at 4411)
    (3858, 3866),   # Life Domain Spells
    (6059, 6070),   # Creating Spell Slots (Font of Magic)
    (6396, 6403),   # Draconic Spells
    (5259, 5267),   # Oath of Devotion Spells
    (6983, 6989),   # Fiend Spells
]
ALL_TABLES = [FEATURE_TABLES[c] for c in CLASSES] + INLINE_TABLES

# 8 "<Class> Spell List" sections: (start_line, end_line_inclusive).
SPELL_LISTS = [
    (3269, 3428), (3694, 3832), (4182, 4334), (5180, 5236),
    (5521, 5586), (6203, 6370), (6860, 6961), (7238, 7487),
]

# 12 subclass heading blocks: (class, header_line, name, tagline_line,
#   body_first_line); body runs to the class's first subclass row - 1.
SUBCLASS_BLOCKS = [
    ("Barbarian", 3017, "Path of the Berserker", 3019, 3020),
    ("Bard", 3429, "College of Lore", 3431, 3432),
    ("Cleric", 3833, "Life Domain", 3834, 3835),
    ("Druid", 4335, "Circle of the Land", 4337, 4338),
    ("Fighter", 4586, "Champion", 4587, 4588),
    ("Monk", 4878, "Warrior of the Open Hand", 4880, 4881),
    ("Paladin", 5237, "Oath of Devotion", 5238, 5239),
    ("Ranger", 5587, "Hunter", 5588, 5589),
    ("Rogue", 5845, "Thief", 5846, 5847),
    ("Sorcerer", 6371, "Draconic Sorcery", 6373, 6374),
    ("Warlock", 6962, "Fiend Patron", 6963, 6964),
    ("Wizard", 7488, "Evoker", 7489, 7490),
]
# Metamagic options: (name_line, cost_line_text) -- 10, alphabetical.
METAMAGIC = [
    (6124, "Careful Spell"), (6136, "Distant Spell"), (6143, "Empowered Spell"),
    (6152, "Extended Spell"), (6160, "Heightened Spell"), (6166, "Quickened Spell"),
    (6175, "Seeking Spell"), (6183, "Subtle Spell"), (6190, "Transmuted Spell"),
    (6197, "Twinned Spell"),
]
MM_OPTIONS_END = 6203       # "Sorcerer Spell List"
# Eldritch Invocations: (name_line, name) -- 28, alphabetical.
INVOCS = [
    (6631, "Agonizing Blast"), (6640, "Armor of Shadows"), (6643, "Ascendant Step"),
    (6647, "Devil’s Sight"), (6652, "Devouring Blade"), (6657, "Eldritch Mind"),
    (6660, "Eldritch Smite"), (6670, "Eldritch Spear"), (6680, "Fiendish Vigor"),
    (6687, "Gaze of Two Minds"), (6702, "Gift of the Depths"),
    (6709, "Gift of the Protectors"), (6724, "Investment of the Chain Master"),
    (6743, "Lessons of the First Ones"), (6751, "Lifedrinker"),
    (6761, "Mask of Many Faces"), (6765, "Master of Myriad Forms"),
    (6770, "Misty Visions"), (6774, "One with Shadows"),
    (6779, "Otherworldly Leap"), (6783, "Pact of the Blade"),
    (6803, "Pact of the Chain"), (6815, "Pact of the Tome"),
    (6832, "Repelling Blast"), (6842, "Thirsting Blade"),
    (6849, "Visions of Distant Realms"), (6853, "Whispers of the Grave"),
    (6857, "Witch Sight"),
]
INV_OPTIONS_END = 6860      # "Warlock Spell List"
OPTION_SECTIONS = [
    (6120, "Metamagic Options", 6121, 6123),      # hdr, intro..intro
    (6628, "Eldritch Invocation Options", 6629, 6630),
]

# The two small-caps heading boxes fused into feature bodies.
HEADINGS = {5001: "Breaking Your Oath",
            7094: "Expanding and Replacing a Spellbook"}
MIXED_CASE_RAW = [
    "BrEakinG your oatH", "ExpandinG and rEplacinG a spEllBook",
]

# choices pins: exactly these 24 records are non-zero.
CHOICES = {
    ("Barbarian", 3, "Barbarian Subclass"): 1, ("Bard", 3, "Bard Subclass"): 1,
    ("Cleric", 3, "Cleric Subclass"): 1, ("Druid", 3, "Druid Subclass"): 1,
    ("Fighter", 3, "Fighter Subclass"): 1, ("Monk", 3, "Monk Subclass"): 1,
    ("Paladin", 3, "Paladin Subclass"): 1, ("Ranger", 3, "Ranger Subclass"): 1,
    ("Rogue", 3, "Rogue Subclass"): 1, ("Sorcerer", 3, "Sorcerer Subclass"): 1,
    ("Warlock", 3, "Warlock Subclass"): 1, ("Wizard", 3, "Wizard Subclass"): 1,
    ("Fighter", 1, "Fighting Style"): 1, ("Paladin", 2, "Fighting Style"): 1,
    ("Ranger", 2, "Fighting Style"): 1, ("Fighter", 7, "Additional Fighting Style"): 1,
    ("Sorcerer", 2, "Metamagic"): 2, ("Warlock", 1, "Eldritch Invocations"): 1,
    ("Cleric", 7, "Blessed Strikes"): 1, ("Druid", 7, "Elemental Fury"): 1,
    ("Ranger", 3, "Hunter’s Prey"): 1, ("Ranger", 7, "Defensive Tactics"): 1,
    ("Sorcerer", None, "Draconic Sorcery"): 1,   # the node (2010s Draconic Bloodline ch=1)
}

EXPECTED_TOTAL = EXPECTED_ROWS + len(SUBCLASS_BLOCKS) + len(METAMAGIC) + len(INVOCS)   # 282

# roster delta vs 2010s, on (class, apostrophe-folded name) pairs
DELTA_SHARED, DELTA_DROPPED, DELTA_ADDED = 160, 120, 121

_CACHE: dict = {}


def _lines() -> list:
    if "L" not in _CACHE:
        _CACHE["L"] = PDF.read_text(encoding="utf-8").split("\n")
    return _CACHE["L"]


def v2() -> dict:
    if "v2" not in _CACHE:
        _CACHE["v2"] = json.loads(V2_FILE.read_text(encoding="utf-8"))
    return _CACHE["v2"]


def fold(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("’", "'")).strip()


# ---- independent prose assembly (same source rules, own implementation) ---

def _clean(s: str):
    """Strip fused running header; None if the line then is empty or a bare
    page number."""
    s = re.sub(r"\s*System Reference Document 5\.2\.1\s*$", "", s).rstrip()
    if not s.strip():
        return None
    if re.fullmatch(r"\d{1,3}", s.strip()):
        return None
    return s


def _fuse(raw: list) -> str:
    """Drop-and-fuse soft hyphens ('at -' + 'tack' -> 'attack'); otherwise
    space-join; collapse inner whitespace runs."""
    out: list = []
    for ln in (x.strip() for x in raw):
        if not ln:
            continue
        if out and out[-1].endswith("-"):
            out[-1] = out[-1][:-1].rstrip() + ln
        elif out:
            out[-1] = out[-1] + " " + ln
        else:
            out.append(ln)
    return re.sub(r"\s+", " ", " ".join(out)).strip()


def _tables_in(a: int, b: int) -> list:
    return [(lo, hi) for (lo, hi) in ALL_TABLES if a <= lo and hi < b]


def assemble(L: list, a: int, b: int) -> str:
    """Re-derive one record's description straight from the flat text."""
    tset: dict = {}
    for lo, hi in _tables_in(a, b):
        for i in range(lo, hi + 1):
            tset[i] = (lo, hi)
    units: list = []   # each: {"kind": str, "lines": [stripped raw], "text": rendered}
    i = a
    while i < b:
        raw = L[i]
        cs = _clean(raw)
        if cs is None:
            i += 1
            continue
        if i in tset:
            lo, hi = tset[i]
            rows: list = []
            j = i
            while j <= hi and j < b:
                c = _clean(L[j])
                if c is not None:
                    c = re.sub(r"\s+", " ", c.strip())
                    if rows and rows[-1].endswith("-"):
                        rows[-1] = rows[-1][:-1].rstrip() + c
                    else:
                        rows.append(c)
                j += 1
            units.append({"kind": "table", "lines": [],
                          "text": "\n".join(rows)})
            i = hi + 1
            continue
        if i in HEADINGS:
            units.append({"kind": "heading", "lines": [],
                          "text": HEADINGS[i]})
            i += 1
            continue
        st = cs.strip()   # cleaned (fused running header already stripped)
        last = units[-1] if units else None
        new_unit = True
        if not st.startswith("•") and not raw.startswith(" "):
            # col-0 line: wrap-continuation of the current unit EXCEPT the
            # pinned edge cases (bullets, Cost:, Prerequisite:).
            if last is not None:
                if last["kind"] in ("table", "heading"):
                    new_unit = True
                elif last["kind"] == "bullet":
                    # a bullet item's own wrap is always lowercase-initial
                    # mid-word (e.g. 'property'); uppercase starts a new unit
                    new_unit = st[:1].isupper()
                elif last["kind"] == "cost":
                    new_unit = True
                elif last["kind"] == "pre":
                    # the 3 two-line prerequisites wrap after 'Cantrip'
                    new_unit = not last["lines"][-1].endswith("Cantrip")
                else:
                    new_unit = False
        if st.startswith("Cost: "):
            new_unit = True
            kind = "cost"
        elif st.startswith("Prerequisite: "):
            new_unit = True
            kind = "pre"
        elif st.startswith("•"):
            kind = "bullet"
        else:
            kind = "prose"
        if new_unit:
            units.append({"kind": kind, "lines": [st], "text": None})
        else:
            last["lines"].append(st)
        i += 1
    rendered = []
    for u in units:
        if u["text"] is not None:
            rendered.append(u["text"])
        elif u["kind"] == "bullet":
            text = _fuse([u["lines"][0].lstrip("• ").strip()]
                         + u["lines"][1:])
            rendered.append("* " + text)
        else:
            rendered.append(_fuse(u["lines"]))
    text = "\n\n".join(rendered)
    # one verified word-level repair: the flat extraction mangled
    # '"Metamagic Options"' into '"Meta  magic Options"' (t dropped at the
    # line 6074 wrap); the section heading and feature name prove the form
    text = text.replace("“Meta magic Options”",
                        "“Metamagic Options”")
    return text


# ---- per-record source spans ----------------------------------------------

def _region_end(cls: str) -> int:
    nxt = [s for c, s in REGIONS.items() if s > REGIONS[cls]]
    return min(nxt) if nxt else REGION_END_EXCL


def _span_for(cls: str, row: tuple) -> tuple:
    """Body span of a row: [row+1, next content boundary - 1). Boundaries are
    the other rows, option-section starts, spell-list starts, subclass
    header lines and the region end."""
    line, _, _ = row
    bounds = [r[0] for r in ROWS[cls]]
    bounds += [hdr for (c, hdr, *_rest) in SUBCLASS_BLOCKS if c == cls]
    for hdr, _ttl, i0, i1 in OPTION_SECTIONS:
        if REGIONS[cls] <= hdr < _region_end(cls):
            bounds.append(hdr)
    for lo, hi in SPELL_LISTS:
        if REGIONS[cls] <= lo < _region_end(cls):
            bounds.append(lo)
    after = [x for x in bounds if x > line]
    stop = min(after) if after else _region_end(cls)
    return row[0] + 1, stop


def _node_span(cls: str) -> tuple:
    for (c, hdr, name, tag, body0) in SUBCLASS_BLOCKS:
        if c != cls:
            continue
        return tag, min(r[0] for r in ROWS[cls] if r[0] > hdr)
    raise KeyError(cls)


def _oracle_records() -> dict:
    """(class, level-or-None, name) -> expected description for all 282
    records, re-derived from the flat text."""
    L = _lines()
    out: dict = {}
    for cls in CLASSES:
        for row in ROWS[cls]:
            a, b = _span_for(cls, row)
            out[(cls, row[1], row[2])] = assemble(L, a, b)
        c, _hdr, name, _tag, _b0 = next(x for x in SUBCLASS_BLOCKS if x[0] == cls)
        a, b = _node_span(cls)
        out[(cls, None, name)] = assemble(L, a, b)
    L = _lines()
    for i, (ln, name) in enumerate(METAMAGIC):
        stop = METAMAGIC[i + 1][0] if i + 1 < len(METAMAGIC) else MM_OPTIONS_END
        out[("Sorcerer", None, name)] = assemble(L, ln + 1, stop)
    for i, (ln, name) in enumerate(INVOCS):
        stop = INVOCS[i + 1][0] if i + 1 < len(INVOCS) else INV_OPTIONS_END
        out[("Warlock", None, name)] = assemble(L, ln + 1, stop)
    assert len(out) == EXPECTED_TOTAL
    return out


# ---- tests ----------------------------------------------------------------

def test_01_envelope_and_count():
    """envelope is {license,values}; 282 records (232 rows + 12 nodes +
    10 Metamagic options + 28 invocations); license is CC-BY"""
    d = v2()
    assert set(d) == {"license", "values"}, f"top-level {set(d)}"
    lic = d["license"]["license"]
    assert isinstance(lic, list) and any(
        "Creative Commons" in p for p in lic), "license not CC-BY list"
    assert len(d["values"]) == EXPECTED_TOTAL, \
        f"expected {EXPECTED_TOTAL}, got {len(d['values'])}"


def test_02_exact_v2_key_set_and_shape():
    """every record: the 8-key v2 feature schema with correct types;
    characterClass is one of the 12 2024 classes; level is int or ''"""
    d = v2()["values"]
    for r in d:
        assert set(r) == EXPECTED_KEYS, f"{r['name']} keys {set(r)}"
        assert r["characterClass"] in CLASSES, r["characterClass"]
        assert isinstance(r["level"], (int, str)) and r["level"] in (*range(1, 21), ""), \
            f"{r['name']} level {r['level']!r}"
        assert isinstance(r["choices"], int) and r["choices"] >= 0
        assert isinstance(r["name"], str) and r["name"].strip() == r["name"]
        assert isinstance(r["displayName"], str) and r["displayName"]
        assert isinstance(r["id"], str) and len(r["id"]) == 36, \
            f"{r['name']} id {r['id']!r}"
        assert isinstance(r["parents"], list) and \
            all(isinstance(p, str) and len(p) == 36 for p in r["parents"])
        assert isinstance(r["description"], str) and r["description"].strip()


def test_03_row_roster_grounds_pdf():
    """the 232 (line, level, name) rows are exactly the 'Level N:' lines in
    the 12 pinned class regions of the flat text (oracle re-scan); the
    built record roster matches rows + 12 nodes + 38 options"""
    L = _lines()
    for cls in CLASSES:
        end = _region_end(cls)
        found = []
        for i in range(REGIONS[cls], end):
            m = ROW_RE.match(L[i])
            if m:
                found.append((i, int(m.group(1)), m.group(2).strip()))
        diff = [(a, b, c, d) for a, (b, c, d) in zip(found, ROWS[cls])
                if a != b]
        assert found == ROWS[cls], f"{cls} rows drifted: {diff[:3]}"
    recs = v2()["values"]
    want_rows = {(c, lvl, name) for c in CLASSES
                 for (_, lvl, name) in ROWS[c]}
    want_nodes = {(c, None, n) for (c, _h, n, _t, _b) in SUBCLASS_BLOCKS}
    want_opts = {("Sorcerer", None, n) for (_, n) in METAMAGIC} | \
                {("Warlock", None, n) for (_, n) in INVOCS}
    have = {(r["characterClass"],
             r["level"] if r["level"] != "" else None, r["name"]) for r in recs}
    assert have == want_rows | want_nodes | want_opts, \
        f"roster delta: missing {sorted((want_rows | want_nodes | want_opts) - have)[:4]}" \
        f" extra {sorted(have - (want_rows | want_nodes | want_opts))[:4]}"


def test_04_feature_tables_pins_and_rendering():
    """the 12 <Class> Features tables sit at the pinned header lines and
    the pinned page-digit footers; each table's final '20 +6 ...' row is
    verbatim inside the owning feature's description; the 8 in-body tables
    are rendered (spot: Beast Shapes last row, Creating Spell Slots last
    row, CoTL Tropical last row)"""
    L = _lines()
    for cls, (h, last) in FEATURE_TABLES.items():
        assert re.fullmatch(cls + " Features", L[h].strip()), \
            f"{cls} Features header drifted at {h}: L[h]={L[h]!r}"
        assert re.fullmatch(r"\d{1,3}", L[last + 1].strip()), \
            f"{cls} Features page footer drifted at {last + 1}: {L[last + 1]!r}"
    for cls in CLASSES:
        h, last = FEATURE_TABLES[cls]
        line = re.sub(r"System Reference Document 5\.2\.1\s*$", "",
                      L[last].strip())
        hits = [r["name"] for r in v2()["values"] if line in r["description"]
                and r["characterClass"] == cls]
        assert len(hits) == 1, f"{cls} table tail row not in exactly one " \
            f"description: {hits}"
    # in-body table spot rows
    frags = {
        ("Druid", 2, "Wild Shape"): "8 8 1 Yes",            # Beast Shapes
        ("Druid", 3, "Circle of the Land Spells"): "9 Insect Plague",
        ("Druid", 10, "Nature’s Ward"): "Land Type Resistance",
        ("Sorcerer", 2, "Font of Magic"): "Creating Spell Slots",
        ("Cleric", 3, "Life Domain Spells"): "Aura of Life, Death Ward",
        ("Paladin", 3, "Oath of Devotion Spells"): "17 Commune, Flame Strike",
        ("Sorcerer", 3, "Draconic Spells"): "9 Legend Lore, Summon Dragon",
        ("Warlock", 3, "Fiend Spells"): "9 Geas, Insect Plague",
    }
    for (cls, lvl, nm), frag in frags.items():
        r = next((x for x in v2()["values"]
                  if (x["characterClass"], x["level"], x["name"]) == (cls, lvl, nm)), None)
        assert r is not None, f"missing {cls} {nm}"
        assert fold(frag) in fold(r["description"]), \
            f"{nm} missing table fragment {frag!r}"


def test_05_displayname_convention():
    """'<Name> (<Class>, Lvl. N)' for rows; '<Name> (<Class>)' for
    level-less nodes/options (both 2010s forms)"""
    for r in v2()["values"]:
        want = (f"{r['name']} ({r['characterClass']}, Lvl. {r['level']})"
                if r["level"] != "" else f"{r['name']} ({r['characterClass']})")
        assert r["displayName"] == want, f"{r['name']}: {r['displayName']!r}"


def test_06_ids_are_deterministic_uuid5():
    """every id == uuid5 of the pinned namespace/key (no record inherits
    the 2010s empty-id defect); (class, level, name) is unique"""
    seen = set()
    for r in v2()["values"]:
        key = (r["characterClass"], r["level"], r["name"])
        assert key not in seen, f"duplicate key {key}"
        seen.add(key)
        lvl = str(r["level"]) if r["level"] != "" else "node"
        want = str(uuid.uuid5(ID_NS, ID_BASE
                              + f"{r['characterClass']}/{lvl}/{r['name']}"))
        assert r["id"] == want, f"{r['name']} id {r['id']} != {want}"


def test_07_graph_links():
    """subclass feature rows -> [node id]; nodes -> [chooser row id];
    Metamagic options -> [Metamagic row id]; invocations -> [Eldritch
    Invocations row id]; all other rows -> []"""
    by = {(r["characterClass"],
           r["level"] if r["level"] != "" else None, r["name"]): r
          for r in v2()["values"]}
    for cls in CLASSES:
        node = next(n for n in SUBCLASS_BLOCKS if n[0] == cls)
        _, _hdr, node_name, _tag, _b0 = node
        chooser = next(r for r in ROWS[cls] if r[2] == cls + " Subclass")
        node_id = by[(cls, None, node_name)]["id"]
        chooser_id = by[(cls, chooser[1], chooser[2])]["id"]
        assert by[(cls, None, node_name)]["parents"] == [chooser_id], \
            f"{node_name} node parents"
        for row in ROWS[cls]:
            rec = by[(cls, row[1], row[2])]
            if row[0] > _hdr:
                assert rec["parents"] == [node_id], \
                    f"{cls} {row[2]} should parent to {node_name}"
            elif row[2] == cls + " Subclass":
                assert rec["parents"] == [], f"{cls} Subclass row parents"
            else:
                assert rec["parents"] == [], f"{cls} {row[2]} parents"
    mm_id = by[("Sorcerer", 2, "Metamagic")]["id"]
    for _ln, nm in METAMAGIC:
        assert by[("Sorcerer", None, nm)]["parents"] == [mm_id], nm
    ei_id = by[("Warlock", 1, "Eldritch Invocations")]["id"]
    for _ln, nm in INVOCS:
        assert by[("Warlock", None, nm)]["parents"] == [ei_id], nm


def test_08_choices_pins_exactly():
    """exactly 24 records are non-zero: the 12 chooser rows, 3 Fighting
    Style rows + Additional Fighting Style, Metamagic ch=2, Eldritch
    Invocations ch=1, the four 'one of the following' rows, and the
    Draconic Sorcery node (2010s Draconic Bloodline was ch=1)"""
    bad = []
    for r in v2()["values"]:
        key = (r["characterClass"],
               r["level"] if r["level"] != "" else None, r["name"])
        if key in CHOICES:
            if r["choices"] != CHOICES[key]:
                bad.append((key, r["choices"], CHOICES[key]))
        elif r["choices"] != 0:
            bad.append((key, r["choices"], 0))
    assert not bad, f"choices mismatches: {bad[:5]}"
    mm = next(r for r in v2()["values"]
              if (r["characterClass"], r["level"], r["name"])
              == ("Sorcerer", 2, "Metamagic"))
    assert mm["choices"] == 2


def test_09_descriptions_equal_source_oracle():
    """every one of the 282 descriptions equals an independent
    re-derivation from the flat text (row spans, node spans, option spans;
    tables verbatim; headings normalized; headers/page numbers stripped).
    This is the loss/duplication/ordering guard."""
    want = _oracle_records()
    got_bad = []
    for r in v2()["values"]:
        key = (r["characterClass"],
               r["level"] if r["level"] != "" else None, r["name"])
        w = want.get(key)
        if w is None:
            got_bad.append((key, "no oracle span"))
        elif fold(r["description"]) != fold(w):
            a, b = fold(r["description"]), fold(w)
            i = next((k for k in range(min(len(a), len(b)))
                      if a[:k] != b[:k]), min(len(a), len(b)))
            got_bad.append((key, f"first diff ~{i}: built {a[max(0, i-40):i+60]!r}"
                              f" vs source {b[max(0, i-40):i+60]!r}"))
    assert not got_bad, f"{len(got_bad)} description mismatches: {got_bad[:3]}"


def test_10_pinned_fragments_present():
    """spot anchors: Rage sub-paragraph labels + bullet list; Frenzy; the
    two normalized heading boxes in their owners; Cost:/Prerequisite:
    blocks; wrapped 'Meta'+'magic' fusion; two-title-line subclass names"""
    d = v2()["values"]

    def rec(cls, lvl, nm):
        want = "" if lvl is None else lvl
        return next(r for r in d
                    if (r["characterClass"], r["level"], r["name"])
                    == (cls, want, nm))

    rage = rec("Barbarian", 1, "Rage")
    f = fold(rage["description"])
    assert "Damage Resistance. You have Resistance to Bludgeoning" in f
    assert "* Take a Bonus Action to extend your Rage." in f
    assert "Up to 10 minutes" in f or "up to 10 minutes" in f
    frenzy = rec("Barbarian", 3, "Frenzy")
    f = fold(frenzy["description"])
    assert ("If you use Reckless Attack while your Rage is active, "
            "you deal extra damage" in f)
    # Frenzy has no inline table / no sub-paragraphs; single paragraph
    assert frenzy["description"].count("\n\n") == 0
    # 'Fright -\nened' soft-hyphen wrap must fuse
    assert ("You have Immunity to the Charmed and Frightened conditions "
            "while your Rage is active") in fold(rec("Barbarian", 6,
                                                     "Mindless Rage")
                                                     ["description"])
    lao = rec("Paladin", 1, "Lay On Hands")
    assert "Breaking Your Oath" in lao["description"]
    assert "A Paladin tries to hold to the highest standards" in lao["description"]
    assert "As a Bonus Action, you can touch a creature" in lao["description"]
    wsc = rec("Wizard", 1, "Spellcasting")
    assert "Expanding and Replacing a Spellbook" in wsc["description"]
    assert "Copying a Spell into the Book." in wsc["description"]
    assert "Prepared Spells of Level 1+." in wsc["description"]
    cs = rec("Sorcerer", None, "Careful Spell")
    f = fold(cs["description"])
    assert f.startswith("Cost: 1 Sorcery Point")
    assert "spend 1 Sorcery Point and choose a number of those creatures" in f
    ts = rec("Sorcerer", None, "Twinned Spell")
    assert fold(ts["description"]).startswith("Cost: 1 Sorcery Point")
    ab = rec("Warlock", None, "Agonizing Blast")
    f = fold(ab["description"])
    assert f.startswith("Prerequisite: Level 2+ Warlock, a Warlock Cantrip "
                        "That Deals Damage")
    assert "Repeatable. You can gain this invocation more than once" in f
    assert "Prerequisites.  If an invocation" in rec("Warlock", 1,
                                                     "Eldritch Invocations")["description"] or \
        "Prerequisites. If an invocation" in rec("Warlock", 1,
                                                 "Eldritch Invocations")["description"]
    mm = rec("Sorcerer", 2, "Metamagic")
    assert "two Metamagic options of your choice from " in fold(mm["description"]) or \
        "Meta magic" not in fold(mm["description"])
    # 'Meta  magic' (hyphen dropped at the wrap) must have fused cleanly
    assert fold(mm["description"]).count("Meta magic") == 0
    node = rec("Monk", None, "Warrior of the Open Hand")
    assert "Master Unarmed Combat Techniques" in node["description"]
    node = rec("Sorcerer", None, "Draconic Sorcery")
    assert "Breathe the Magic of Dragons" in node["description"]
    node = rec("Wizard", None, "Evoker")
    assert "Create Explosive Elemental Effects" in node["description"]


def test_11_no_extraction_artifacts():
    """no fused running headers, no soft-hyphen remnants, no raw
    mixed-case heading text, no double spaces (folded anywhere)"""
    for r in v2()["values"]:
        d = r["description"]
        assert "System Reference" not in d, r["name"]
        assert " -" not in d, f"{r['name']}: soft-hyphen remnant"
        assert "  " not in d, f"{r['name']}: double space"
        for raw_mx in MIXED_CASE_RAW:
            assert raw_mx not in d, f"{r['name']}: raw heading {raw_mx!r}"


def test_12_roster_delta_vs_2010s():
    """(class, folded name) pairs: 2010s 280 = 160 shared + 120 dropped;
    2024 281 = 160 shared + 121 added -- the 2024 drops 2010s-only rows
    (choosers like Primal Path whose name no longer appears, other
    patron subclasses like The Fiend, die-tiered rows, ...), and adds
    the 2024 renames (Draconic Bloodline -> Draconic Sorcery, Lay on
    Hands -> Lay On Hands, Barbarian Subclass, ...)"""
    legacy = {
        (x["characterClass"], x["name"].replace("’", "'"))
        for x in json.loads(LEGACY.read_text(encoding="utf-8"))["values"]
    }
    v2pairs = {(r["characterClass"], r["name"].replace("’", "'"))
               for r in v2()["values"]}
    shared, dropped, added = v2pairs & legacy, legacy - v2pairs, v2pairs - legacy
    assert (len(shared), len(dropped), len(added)) == \
        (DELTA_SHARED, DELTA_DROPPED, DELTA_ADDED), \
        f"delta {(len(shared), len(dropped), len(added))} != " \
        f"{(DELTA_SHARED, DELTA_DROPPED, DELTA_ADDED)}; " \
        f"dropped-new {sorted(dropped)[:4]}, added-new {sorted(added)[:4]}"
    assert ("Barbarian", "Primal Path") in dropped
    assert ("Barbarian", "Barbarian Subclass") in added
    assert ("Warlock", "The Fiend") in dropped
    assert ("Warlock", "Fiend Patron") in added
    assert ("Paladin", "Lay on Hands") in dropped
    assert ("Paladin", "Lay On Hands") in added
    assert ("Sorcerer", "Draconic Bloodline") in dropped
    assert ("Sorcerer", "Draconic Sorcery") in added


def test_13_idempotent_second_build():
    """re-running the builder yields a byte-identical file"""
    before = V2_FILE.read_bytes()
    p = subprocess.run([sys.executable, str(BUILDER)], cwd=ROOT / "scripts",
                       capture_output=True, text=True)
    assert p.returncode == 0, f"builder failed: {p.stderr[-800:]}"
    after = V2_FILE.read_bytes()
    assert before == after, "builder is not idempotent"


def test_14_build_report_documents_decisions():
    """the build report records 282 records and documents the
    reconstruction decisions (graph, options, tables, spell-list
    exclusion, heading normalization, choices rule)"""
    rep = json.loads(REPORT.read_text(encoding="utf-8"))
    assert rep.get("record_count") == EXPECTED_TOTAL, rep.get("record_count")
    blob = json.dumps(rep).lower()
    for token in ("subclass", "metamagic", "eldritch invocation",
                  "spell list", "choices"):
        assert token in blob, f"report silent on {token!r}"
    dec = rep.get("decisions")
    assert isinstance(dec, dict) and dec, "no decisions section"


if __name__ == "__main__":
    if not V2_FILE.exists():
        print(f"  (no {V2_FILE.name} yet -- build_features.py has not "
              f"produced output)")
        raise SystemExit(1)
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    passed, failed = [], []
    for fn in tests:
        label = fn.__doc__.splitlines()[0].strip()
        try:
            fn()
            passed.append(fn.__name__)
            print(f"  PASS  {fn.__name__:40} {label}")
        except AssertionError as e:
            failed.append((fn.__name__, str(e)))
            print(f"  FAIL  {fn.__name__:40} {label}")
            first = (str(e).splitlines() or [""])[0]
            print(f"          {first}")
        except Exception as e:
            failed.append((fn.__name__, repr(e)))
            print(f"  ERROR {fn.__name__:40} {e!r}")
    print(f"\n{len(passed)} passed, {len(failed)} failed")
    raise SystemExit(1 if failed else 0)
