"""Diff-tool tests for the v2/SRD JSON data files.

Two families of tests:

1. **DiffToolTest** — pins the diff tool's behavior with green base cases:
   a file diffed against itself reports no differences, every
   ``<category>.json`` diffed against its ``<category>.min.json`` reports no
   differences (the variants differ only in whitespace), and the synthetic
   in-memory cases lock down the semantics (numeric equality, type changes,
   added/removed keys, list element/index changes).

2. **FixtureDiffTest** — one test per category that diffs the original file
   against the matching fixture in ``fixtures/``. Each fixture is the real
   file with exactly one visually-obvious change per property (a
   ``-10000000`` / `-10000000.0` number, an ``OBVIOUSLY WRONG <FIELD>: n``
   string, or a boolean flip), spread across different entries. These tests
   **report every difference to stdout and FAIL when a diff is found**, so
   the suite is deliberately red: running it prints, for every category,
   exactly where and how the data differs, and shows each change inline.

Run:
    cd v2/SRD && python3 -m unittest test_diffs -v     # from tests/
    cd v2/SRD && python3 -m unittest discover -s tests -p 'test_diffs.py' -v
"""

import json
import unittest
from pathlib import Path

import diff_values  # sibling module in this tests/ directory

SRD = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"

CATEGORIES = [
    "alignments",
    "armor",
    "backpacks",
    "conditions",
    "feats",
    "features",
    "items",
    "languages",
    "magic_items",
    "monsters",
    "proficiencies",
    "spells",
    "tools",
    "traits",
    "traps",
    "weapons",
]


# --------------------------------------------------------------------------- #
# What each fixture is supposed to contain: the exact set of changed paths,
# i.e. one entry per property (the abilityScores list is one property,
# exercised through one of its value slots; booleans are exercised by a flip).
# --------------------------------------------------------------------------- #

