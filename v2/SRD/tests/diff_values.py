"""Deep JSON value-diff tool for the SRD data files.

Usage:
    python3 diff_values.py ORIGINAL MODIFIED

Walks two parsed JSON documents in lock-step and reports every value that
differs, to stdout:

* ``[value]``   same-shape scalar (string / number / boolean) that changed
* ``[type]``    a value whose kind changed (e.g. string -> number, object ->
                list); the subtree below it is reported as one type change
* ``[added]``   a key/index present only in the modified document
* ``[removed]`` a key/index present only in the original document

Exit status: 0 when the documents agree in value, 1 when any difference is
reported, 2 on a usage error.

Two conventions, both deliberately chosen for this data set:

* JSON numbers compare **numerically** (``4 == 4.0``), so a value serialized
  as an integer in one file and a float in another is NOT a difference. This
  is what lets ``<cat>.json`` vs ``<cat>.min.json`` report zero differences
  (the two variants differ only in whitespace). Booleans are never compared
  as numbers.
* List elements are compared **positionally**; a length change surfaces as a
  run of ``[added]``/``[removed]`` index differences plus value differences
  for the overlapping part. (SRD lists are positional data — ability scores,
  license clauses, pack contents — not sets.)
"""

import json
import sys


def _kind(value):
    """Kind bucket used to decide how two values are compared."""
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "num"
    if isinstance(value, str):
        return "str"
    if isinstance(value, dict):
        return "dict"
    if isinstance(value, list):
        return "list"
    return type(value).__name__  # e.g. "NoneType"


def deep_diff(original, modified, path="$"):
    """Return a list of difference records ``{kind, path, base, other}``.

    ``path`` is a JSONPath-style pointer starting at ``$``. An empty list
    means the two documents hold identical values.
    """
    kind_a, kind_b = _kind(original), _kind(modified)
    if kind_a != kind_b:
        return [{"kind": "type", "path": path, "base": original, "other": modified}]

    if kind_a == "dict":
        diffs = []
        for key, value in original.items():
            if key not in modified:
                diffs.append(
                    {
                        "kind": "removed",
                        "path": "{}.{}".format(path, key),
                        "base": value,
                        "other": None,
                    }
                )
            else:
                diffs.extend(deep_diff(value, modified[key], "{}.{}".format(path, key)))
        for key, value in modified.items():
            if key not in original:
                diffs.append(
                    {
                        "kind": "added",
                        "path": "{}.{}".format(path, key),
                        "base": None,
                        "other": value,
                    }
                )
        return diffs

    if kind_a == "list":
        diffs = []
        for i, item in enumerate(original):
            if i >= len(modified):
                diffs.append(
                    {
                        "kind": "removed",
                        "path": "{}[{}]".format(path, i),
                        "base": item,
                        "other": None,
                    }
                )
            else:
                diffs.extend(deep_diff(item, modified[i], "{}[{}]".format(path, i)))
        for i in range(len(original), len(modified)):
            diffs.append(
                {
                    "kind": "added",
                    "path": "{}[{}]".format(path, i),
                    "base": None,
                    "other": modified[i],
                }
            )
        return diffs

    # Scalars: string, number, boolean. Numbers compare numerically.
    if original != modified:
        return [{"kind": "value", "path": path, "base": original, "other": modified}]
    return []


def diff_files(original_path, modified_path):
    with open(original_path, encoding="utf-8") as handle:
        original = json.load(handle)
    with open(modified_path, encoding="utf-8") as handle:
        modified = json.load(handle)
    return deep_diff(original, modified)


def _fmt(value):
    if value is None:
        return "(absent)"
    if isinstance(value, str):
        text = json.dumps(value, ensure_ascii=False)
        return text if len(text) <= 64 else text[:61] + "..."
    text = repr(value)
    return text if len(text) <= 64 else text[:61] + "..."


def format_diffs(diffs):
    """Render difference records as human-readable stdout lines."""
    lines = []
    for diff in diffs:
        kind = diff["kind"]
        if kind == "type":
            lines.append(
                "  [type]    {}: {} ({}) -> {} ({})".format(
                    diff["path"],
                    _fmt(diff["base"]),
                    _kind(diff["base"]),
                    _fmt(diff["other"]),
                    _kind(diff["other"]),
                )
            )
        elif kind == "value":
            lines.append(
                "  [value]   {}: {} -> {}".format(
                    diff["path"], _fmt(diff["base"]), _fmt(diff["other"])
                )
            )
        elif kind == "added":
            lines.append(
                "  [added]   {}: (absent) -> {}".format(
                    diff["path"], _fmt(diff["other"])
                )
            )
        else:  # removed
            lines.append(
                "  [removed] {}: {} -> (absent)".format(
                    diff["path"], _fmt(diff["base"])
                )
            )
    return lines


def main(argv):
    if len(argv) != 3:
        print(__doc__.strip())
        return 2
    diffs = diff_files(argv[1], argv[2])
    if diffs:
        print(
            "{} difference(s) between {} (original) and {} (modified):".format(
                len(diffs), argv[1], argv[2]
            )
        )
        print("\n".join(format_diffs(diffs)))
        return 1
    print(
        "NO DIFFERENCES: {} and {} contain identical values.".format(argv[1], argv[2])
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
