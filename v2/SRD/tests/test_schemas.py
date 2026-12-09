"""Schema tests for the v2/SRD JSON data files.

Each of the 16 categories ships in two byte-identical forms,
``<category>.json`` and ``<category>.min.json``. Both forms must satisfy the
same structural rules, so every test validates both variants.

Design contract (per the task):

* **Content-agnostic.** No test hard-codes the *values* of any field (no known
  alignment names, no spell-name list, no rarity/type vocabularies, no specific
  record keys like ``Breastplate``). Only the *shape* of the data is asserted.
* **Strict in form, type, and assumed constraints.**
  - Top-level and per-record **key sets are exact**: every required key must
    be present **and** no additional key may appear. Every key comparison is
    a full set equality (``set(record) == set(required)``), never a subset
    check like ``all(key in required for key in record)``.
  - Every field has a precise JSON type: string, integer, number, boolean, list
    or object. Booleans are never accepted where an integer is expected.
  - Nothing a schema caller would rely on is ``null``.
  - A small set of assumed value constraints is enforced:
    prices / weights / costs are non-negative, and a magic item's ``charges``
    never exceeds its ``maxCharges``.
* **No length constraints.** No string is required to be non-empty (many fields
  are legitimately ``""``) and no collection is required to have a minimum or
  exact number of items. Only the *element* types and *key* shapes of lists and
  objects are checked.

The suite reads exactly 32 data files (16 categories x 2 suffixes) from a
single data directory and nothing else. It uses only the Python standard
library.

The data directory is an *input*, not an assumption. It is resolved, in
priority order, to:

1. The first positional argument when the module is run directly and that
   argument is an existing directory:
       python3 test_schemas.py /path/to/srd_data
   (a positional argument that is a test selector rather than a directory is
   left for unittest); or
2. The ``SRD_DATA_DIR`` environment variable:
       SRD_DATA_DIR=/path/to/srd_data python3 -m unittest test_schemas
   (this is the form the Makefile/CI can target without argv ambiguity); or
3. The default: the parent of this tests/ directory (``v2/SRD``).
"""

import json
import os
import unittest
from pathlib import Path

# Default data directory: the parent of this tests/ directory (v2/SRD).
DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent

# Populated (only) when the module is run directly with a data-directory arg.
_CLI_DATA_DIR = None

SUFFIXES = (".json", ".min.json")


def set_data_dir(directory):
    """Override the data directory from a direct CLI invocation."""
    global _CLI_DATA_DIR
    _CLI_DATA_DIR = Path(directory)


def data_dir():
    """Resolve the data directory: CLI override > $SRD_DATA_DIR > default."""
    if _CLI_DATA_DIR is not None:
        return _CLI_DATA_DIR
    env = os.environ.get("SRD_DATA_DIR")
    if env:
        return Path(env)
    return DEFAULT_DATA_DIR


# --------------------------------------------------------------------------- #
# Shared checkers
# --------------------------------------------------------------------------- #