EXPECTED_DIFFS = {
    "alignments": [
        "$.values.alignments[0]",
    ],
    "armor": [
        "$.values.Breastplate.armorClass",
        "$.values.Chain mail.currencyDenomination",
        "$.values.Chain shirt.description",
        "$.values.Half plate.name",
        "$.values.Hide.price",
        "$.values.Leather.stealth",
        "$.values.Padded.strMin",
        "$.values.Plate.type",
        "$.values.Ring mail.weight",
    ],
    "backpacks": [
        "$.values.Burglar's Pack[0].count",
        "$.values.Diplomat's Pack[0].name",
    ],
    "conditions": [
        "$.values.Blinded.description",
        "$.values.Charmed.name",
    ],
    "feats": [
        "$.values.Grappler.description",
        "$.values.Grappler.name",
    ],
    "features": [
        "$.values[0].characterClass",
        "$.values[1].choices",
        "$.values[2].description",
        "$.values[3].displayName",
        "$.values[4].id",
        "$.values[5].name",
        "$.values[8].level",
        "$.values[8].parents[0]",
    ],
    "items": [
        "$.values.Abacus.cost",
        "$.values.Acid (vial).currencyDenomination",
        "$.values.Alchemist's fire (flask).description",
        "$.values.Alchemist's supplies.name",
        "$.values.Alms box.weight",
    ],
    "languages": [
        "$.values.languages[0]",
    ],
    "magic_items": [
        "$.values.Adamantine Armor.charges",
        "$.values.Amulet of Health.description",
        "$.values.Amulet of Proof against Detection and Location.maxCharges",
        "$.values.Amulet of the Planes.name",
        "$.values.Animated Shield.rarity",
        "$.values.Apparatus of the Crab.requiresAttunement",
        "$.values.Armor of Invulnerability.type",
        "$.values.Armor of Resistance.weight",
    ],
    "monsters": [
        "$.values.Aboleth.abilityScores[2].value",
        "$.values.Acolyte.alignment",
        "$.values.Adult Black Dragon.armorClass",
        "$.values.Adult Blue Dracolich.challenge",
        "$.values.Adult Blue Dragon.conditionImmunities",
        "$.values.Adult Brass Dragon.damageImmunities",
        "$.values.Adult Bronze Dragon.damageResistances",
        "$.values.Adult Copper Dragon.damageVulnerabilities",
        "$.values.Adult Gold Dragon.description",
        "$.values.Adult Green Dragon.experience",
        "$.values.Adult Red Dragon.hitPoints",
        "$.values.Adult Silver Dragon.languages",
        "$.values.Adult White Dragon.maxHitPoints",
        "$.values.Air Elemental.name",
        "$.values.Ancient Black Dragon.savingThrows",
        "$.values.Ancient Blue Dragon.senses",
        "$.values.Ancient Brass Dragon.size",
        "$.values.Ancient Bronze Dragon.skills",
        "$.values.Ancient Copper Dragon.speed",
        "$.values.Ancient Gold Dragon.type",
    ],
    "proficiencies": [
        "$.values.Abyssal.description",
        "$.values.Alchemist's supplies.name",
        "$.values.Artisan's tools.type",
    ],
    "spells": [
        "$.values.Acid Arrow.castingTime",
        "$.values.Acid Splash.components",
        "$.values.Aid.damage",
        "$.values.Alarm.damageType",
        "$.values.Alter Self.description",
        "$.values.Animal Friendship.duration",
        "$.values.Animal Messenger.isRitual",
        "$.values.Animal Shapes.level",
        "$.values.Animate Dead.materialComponents",
        "$.values.Animate Objects.name",
        "$.values.Antilife Shell.range",
        "$.values.Antimagic Field.school",
        "$.values.Antipathy/Sympathy.spellSaveAttribute",
        "$.values.Arcane Eye.type",
    ],
    "tools": [
        "$.values.tools[0]",
    ],
    "traits": [
        "$.values.Ability Score Increase (Dragonborn).description",
        "$.values.Ability Score Increase (Dwarf).name",
        "$.values.Ability Score Increase (Elf).race",
    ],
    "traps": [
        "$.values.Collapsing Roof.activeElements",
        "$.values.Collapsing Roof.trigger",
        "$.values.Falling Net.constantElements",
        "$.values.Fire-Breathing Statue.countermeasure",
        "$.values.Pit (Hidden).description",
        "$.values.Pit (Locking).dynamicElements",
        "$.values.Pit (Simple).effect",
        "$.values.Pit (Spiked).initiative",
        "$.values.Poison Darts.isActive",
        "$.values.Poison Needle.level",
        "$.values.Rolling Sphere.name",
        "$.values.Sphere of Annihilation.threat",
    ],
    "weapons": [
        "$.values.Battleaxe.currencyDenomination",
        "$.values.Blowgun.damage",
        "$.values.Club.damageType",
        "$.values.Crossbow hand.handedness",
        "$.values.Crossbow heavy.name",
        "$.values.Crossbow light.price",
        "$.values.Dagger.proficiency",
        "$.values.Dart.property",
        "$.values.Flail.range",
        "$.values.Glaive.type",
        "$.values.Greataxe.weight",
    ],
}


# --------------------------------------------------------------------------- #
# 1. Green base cases for the diff tool itself
# --------------------------------------------------------------------------- #


