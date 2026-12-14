# this_file: tests/_kerning_tools_originals.py
"""Pure functions of the Scriptmix scripts Kerning Browser and Kerning Batch absorb, extracted verbatim.

Generated with ``ast`` from Scriptmix origin/main 25c86b4 (``git show origin/main:Scripts/Kerning/<tool>.py``),
not retyped. Each entry is ``(names, sha256 of the joined source, source)``; the parity tests compare the
ported bodies with these (AST equality) and run both on the same fakes.
"""

ORIGINALS = {
    "Pair List Browser": (
        ("matches", "filtered", "export_csv"),
        "b15a715627fe56812a7778199bc3c6dcca22803f11630d00910bbe11a72fafe8",
        "def matches(pair: tuple[str, str], text: str) -> bool:\n"
        '    """Filter rule: substring of either side; \'=name\' must equal a whole side."""\n'
        "    text = text.strip()\n"
        "    if not text:\n"
        "        return True\n"
        '    if text.startswith("="):\n'
        "        return text[1:] in pair\n"
        "    return any(text in side for side in pair)\n"
        "\n"
        "\n"
        "def filtered(\n"
        "    pairs: dict[tuple[str, str], float], text: str\n"
        ") -> list[tuple[str, str, float]]:\n"
        '    """Return matching explicit pairs in stable name order."""\n'
        "    return sorted((l, r, v) for (l, r), v in pairs.items() if matches((l, r), text))\n"
        "\n"
        "\n"
        "def export_csv(\n"
        "    rows: list[tuple[str, str, float]], master: str, path: str | pathlib.Path\n"
        ") -> int:\n"
        '    """Write left,right,value,master rows; returns the number of pairs written."""\n'
        '    with pathlib.Path(path).open("w", newline="", encoding="utf-8") as handle:\n'
        "        writer = csv.writer(handle)\n"
        '        writer.writerow(["left", "right", "value", "master"])\n'
        "        for left, right, value in rows:\n"
        '            writer.writerow([left, right, f"{value:g}", master])\n'
        "    return len(rows)\n",
    ),
    "Classes Browser": (
        ("SIDES", "pairs_using", "matches"),
        "0d6a02df7f5d98628ce71c0f40d4b1cd39745d88459d71068f0fd8b84df83a45",
        'SIDES = {"KernLeft": "left", "KernRight": "right", "KernBothSide": "both"}\n'
        "\n"
        "\n"
        "def pairs_using(package: Any, masters: list[str], name: str) -> dict:\n"
        '    """{(left, right): {master: value}} for pairs with @name on either side."""\n'
        '    tag, rows = "@" + name, {}\n'
        "    for master in masters:\n"
        "        for (left, right), value in kerning_pairs(package, master).items():\n"
        "            if tag in {left, right}:\n"
        "                rows.setdefault((left, right), {})[master] = value\n"
        "    return rows\n"
        "\n"
        "\n"
        "def matches(name: str, members: list[str], text: str) -> bool:\n"
        '    """Class name contains the text (any case), or a member is exactly the text (glyph names are case-sensitive)."""\n'
        "    text = text.strip()\n"
        "    return not text or text.lower() in name.lower() or text in members\n",
    ),
    "Missing Pairs": (
        ("parse_glyphs", "covered", "missing"),
        "353b5c2c676738da47ef7fe6d5db1f99083039420784d850b20fe23c7776970c",
        "def parse_glyphs(text: str, package: Any, members: dict[str, list[str]]) -> list[str]:\n"
        "    \"\"\"Glyph names from 'names', 'characters' and '@class' tokens, unique, in order.\"\"\"\n"
        "    out = []\n"
        "    for token in text.split():\n"
        '        if token.startswith("@") and token[1:] in members:\n'
        "            names = members[token[1:]]\n"
        "        elif package.findName(token) is not None:\n"
        "            names = [token]\n"
        "        else:\n"
        "            names = [\n"
        "                g.name\n"
        "                for g in (package.findUnicode(ord(c)) for c in token)\n"
        "                if g is not None\n"
        "            ]\n"
        "        out += [n for n in names if n not in out]\n"
        "    return out\n"
        "\n"
        "\n"
        "def covered(\n"
        "    pairs: dict[tuple[str, str], float],\n"
        "    left_classes: dict[str, list[str]],\n"
        "    right_classes: dict[str, list[str]],\n"
        "    left: str,\n"
        "    right: str,\n"
        ") -> bool:\n"
        '    """Report explicit glyph/class coverage, including pairs stored with zero.\n'
        "\n"
        "    Class indexes contain only classes allowed on their respective pair side.\n"
        "    Any explicit combination of the glyph and its applicable classes covers it.\n"
        '    """\n'
        "    lefts = [left, *left_classes.get(left, [])]\n"
        "    rights = [right, *right_classes.get(right, [])]\n"
        "    return any((a, b) in pairs for a in lefts for b in rights)\n"
        "\n"
        "\n"
        "def missing(\n"
        "    package: Any, master: str, lefts: list[str], rights: list[str]\n"
        ") -> list[tuple[str, str]]:\n"
        '    """Return uncovered left/right Cartesian-product pairs in input order.\n'
        "\n"
        "    Read the native FontLab package on the named master without switching it.\n"
        "    A glyph pair or applicable class pair, even with a zero value, covers a pair.\n"
        '    """\n'
        "    pairs = kerning_pairs(package, master)\n"
        "    left_classes, right_classes, _ = class_lists(package, master)\n"
        "    return [\n"
        "        (l, r)\n"
        "        for l in lefts\n"
        "        for r in rights\n"
        "        if not covered(pairs, left_classes, right_classes, l, r)\n"
        "    ]\n",
    ),
    "Compare Masters": (
        ("table", "flags"),
        "3240a105496ab89c6870223cc3be402d8cdf420c92f73eb5cf21be67b4ef277b",
        "def table(\n"
        "    package: Any, masters: list[str]\n"
        ") -> dict[tuple[str, str], list[float | None]]:\n"
        '    """{(left, right): [value or None per master]} sorted by pair."""\n'
        "    per_master = [kerning_pairs(package, m) for m in masters]\n"
        "    keys = sorted(set().union(*per_master)) if per_master else []\n"
        "    return {k: [p.get(k) for p in per_master] for k in keys}\n"
        "\n"
        "\n"
        "def flags(values: list[float | None], threshold: float) -> list[str]:\n"
        "    \"\"\"Reasons a row looks inconsistent: 'sign', 'missing', 'jump'.\"\"\"\n"
        "    present = [v for v in values if v is not None]\n"
        "    reasons = []\n"
        "    if any(v < 0 for v in present) and any(v > 0 for v in present):\n"
        '        reasons.append("sign")\n'
        "    if len(present) < len(values):\n"
        '        reasons.append("missing")\n'
        "    if any(abs(b - a) > threshold for a, b in itertools.pairwise(present)):\n"
        '        reasons.append("jump")\n'
        "    return reasons\n",
    ),
    "Kerning Energy Report": (
        ("DETAIL_LIMIT", "side_index", "effective", "energy", "analyze"),
        "8cb8240dc4d13b3c049672542431c4a70aa5081f44edccec91c9fb3e7d3a4542",
        "DETAIL_LIMIT = 200\n"
        "\n"
        "\n"
        "def side_index(groups: dict) -> tuple[dict, dict]:\n"
        '    """Index membership by glyph and pair side once per captured master."""\n'
        "    indexes: tuple[dict, dict] = ({}, {})\n"
        "    for key, (members, mode) in groups.items():\n"
        '        sides = {"KernLeft": (0,), "KernRight": (1,), "KernBothSide": (0, 1)}.get(\n'
        "            mode, ()\n"
        "        )\n"
        "        for side in sides:\n"
        "            for name in dict.fromkeys(members):\n"
        "                indexes[side].setdefault(name, []).append(key)\n"
        "    return indexes\n"
        "\n"
        "\n"
        "def effective(\n"
        "    left: str, right: str, pairs: dict, groups: dict, *, index: tuple | None = None\n"
        ") -> float:\n"
        '    """Resolve one pair; an explicit glyph pair needs no class disambiguation."""\n'
        '    direct = ((left, "glyphMode"), (right, "glyphMode"))\n'
        "    indexes = side_index(groups) if index is None else index\n"
        "    choices = []\n"
        "    for side, name in enumerate((left, right)):\n"
        "        found = indexes[side].get(name, [])\n"
        "        if direct not in pairs and len(found) > 1:\n"
        "            raise ValueError(\n"
        '                f"Ambiguous kerning classes for {name} on side {side + 1}."\n'
        "            )\n"
        '        choices.append([(name, "glyphMode")] + [(key, "groupMode") for key in found])\n'
        "    for a in choices[0]:\n"
        "        for b in choices[1]:\n"
        "            if (a, b) in pairs:\n"
        "                value = float(pairs[a, b])\n"
        "                if not isfinite(value):\n"
        '                    raise ValueError("Kerning values must be finite.")\n'
        "                return value\n"
        "    return 0.0\n"
        "\n"
        "\n"
        "def energy(matrix: Sequence[Sequence[float]]) -> float:\n"
        '    """Return the sum of squared effective values in font units squared."""\n'
        "    return sum(value * value for row in matrix for value in row)\n"
        "\n"
        "\n"
        "def analyze(names: list[str], pairs: dict, groups: dict) -> dict:\n"
        '    """Accumulate totals without storing a square matrix; keep only bad pairs."""\n'
        "    if not names:\n"
        '        raise ValueError("Select glyphs in the Font window first.")\n'
        "    index = side_index(groups)\n"
        "    rows, columns = [0.0] * len(names), [0.0] * len(names)\n"
        "    row_counts, column_counts = [0] * len(names), [0] * len(names)\n"
        "    score, evaluated, kept_count, kept = 0.0, 0, 0, []\n"
        "    for i, left in enumerate(names):\n"
        "        for j, right in enumerate(names):\n"
        "            try:\n"
        "                value = effective(left, right, pairs, groups, index=index)\n"
        "            except ValueError as error:\n"
        "                kept_count += 1\n"
        "                if len(kept) < DETAIL_LIMIT:\n"
        "                    kept.append(\n"
        '                        {"left": left, "right": right, "reason": f"{error} Pair kept."}\n'
        "                    )\n"
        "                continue\n"
        "            score += value * value\n"
        "            evaluated += 1\n"
        "            rows[i] += value\n"
        "            columns[j] += value\n"
        "            row_counts[i] += 1\n"
        "            column_counts[j] += 1\n"
        "    return {\n"
        '        "read_only": True,\n'
        '        "glyphs": names,\n'
        '        "energy": score,\n'
        '        "evaluated_pairs": evaluated,\n'
        '        "kept_pair_count": kept_count,\n'
        '        "kept_pairs": kept,\n'
        '        "independent_spacing_suggestions": [\n'
        "            {\n"
        '                "glyph": name,\n'
        '                "right_sidebearing_delta": rows[i] / row_counts[i]\n'
        "                if row_counts[i]\n"
        "                else None,\n"
        '                "left_sidebearing_delta": columns[i] / column_counts[i]\n'
        "                if column_counts[i]\n"
        "                else None,\n"
        '                "right_sample_count": row_counts[i],\n'
        '                "left_sample_count": column_counts[i],\n'
        "            }\n"
        "            for i, name in enumerate(names)\n"
        "        ],\n"
        '        "usage": "Read-only report. Test one suggestion at a time; remeasure after each spacing change.",\n'
        "    }\n",
    ),
    "Unbundle Punctuation Kerning": (
        ("is_punctuation", "expand", "numeric_problem", "master_problem", "Row"),
        "c21f212f16e40289b901d660833ae274a6d723b107a88174457771e719568b91",
        "def is_punctuation(unicodes: list[int]) -> bool:\n"
        '    """Use Unicode punctuation categories instead of a hard-coded name list."""\n'
        '    return any(category(chr(code)).startswith("P") for code in unicodes)\n'
        "\n"
        "\n"
        "def expand(\n"
        "    pairs: dict, groups: dict, selected: set[str], *, kept: list | None = None\n"
        ") -> dict:\n"
        '    """Materialize affected effective pairs while keeping all explicit overrides."""\n'
        "\n"
        "    def members(side: tuple) -> tuple:\n"
        "        name, mode = side\n"
        '        return (name,) if mode == "glyphMode" else tuple(groups[name][0])\n'
        "\n"
        "    candidates = set()\n"
        "    for a, b in pairs:\n"
        "        lefts, rights = members(a), members(b)\n"
        "        candidates.update(\n"
        "            (left, right) for left in lefts if left in selected for right in rights\n"
        "        )\n"
        "        candidates.update(\n"
        "            (left, right) for left in lefts for right in rights if right in selected\n"
        "        )\n"
        "    indexes: tuple[dict, dict] = ({}, {})\n"
        "    for key, (items, mode) in groups.items():\n"
        '        for side in {"KernLeft": (0,), "KernRight": (1,), "KernBothSide": (0, 1)}.get(\n'
        "            mode, ()\n"
        "        ):\n"
        "            for name in dict.fromkeys(items):\n"
        "                indexes[side].setdefault(name, []).append(key)\n"
        "    changes = {}\n"
        "    for left, right in sorted(candidates):\n"
        '        pair = ((left, "glyphMode"), (right, "glyphMode"))\n'
        "        if pair in pairs:\n"
        "            continue\n"
        "        choices = []\n"
        "        for index, name in enumerate((left, right)):\n"
        "            found = indexes[index].get(name, [])\n"
        "            if len(found) > 1:\n"
        "                if kept is not None:\n"
        "                    kept.append(\n"
        '                        (pair, f"Ambiguous kerning classes for {name}; pair kept")\n'
        "                    )\n"
        "                break\n"
        "            choices.append(\n"
        '                [(name, "glyphMode")] + [(key, "groupMode") for key in found]\n'
        "            )\n"
        "        if len(choices) != 2:\n"
        "            continue\n"
        "        resolved = [\n"
        "            pairs[a, b] for a in choices[0] for b in choices[1] if (a, b) in pairs\n"
        "        ]\n"
        "        if resolved:\n"
        "            changes[pair] = resolved[0]\n"
        "    return changes\n"
        "\n"
        "\n"
        "def numeric_problem(package: Any, master: str, pairs: dict) -> str:\n"
        '    """Match whole-value and persistence checks without private App calls.\n'
        "\n"
        "    Whole-unit, finite and signed32 rules use the public writer helper. The\n"
        "    writer exposes no public range validator, so repeat its small range rule.\n"
        '    """\n'
        "    import fly.ap.kerning.edit.model as values\n"
        "\n"
        "    upm = package.upm\n"
        '    invalid_upm = f"{master}: invalid UPM; master kept"\n'
        "    if isinstance(upm, bool) or not isinstance(upm, (int, float)):\n"
        "        return invalid_upm\n"
        "    try:\n"
        "        upm = float(upm)\n"
        "    except (ValueError, OverflowError):\n"
        "        return invalid_upm\n"
        "    if not isfinite(upm) or upm <= 0:\n"
        "        return invalid_upm\n"
        "    for pair, value in pairs.items():\n"
        '        label = " + ".join(\n'
        '            ("@" if mode == "groupMode" else "") + name for name, mode in pair\n'
        "        )\n"
        "        try:\n"
        "            values.whole_value(value)\n"
        "            if abs(value) > 2 * upm:\n"
        '                raise ValueError(f"outside +/-{2 * upm:g} (twice UPM)")\n'
        "        except (ValueError, OverflowError) as error:\n"
        '            return f"{master}: {label} = {value!r}: {error}; master kept"\n'
        '    return ""\n'
        "\n"
        "\n"
        "def master_problem(package: Any, master: str, pairs: dict, groups: dict) -> str:\n"
        '    """Check the writer\'s value limits and every existing glyph/class pair."""\n'
        "    import fly.ap.kerning.batch as batch\n"
        "\n"
        "    problem = numeric_problem(package, master, pairs)\n"
        "    if problem:\n"
        "        return problem\n"
        "    for pair in pairs:\n"
        "        try:\n"
        "            batch.validate_pair(package, master, pair, groups=groups)\n"
        "        except ValueError as error:\n"
        '            classes = [f"@{name}" for name, mode in pair if mode == "groupMode"]\n'
        '            label = "class " + ", ".join(classes) if classes else "glyph pair"\n'
        '            return f"{master}: {label}: {error}; master kept"\n'
        '    return ""\n'
        "\n"
        "\n"
        "@dataclass(frozen=True)\n"
        "class Row:\n"
        '    """One explicit exception or a named kept-selection message."""\n'
        "\n"
        "    master: str\n"
        "    pair: tuple\n"
        "    value: float = 0\n"
        '    note: str = ""\n',
    ),
    "Copy Between Masters": (
        ("MODES",),
        "757354b4440a0e2c0dd6b811c883700f1484a8911b36360deaa6e678511c7f78",
        "MODES = [\n"
        '    ("Replace all pairs", "replace"),\n'
        '    ("Add missing pairs only", "missing"),\n'
        '    ("Overwrite matching pairs, keep others", "matching"),\n'
        "]\n",
    ),
}