def _is_number(value):
    """JSON number: int or float, but never a bool (bool subclasses int)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_int(value):
    """Strict integer (excludes bool and float)."""
    return type(value) is int


class BaseSchemaTest(unittest.TestCase):
    """Common machinery: locating files, unpacking the envelope, and the
    primitive field assertions used by every category test below."""

    #: base name of the category, e.g. ``"spells"``
    category = None
    #: whether the file carries a ``license`` envelope (all but backpacks do)
    licensed = True

    # -- file handling ----------------------------------------------------- #
    def data_dir(self):
        return data_dir()

    def path(self, suffix):
        return self.data_dir() / (self.category + suffix)

    def load(self, suffix):
        with self.path(suffix).open(encoding="utf-8") as handle:
            return json.load(handle)

    # -- envelope ---------------------------------------------------------- #
    def _check_licensed_envelope(self, data, ctx):
        self.assertIsInstance(data, dict, ctx + ": top level not an object")
        self.assertEqual(
            sorted(data.keys()),
            ["license", "values"],
            ctx + ": top-level keys must be exactly {license, values}",
        )
        license_block = data["license"]
        self.assertIsInstance(license_block, dict, ctx + ".license not an object")
        self.assertEqual(
            sorted(license_block.keys()),
            ["license"],
            ctx + ".license keys must be exactly {license}",
        )
        license_text = license_block["license"]
        self.assertIsInstance(license_text, list, ctx + ".license.license not a list")
        for i, line in enumerate(license_text):
            self.assertIsInstance(
                line, str, ctx + ".license.license[{}] not a string".format(i)
            )
        return data["values"]

    def _check_unlicensed_envelope(self, data, ctx):
        self.assertIsInstance(data, dict, ctx + ": top level not an object")
        self.assertEqual(
            sorted(data.keys()),
            ["values"],
            ctx + ": top-level keys must be exactly {values}",
        )
        return data["values"]

    def _envelope(self, data, ctx):
        return (
            self._check_licensed_envelope(data, ctx)
            if self.licensed
            else self._check_unlicensed_envelope(data, ctx)
        )

    # -- primitive field assertions -------------------------------------- #
    def assert_str(self, value, ctx):
        self.assertIsInstance(
            value, str, ctx + " is not a string (got {})".format(type(value).__name__)
        )

    def assert_bool(self, value, ctx):
        self.assertIs(
            type(value),
            bool,
            ctx + " is not a boolean (got {})".format(type(value).__name__),
        )

    def assert_int(self, value, ctx):
        self.assertTrue(
            _is_int(value),
            ctx + " is not an integer (got {})".format(type(value).__name__),
        )

    def assert_nonneg_int(self, value, ctx):
        self.assert_int(value, ctx)
        self.assertGreaterEqual(value, 0, ctx + " is negative")

    def assert_number(self, value, ctx):
        self.assertTrue(
            _is_number(value),
            ctx + " is not a number (got {})".format(type(value).__name__),
        )

    def assert_nonneg_number(self, value, ctx):
        self.assert_number(value, ctx)
        self.assertGreaterEqual(value, 0, ctx + " is negative")

    def assert_str_list(self, value, ctx):
        self.assertIsInstance(value, list, ctx + " is not a list")
        for i, item in enumerate(value):
            self.assertIsInstance(item, str, ctx + "[{}] is not a string".format(i))

    def assert_ability_scores(self, value, ctx):
        self.assertIsInstance(value, list, ctx + " is not a list")
        for i, score in enumerate(value):
            item = ctx + "[{}]".format(i)
            self.assertIsInstance(score, dict, item + " is not an object")
            self.assertEqual(
                sorted(score.keys()),
                ["name", "value"],
                item + " keys must be exactly {name, value}",
            )
            self.assert_str(score["name"], item + ".name")
            self.assert_nonneg_int(score["value"], item + ".value")

    def assert_level_union(self, value, ctx):
        """``features.level`` is either a non-negative integer or a string."""
        if isinstance(value, str):
            return
        self.assert_nonneg_int(value, ctx)

    # -- record helper ---------------------------------------------------- #
    def check_record(self, record, spec, ctx):
        """Validate one object against ``spec``: a {field: tag} mapping.
        Each field is checked by its tag (see ``_TAGS``).

        Key-set rule: **full equality** (``set(record) == set(spec)``).
        This rejects BOTH missing required fields and unexpected additional
        fields — it is deliberately not a subset check such as
        ``all(key in spec for key in record)`` (which would let extras in)
        nor ``all(key in record for key in spec)`` (which would miss extras)."""
        self.assertIsInstance(record, dict, ctx + " is not an object")
        self.assertEqual(
            sorted(record.keys()),
            sorted(spec.keys()),
            ctx
            + " keys must be exactly the schema's keys; {} do not match {}".format(
                sorted(record.keys()), sorted(spec.keys())
            ),
        )
        for field, tag in spec.items():
            checker = self._TAGS[tag]
            checker(self, record[field], ctx + "." + field)

    _TAGS = {
        "s": assert_str,
        "b": assert_bool,
        "i": assert_int,
        "ni": assert_nonneg_int,
        "n": assert_number,
        "nn": assert_nonneg_number,
        "is": assert_str_list,
        "abs": assert_ability_scores,
        "lvl": assert_level_union,
    }

    # -- runner ----------------------------------------------------------- #
    def run_category(self):
        for suffix in SUFFIXES:
            with self.subTest(variant=suffix):
                path = self.path(suffix)
                self.assertTrue(
                    path.is_file(), "expected file is missing: {}".format(path)
                )
                data = self.load(suffix)
                values = self._envelope(data, suffix)
                self.check_values(values, suffix)

    def check_values(self, values, ctx):
        raise NotImplementedError


# --------------------------------------------------------------------------- #
# Collection-shaped categories: values = { <subkey>: [str, ...] }
# --------------------------------------------------------------------------- #


class CollectionTest(BaseSchemaTest):
    """A category whose ``values`` is a single named list of strings. The
    subkey is fixed per category (structural, not content)."""

    subkey = None

    def check_values(self, values, ctx):
        self.assertIsInstance(values, dict, ctx + ": values not an object")
        self.assertEqual(
            sorted(values.keys()),
            [self.subkey],
            ctx + ": values keys must be exactly {{{}}}".format(self.subkey),
        )
        self.assert_str_list(values[self.subkey], ctx + "." + self.subkey)


class TestAlignments(CollectionTest):
    category = "alignments"
    subkey = "alignments"

    def test_schema(self):
        self.run_category()


class TestLanguages(CollectionTest):
    category = "languages"
    subkey = "languages"

    def test_schema(self):
        self.run_category()


class TestTools(CollectionTest):
    category = "tools"
    subkey = "tools"

    def test_schema(self):
        self.run_category()


# --------------------------------------------------------------------------- #
# Flat-record categories: values = { <name>: record, ... }
# --------------------------------------------------------------------------- #


class FlatRecordTest(BaseSchemaTest):
    """A category whose ``values`` is a dict of named records (keys are
    content and not asserted); every record must match ``SPEC`` exactly."""

    SPEC = {}

    def check_values(self, values, ctx):
        self.assertIsInstance(values, dict, ctx + ": values not an object")
        for name, record in values.items():
            self.check_record(record, self.SPEC, ctx + "[{}]".format(name))


class TestArmor(FlatRecordTest):
    category = "armor"
    SPEC = {
        "armorClass": "i",
        "currencyDenomination": "s",
        "description": "s",
        "name": "s",
        "price": "nn",
        "stealth": "s",
        "strMin": "s",
        "type": "s",
        "weight": "nn",
    }

    def test_schema(self):
        self.run_category()


class TestConditions(FlatRecordTest):
    category = "conditions"
    SPEC = {
        "description": "s",
        "name": "s",
    }

    def test_schema(self):
        self.run_category()


class TestFeats(FlatRecordTest):
    category = "feats"
    SPEC = {
        "description": "s",
        "name": "s",
    }

    def test_schema(self):
        self.run_category()


class TestItems(FlatRecordTest):
    category = "items"
    SPEC = {
        "cost": "nn",
        "currencyDenomination": "s",
        "description": "s",
        "name": "s",
        "weight": "nn",
    }

    def test_schema(self):
        self.run_category()


class TestProficiencies(FlatRecordTest):
    category = "proficiencies"
    SPEC = {
        "description": "s",
        "name": "s",
        "type": "s",
    }

    def test_schema(self):
        self.run_category()


class TestTraits(FlatRecordTest):
    category = "traits"
    SPEC = {
        "description": "s",
        "name": "s",
        "race": "s",
    }

    def test_schema(self):
        self.run_category()


class TestWeapons(FlatRecordTest):
    category = "weapons"
    SPEC = {
        "currencyDenomination": "s",
        "damage": "s",
        "damageType": "s",
        "handedness": "s",
        "name": "s",
        "price": "nn",
        "proficiency": "s",
        "property": "s",
        "range": "s",
        "type": "s",
        "weight": "nn",
    }

    def test_schema(self):
        self.run_category()


class TestSpells(FlatRecordTest):
    category = "spells"
    SPEC = {
        "castingTime": "s",
        "components": "s",
        "damage": "s",
        "damageType": "s",
        "description": "s",
        "duration": "s",
        "isRitual": "b",
        "level": "ni",
        "materialComponents": "s",
        "name": "s",
        "range": "s",
        "school": "s",
        "spellSaveAttribute": "s",
        "type": "s",
    }

    def test_schema(self):
        self.run_category()


# --------------------------------------------------------------------------- #
# Special record shapes
# --------------------------------------------------------------------------- #


class TestBackpacks(BaseSchemaTest):
    """No ``license`` envelope. ``values`` maps each pack name (content, not
    asserted) to a list of items; each item is exactly ``{count:int, name:str}``."""

    category = "backpacks"
    licensed = False

    def check_values(self, values, ctx):
        self.assertIsInstance(values, dict, ctx + ": values not an object")
        for pack, items in values.items():
            self.assertIsInstance(items, list, ctx + ".[{}] is not a list".format(pack))
            for i, item in enumerate(items):
                self.check_record(
                    item,
                    {"count": "ni", "name": "s"},
                    ctx + ".[{}][{}]".format(pack, i),
                )

    def test_schema(self):
        self.run_category()


class TestMagicItems(BaseSchemaTest):
    """Flat records plus a cross-field invariant: ``charges <= maxCharges``."""

    category = "magic_items"
    SPEC = {
        "charges": "ni",
        "description": "s",
        "maxCharges": "ni",
        "name": "s",
        "rarity": "s",
        "requiresAttunement": "b",
        "type": "s",
        "weight": "ni",
    }

    def check_values(self, values, ctx):
        self.assertIsInstance(values, dict, ctx + ": values not an object")
        for name, record in values.items():
            self.check_record(record, self.SPEC, ctx + "[{}]".format(name))
            self.assertLessEqual(
                record["charges"],
                record["maxCharges"],
                ctx
                + "[{}]: charges ({}) exceeds maxCharges ({})".format(
                    name, record["charges"], record["maxCharges"]
                ),
            )

    def test_schema(self):
        self.run_category()


class TestMonsters(BaseSchemaTest):
    """Flat records with an ``abilityScores`` list of ``{name, value}``."""

    category = "monsters"
    SPEC = {
        "abilityScores": "abs",
        "alignment": "s",
        "armorClass": "i",
        "challenge": "s",
        "conditionImmunities": "s",
        "damageImmunities": "s",
        "damageResistances": "s",
        "damageVulnerabilities": "s",
        "description": "s",
        "experience": "ni",
        "hitPoints": "s",
        "languages": "s",
        "maxHitPoints": "ni",
        "name": "s",
        "savingThrows": "s",
        "senses": "s",
        "size": "s",
        "skills": "s",
        "speed": "s",
        "type": "s",
    }

    def check_values(self, values, ctx):
        self.assertIsInstance(values, dict, ctx + ": values not an object")
        for name, record in values.items():
            self.check_record(record, self.SPEC, ctx + "[{}]".format(name))

    def test_schema(self):
        self.run_category()


class TestFeatures(BaseSchemaTest):
    """``values`` is a LIST of records (not a dict). Each record has a
    ``level`` that is either a non-negative integer or a string, and a
    ``parents`` list of strings."""

    category = "features"
    SPEC = {
        "characterClass": "s",
        "choices": "ni",
        "description": "s",
        "displayName": "s",
        "id": "s",
        "level": "lvl",
        "name": "s",
        "parents": "is",
    }

    def check_values(self, values, ctx):
        self.assertIsInstance(values, list, ctx + ": values not a list")
        for i, record in enumerate(values):
            self.check_record(record, self.SPEC, ctx + "[{}]".format(i))

    def test_schema(self):
        self.run_category()


class TestTraps(FlatRecordTest):
    category = "traps"
    SPEC = {
        "activeElements": "s",
        "constantElements": "s",
        "countermeasure": "s",
        "description": "s",
        "dynamicElements": "s",
        "effect": "s",
        "initiative": "s",
        "isActive": "b",
        "level": "s",
        "name": "s",
        "threat": "s",
        "trigger": "s",
    }

    def test_schema(self):
        self.run_category()


if __name__ == "__main__":
    import sys

    # Support `python3 test_schemas.py <data-dir> [selectors...]`. The first
    # argument is a data directory only if it names an existing directory;
    # otherwise it is a unittest selector and the default directory applies.
    args = sys.argv[1:]
    if args and Path(args[0]).is_dir():
        set_data_dir(args[0])
        sys.argv = [sys.argv[0]] + args[1:]
    unittest.main()