class DiffToolTest(unittest.TestCase):
    """The diff tool must report zero differences for identical data, in
    every shape the real files come in."""

    def test_file_against_itself(self):
        for cat in CATEGORIES:
            with self.subTest(category=cat):
                path = SRD / (cat + ".json")
                self.assertEqual(
                    diff_values.diff_files(str(path), str(path)),
                    [],
                    "a file diffed against itself must have no differences",
                )

    def test_json_against_min_json(self):
        """A category's .json and .min.json differ only in whitespace, so
        they must diff clean."""
        for cat in CATEGORIES:
            with self.subTest(category=cat):
                originals = SRD / (cat + ".json")
                minimized = SRD / (cat + ".min.json")
                self.assertEqual(
                    diff_values.diff_files(str(originals), str(minimized)),
                    [],
                    "{}.json and {}.min.json must hold identical values".format(
                        cat, cat
                    ),
                )

    def test_numeric_equivalence_across_serializations(self):
        """4 and 4.0 are the same value; a fixture that only re-serializes
        ints/floats must not produce a diff."""
        self.assertEqual(
            diff_values.deep_diff({"a": 4, "b": 4.0}, {"a": 4.0, "b": 4}), []
        )

    def test_scalar_value_change(self):
        diffs = diff_values.deep_diff({"name": "Able"}, {"name": "Unable"})
        self.assertEqual(
            [(d["kind"], d["path"], d["base"], d["other"]) for d in diffs],
            [("value", "$.name", "Able", "Unable")],
        )

    def test_type_change_is_one_diff_and_masks_children(self):
        diffs = diff_values.deep_diff({"a": {"x": 1}}, {"a": 5})
        self.assertEqual(
            [(d["kind"], d["path"], d["base"], d["other"]) for d in diffs],
            [("type", "$.a", {"x": 1}, 5)],
        )

    def test_bool_is_not_a_number(self):
        diffs = diff_values.deep_diff({"a": True}, {"a": 1})
        self.assertEqual(len(diffs), 1)
        self.assertEqual(diffs[0]["kind"], "type")
        self.assertEqual(diffs[0]["path"], "$.a")

    def test_added_and_removed_keys(self):
        diffs = diff_values.deep_diff({"keep": 1, "gone": 2}, {"keep": 1, "new": 3})
        kinds = sorted((d["kind"], d["path"]) for d in diffs)
        self.assertEqual(
            kinds,
            [
                ("added", "$.new"),
                ("removed", "$.gone"),
            ],
        )

    def test_nested_and_list_changes(self):
        diffs = diff_values.deep_diff(
            {"pack": [{"name": "Oil", "count": 2}]},
            {"pack": [{"name": "OBS", "count": 2}, {"name": "New", "count": 1}]},
        )
        found = {d["path"] for d in diffs}
        self.assertEqual(
            found,
            {
                "$.pack[0].name",
                "$.pack[1]",  # added element (whole sub-object reported)
            },
        )


# --------------------------------------------------------------------------- #
# 2. Fixture tests: report every difference to stdout, FAIL when one is found
# --------------------------------------------------------------------------- #


class FixtureDiffTest(unittest.TestCase):
    """Each test diffs ``<category>.json`` against ``fixtures/<category>.json``.
    A fixture IS expected to differ, so every one of these tests fails by
    design; the failure (and the stdout report) is the deliverable, listing
    every changed property with its old and new value.

    The failure also cross-checks the changed paths against
    ``EXPECTED_DIFFS`` so a fixture that silently lost one of its mutations
    (or picked up an extra one) is called out by name."""

    def _report(self, cat):
        diffs = diff_values.diff_files(
            str(SRD / (cat + ".json")),
            str(FIXTURES / (cat + ".json")),
        )
        header = (
            "{} difference(s) between {} (original) and fixtures/{} (fixture):".format(
                len(diffs), cat + ".json", cat + ".json"
            )
        )
        return diffs, header + "\n" + "\n".join(diff_values.format_diffs(diffs))


def _install_fixture_tests():
    for cat in CATEGORIES:

        def make(cat=cat):
            def test(self):
                fixture = FIXTURES / (cat + ".json")
                if not fixture.is_file():
                    self.fail("fixture is missing: {}".format(fixture))
                diffs, report = self._report(cat)

                # Always report to stdout, as the task requires.
                print("\n" + report + "\n")

                problems = []
                found = {d["path"] for d in diffs}
                expected = set(EXPECTED_DIFFS[cat])
                if not diffs:
                    problems.append(
                        "no differences at all: the fixture is identical to the original"
                    )
                for path in sorted(expected - found):
                    problems.append(
                        "property never changed by the fixture: {}".format(path)
                    )
                for path in sorted(found - expected):
                    problems.append(
                        "unexpected change not accounted for in the fixture plan: {}".format(
                            path
                        )
                    )

                self.fail(
                    "fixture diff for {}:\n\n{}\n\nproblems:\n{}".format(
                        cat, report, "\n".join("  - " + p for p in problems)
                    )
                )

            test.__name__ = "test_diff_" + cat
            test.__doc__ = (
                "Diff {} against fixtures/{}; report every difference to "
                "stdout and FAIL, since the fixture is intentionally "
                "modified (one obvious change per property).".format(cat, cat)
            )
            return test

        setattr(FixtureDiffTest, "test_diff_" + cat, make())


_install_fixture_tests()


if __name__ == "__main__":
    unittest.main()
