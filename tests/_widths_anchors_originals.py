# this_file: tests/_widths_anchors_originals.py
"""The 12 Scriptmix scripts Advance Widths and Anchor Transfer absorb: file hashes and verbatim pure functions.

Generated with ``ast`` from Scriptmix origin/main 25c86b4 (``git show origin/main:<path>``), not retyped.
Each entry is ``(path, sha256 of the whole file, names, source of those functions)``; the parity tests
compare the ported bodies with these (AST equality). Scripts with no pure function (thin launchers or
dialog-only code) have empty names; their behaviour is covered by tests of the reused backend.
"""

ORIGINALS = {
    "Width Table": (
        "Scripts/Metrics/Width Table.py",
        "90161123b9eba41209b1ca1336371d7c23af2e69bae764d8dff59ffe08bd4458",
        (),
        "",
    ),
    "Round Advances": (
        "Scripts/Metrics/Round Advances.py",
        "66cc77b0ba02e46a696b0464a078d181fd6ca6604671cdcf5efe26f59a0a1c49",
        ("rounded", "round_planner"),
        (
            "def rounded(width: float, step: int, direction: str) -> int:\n"
            '    """Return width as a multiple of step. A half goes up for "nearest"."""\n'
            '    if direction == "up":\n'
            "        return int(math.ceil(width / step) * step)\n"
            '    if direction == "down":\n'
            "        return int(math.floor(width / step) * step)\n"
            "    return int(math.floor(width / step + 0.5) * step)\n"
            "\n"
            "\n"
            "def round_planner(step: int, direction: str) -> metrics_panel.Planner:\n"
            '    """Return the planner. It changes the advance only, never the outline."""\n'
            "\n"
            "    def plan(layer: Any, master: str) -> metrics_panel.LayerPlan:\n"
            "        width = layer.advanceWidth\n"
            "        new = rounded(width, step, direction)\n"
            "        return metrics_panel.make_plan(\n"
            '            layer, 0, new, (f"{width:g}", str(new), f"{new - width:+g}")\n'
            "        )\n"
            "\n"
            "    return plan\n"
        ),
    ),
    "Scale Advances": (
        "Scripts/Metrics/Scale Advances.py",
        "8df2c4722b7b5aaedf41da3626cc6a438f8dc61713aa30178ae733b179ec7364",
        ("scaled", "scale_planner"),
        (
            "def scaled(width: float, percent: float) -> tuple[int, int]:\n"
            '    """Return the new width and the outline shift for a scale in percent.\n'
            "\n"
            "    The shift is half of the width change, cut toward zero. The right\n"
            "    sidebearing takes the odd unit.\n"
            '    """\n'
            "    new_width = metrics_panel.unit(width * percent / 100.0)\n"
            "    return new_width, int((new_width - metrics_panel.unit(width)) / 2)\n"
            "\n"
            "\n"
            "def scale_planner(percent: float) -> metrics_panel.Planner:\n"
            '    """Return the planner for one percentage."""\n'
            "\n"
            "    def plan(layer: Any, master: str) -> metrics_panel.LayerPlan:\n"
            "        width = layer.advanceWidth\n"
            "        new_width, dx = scaled(width, percent)\n"
            "        return metrics_panel.make_plan(\n"
            '            layer, dx, new_width, (f"{width:g}", str(new_width), f"{dx:+d}")\n'
            "        )\n"
            "\n"
            "    return plan\n"
        ),
    ),
    "Tabular Width": (
        "Scripts/Metrics/Tabular Width.py",
        "15438d3983d0542075caf940af3e4231c56ebe2b3f1f94728e429b52be9f63b5",
        ("target_widths", "tabular_planner"),
        (
            "def target_widths(\n"
            "    glyphs: list[Any], masters: list[str], mode: str, fixed: int\n"
            ") -> dict[str, int]:\n"
            '    """Map master to the shared width: the widest advance of the group, or the fixed value."""\n'
            '    if mode == "fixed":\n'
            "        return dict.fromkeys(masters, fixed)\n"
            "    widest: dict[str, int] = {}\n"
            "    for glyph in glyphs:\n"
            "        for master, layer in metrics_panel.master_layers(glyph, masters).items():\n"
            "            widest[master] = max(\n"
            "                widest.get(master, 0), metrics_panel.unit(layer.advanceWidth)\n"
            "            )\n"
            "    return widest\n"
            "\n"
            "\n"
            "def tabular_planner(widths: dict[str, int]) -> metrics_panel.Planner:\n"
            '    """Return the planner. widths maps master name to the shared width."""\n'
            "\n"
            "    def plan(layer: Any, master: str) -> metrics_panel.LayerPlan | str:\n"
            "        edges = metrics_panel.ink_edges(layer)\n"
            "        if edges is None:\n"
            '            return "empty (no outline)"\n'
            "        new_width = widths[master]\n"
            "        lsb = metrics_panel.unit(edges[0])\n"
            "        new_lsb = (new_width - (metrics_panel.unit(edges[1]) - lsb)) // 2\n"
            "        cells = (\n"
            '            f"{metrics_panel.unit(layer.advanceWidth)}",\n'
            '            f"{new_width}",\n'
            '            f"{lsb}",\n'
            '            f"{new_lsb}",\n'
            "        )\n"
            "        return metrics_panel.make_plan(layer, new_lsb - lsb, new_width, cells)\n"
            "\n"
            "    return plan\n"
        ),
    ),
    "Check Tabular Widths": (
        "Scripts/Metrics/Check Tabular Widths.py",
        "12038e43a8cdc63c5fc5a7fbf68f8dcaa2db65f5fd56aeb0944df1ea6d34991f",
        (),
        "",
    ),
    "Zero-Width Marks": (
        "Scripts/Metrics/Zero-Width Marks.py",
        "91427e4c40ca6dac96b0c13b2771417910929edcb580e588198a1baff6d1700d",
        ("is_mark", "glyph_unicodes", "zero_planner"),
        (
            "def is_mark(glyph: Any, unicodes: Any = ()) -> bool:\n"
            '    """True for a name that ends in "comb" or any code point of category Mn or Me.\n'
            "\n"
            "    ``flGlyph`` has no Unicode binding; callers pass\n"
            "    ``package.fgPackage[str(glyph.name)].unicodes`` (as App ``glyphs.identity.read``).\n"
            '    """\n'
            '    if glyph.name.split(".")[0].endswith("comb"):\n'
            "        return True\n"
            "    return any(\n"
            "        0 <= int(code) <= MAX_CODE_POINT\n"
            "        and unicodedata.category(chr(int(code))) in MARK_CATEGORIES\n"
            "        for code in unicodes\n"
            "    )\n"
            "\n"
            "\n"
            "def glyph_unicodes(package: Any, glyph: Any) -> Any:\n"
            '    """Return the glyph\'s code points from FontGate. Refuse a glyph FontGate lacks."""\n'
            "    entry = package.fgPackage[str(glyph.name)]\n"
            "    if entry is None:\n"
            "        raise ValueError(\n"
            '            f"Cannot read Unicode values for {glyph.name}: it has no FontGate glyph."\n'
            '            " Clear Only combining marks, or save and reopen the font."\n'
            "        )\n"
            "    return entry.unicodes\n"
            "\n"
            "\n"
            "def zero_planner(placement: str) -> metrics_panel.Planner:\n"
            '    """Return the planner. The new advance is always 0."""\n'
            "\n"
            "    def plan(layer: Any, master: str) -> metrics_panel.LayerPlan:\n"
            "        width = metrics_panel.unit(layer.advanceWidth)\n"
            "        dx = 0\n"
            '        if placement == "hang":\n'
            "            dx = -width\n"
            '        elif placement == "centre":\n'
            "            edges = metrics_panel.ink_edges(layer)\n"
            "            if edges is not None:\n"
            "                dx = -metrics_panel.unit((edges[0] + edges[1]) / 2)\n"
            '        return metrics_panel.make_plan(layer, dx, 0, (f"{width}", "0", f"{dx:+d}"))\n'
            "\n"
            "    return plan\n"
        ),
    ),
    "Width Chart": (
        "Scripts/Masters/Width Chart.py",
        "ceb3ff28466c781fa0129eea8a506dbdb5d9787385b1a072435e8187f69f795e",
        (),
        "",
    ),
    "Copy Anchors From Glyph": (
        "Scripts/Anchors/Copy Anchors From Glyph.py",
        "0965587509f7942c8b55b5a62b425ebffe162bdbcda7859a18c0fe86a1f62aab",
        (),
        "",
    ),
    "Mirror Across Masters": (
        "Scripts/Anchors/Mirror Across Masters.py",
        "12b6534913326199952c8dd7a1406c93c24c3245dd50981139f510649593a5e0",
        ("mirror_changes",),
        (
            "def mirror_changes(\n"
            "    source: Any, target: Any, scale: bool, only_missing: bool\n"
            ") -> list[anchor_writer.Change]:\n"
            '    """Rows to bring `target` in line with `source`. Positions round half up."""\n'
            "    ratio = (\n"
            "        target.advanceWidth / source.advanceWidth\n"
            "        if scale and source.advanceWidth\n"
            "        else 1.0\n"
            "    )\n"
            "    wanted = anchor_writer.duplicated(source, [pin.name for pin in source.anchors])\n"
            "    if wanted:\n"
            "        return anchor_writer.refusal(wanted)\n"
            "    current = anchor_writer.anchor_points(target)\n"
            "    changes: list[anchor_writer.Change] = []\n"
            "    for name, (x, y) in anchor_writer.anchor_points(source).items():\n"
            "        if only_missing and name in current:\n"
            "            continue\n"
            "        new = (anchor_writer.half_up(x * ratio), anchor_writer.half_up(y))\n"
            "        old = current.get(name)\n"
            "        if old is not None and tuple(old) == new:\n"
            "            continue\n"
            "        before = (\n"
            '            "–"\n'
            "            if old is None\n"
            '            else f"{anchor_writer.fmt(old[0])}, {anchor_writer.fmt(old[1])}"\n'
            "        )\n"
            "        changes.append(\n"
            "            anchor_writer.Change(\n"
            '                name, before, f"{new[0]}, {new[1]}", ("set", name, new)\n'
            "            )\n"
            "        )\n"
            "    clash = anchor_writer.duplicated(target, [c.name for c in changes])\n"
            "    return anchor_writer.refusal(clash) if clash else changes\n"
        ),
    ),
    "Copy Anchors Between Fonts": (
        "Scripts/Anchors/Copy Anchors Between Fonts.py",
        "7a0ca8c692ab932510e8ba2b33e3f33589791203f312cfa348d2e5a57f274d21",
        (),
        "",
    ),
    "Derive Anchors From Components": (
        "Scripts/Anchors/Derive Anchors From Components.py",
        "e9a37c38870c7e0c2f6f2294791824a582ca6dc3b5a92853919913d7dd41f538",
        ("attachment_in_base", "coefficients", "layer_evidence", "derived_points"),
        (
            "def attachment_in_base(\n"
            "    point: tuple[float, float], mark_matrix: Matrix, base_matrix: Matrix\n"
            ") -> tuple[float, float]:\n"
            '    """Transform a mark point into the base\'s own coordinates, with a checked inverse."""\n'
            "    a, b, c, d, tx, ty = mark_matrix\n"
            "    x, y = point\n"
            "    px, py = a * x + c * y + tx, b * x + d * y + ty\n"
            "    a, b, c, d, tx, ty = base_matrix\n"
            "    determinant = a * d - b * c\n"
            "    if (\n"
            "        not all(math.isfinite(v) for v in (*point, *mark_matrix, *base_matrix))\n"
            "        or abs(determinant) < 1e-12\n"
            "    ):\n"
            '        raise ValueError("Component transforms must be finite and invertible.")\n'
            "    px, py = px - tx, py - ty\n"
            "    result = ((d * px - c * py) / determinant, (a * py - b * px) / determinant)\n"
            "    if not all(math.isfinite(value) for value in result):\n"
            '        raise ValueError("Component attachment coordinates must be finite.")\n'
            "    return result\n"
            "\n"
            "\n"
            "def coefficients(shape: Any) -> Matrix:\n"
            '    """Read Qt\'s six affine coefficients; refuse perspective transforms."""\n'
            "    matrix = shape.transform\n"
            "    if not matrix.isAffine():\n"
            '        raise ValueError("Perspective components cannot supply an anchor.")\n'
            "    return (\n"
            "        matrix.m11(),\n"
            "        matrix.m12(),\n"
            "        matrix.m21(),\n"
            "        matrix.m22(),\n"
            "        matrix.dx(),\n"
            "        matrix.dy(),\n"
            "    )\n"
            "\n"
            "\n"
            "def layer_evidence(\n"
            "    package: Any, composite: Any, master: str, masters: list[str], deadline: float\n"
            ") -> tuple[tuple[str, str] | None, dict, list[str]]:\n"
            '    """Resolve one composite completely; the first mark per label supplies evidence."""\n'
            "    marks, bases, messages = [], [], []\n"
            "    doubtful = False\n"
            "    for shape in composite.shapes:\n"
            "        if monotonic() >= deadline:\n"
            '            raise TimeoutError("layer time budget exceeded, skipped")\n'
            "        if not shape.isComponent:\n"
            "            continue\n"
            "        reference = shape.shapeData\n"
            "        glyph = package.findName(str(reference.componentGlyph))\n"
            "        layer_name = str(reference.componentLayer) or master\n"
            "        layer = anchor_writer.layer_of(glyph, layer_name) if glyph else None\n"
            "        if layer is None or layer.autoLayer:\n"
            "            messages.append(\n"
            '                f"{reference.componentGlyph}: missing or automatic referenced layer, skipped"\n'
            "            )\n"
            "            doubtful = True\n"
            "            continue\n"
            '        pins = [pin for pin in layer.anchors if pin.name.startswith("_")]\n'
            "        if len(pins) > 1:\n"
            '            messages.append(f"{glyph.name}: ambiguous mark, skipped")\n'
            "        elif pins:\n"
            "            marks.append((shape, pins[0]))\n"
            "        else:\n"
            "            bases.append((shape, glyph, layer_name, layer))\n"
            "    if doubtful or not marks or len(bases) != 1:\n"
            "        return None, {}, messages\n"
            "    base_shape, base_glyph, layer_name, base_layer = bases[0]\n"
            "    if layer_name not in masters:\n"
            "        return (\n"
            "            None,\n"
            "            {},\n"
            '            messages + [f"{base_glyph.name}: non-master base reference, skipped"],\n'
            "        )\n"
            "    present = {pin.name for pin in base_layer.anchors}\n"
            "    candidates = {}\n"
            "    for mark_shape, pin in marks:\n"
            "        if monotonic() >= deadline:\n"
            '            raise TimeoutError("layer time budget exceeded, skipped")\n'
            "        label = pin.name[1:]\n"
            "        if not label or label in present or label in candidates:\n"
            "            continue\n"
            "        x, y = attachment_in_base(\n"
            "            anchor_writer.raw_point(pin),\n"
            "            coefficients(mark_shape),\n"
            "            coefficients(base_shape),\n"
            "        )\n"
            "        candidates[label] = (anchor_writer.half_up(x), anchor_writer.half_up(y))\n"
            "    return (base_glyph.name, layer_name), candidates, messages\n"
            "\n"
            "\n"
            "def derived_points(\n"
            "    package: Any, names: list[str], masters: list[str], notes: dict | None = None\n"
            ") -> dict:\n"
            '    """Keep clean evidence across all layers; doubtful evidence becomes note rows."""\n'
            "    result: dict[tuple[str, str], dict[str, tuple[int, int]]] = {}\n"
            "    notes = {} if notes is None else notes\n"
            "    conflicts: set[tuple[str, str, str]] = set()\n"
            "    for name in names:\n"
            "        for master in masters:\n"
            "            owner = (name, master)\n"
            "            composite = anchor_writer.layer_of(package.findName(name), master)\n"
            "            if composite is None or composite.autoLayer:\n"
            "                continue\n"
            "            try:\n"
            "                target, candidates, messages = layer_evidence(\n"
            "                    package, composite, master, masters, monotonic() + 1.5\n"
            "                )\n"
            "            except (ValueError, RuntimeError, TimeoutError) as error:\n"
            '                target, candidates, messages = None, {}, [f"{error}; layer skipped"]\n'
            "            for message in messages:\n"
            "                notes.setdefault(owner, []).append(\n"
            '                    anchor_writer.Change("components", "", message)\n'
            "                )\n"
            "            if target is None:\n"
            "                continue\n"
            "            destination = result.setdefault(target, {})\n"
            "            for label, point in candidates.items():\n"
            "                identity = (*target, label)\n"
            "                if identity in conflicts:\n"
            "                    continue\n"
            "                if label in destination and destination[label] != point:\n"
            "                    destination.pop(label)\n"
            "                    conflicts.add(identity)\n"
            "                    notes.setdefault(target, []).append(\n"
            '                        anchor_writer.Change(label, "", "conflicting evidence, skipped")\n'
            "                    )\n"
            "                else:\n"
            "                    destination[label] = point\n"
            "    return result\n"
        ),
    ),
    "Add Anchors From File": (
        "Scripts/Anchors/Add Anchors From File.py",
        "775f5dab7c9a5d7dcb68cbb6b900815fa0a79d366e6c75cdb5dfacb8e40ce6bc",
        ("parse_table", "load_table", "file_table", "import_changes"),
        (
            "def parse_table(text: str) -> dict[str, dict[str, tuple[float, float]]]:\n"
            '    """Parse the entire CSV before planning any writes. Reject ambiguous input."""\n'
            '    if any(char in text for char in ("\\0", "\\u00a0", "\\u2028", "\\u2029")):\n'
            '        raise ValueError("CSV contains text that FontLab cannot preserve.")\n'
            "    reader = csv.DictReader(io.StringIO(text))\n"
            "    fields = [field.strip() for field in (reader.fieldnames or [])]\n"
            "    reader.fieldnames = fields\n"
            "    unknown = [\n"
            "        field\n"
            "        for field in fields\n"
            '        if field not in ("name", "glyph")\n'
            '        and not (field.endswith(("_x", "_y")) and len(field) > 2)\n'
            "    ]\n"
            "    if unknown:\n"
            '        raise ValueError("Unknown CSV columns: " + ", ".join(unknown))\n'
            "    if len(fields) != len(set(fields)):\n"
            '        raise ValueError("CSV column names must be unique.")\n'
            '    identity = "name" if "name" in fields else "glyph"\n'
            "    if identity not in fields:\n"
            '        raise ValueError("CSV needs a name or glyph column.")\n'
            '    labels = [field[:-2] for field in fields if field.endswith("_x")]\n'
            '    if not labels or any(not name or name + "_y" not in fields for name in labels):\n'
            '        raise ValueError("Pair every anchor _x column with an _y column.")\n'
            '    if any(field.endswith("_y") and field[:-2] not in labels for field in fields):\n'
            '        raise ValueError("An anchor _y column has no _x column.")\n'
            "    table: dict[str, dict[str, tuple[float, float]]] = {}\n"
            "    for row in reader:\n"
            '        name = (row.get(identity) or "").strip()\n'
            "        if (\n"
            "            not name\n"
            "            or name in table\n"
            "            or None in row\n"
            "            or any(v is None for v in row.values())\n"
            "        ):\n"
            '            raise ValueError("CSV has an empty/repeated glyph name or a ragged row.")\n'
            "        table[name] = {}\n"
            "        for label in labels:\n"
            '            cells = (row[label + "_x"].strip(), row[label + "_y"].strip())\n'
            '            if cells == ("", ""):\n'
            "                continue\n"
            "            try:\n"
            "                point = tuple(float(value) for value in cells)\n"
            "            except ValueError as error:\n"
            "                raise ValueError(\n"
            '                    f"{name}/{label}: enter both numeric coordinates."\n'
            "                ) from error\n"
            "            if not all(math.isfinite(value) for value in point):\n"
            '                raise ValueError(f"{name}/{label}: coordinates must be finite.")\n'
            "            table[name][label] = tuple(anchor_writer.half_up(value) for value in point)\n"
            "    if not table:\n"
            '        raise ValueError("CSV has no glyph rows.")\n'
            "    return table\n"
            "\n"
            "\n"
            "def load_table(path: str) -> tuple[dict, str]:\n"
            '    """Decode UTF-8 once, normalize newlines, and report only actual conversions."""\n'
            "    if not path:\n"
            '        raise ValueError("Choose an anchor CSV file.")\n'
            "    try:\n"
            "        raw = Path(path).read_bytes()\n"
            "        with io.TextIOWrapper(\n"
            '            io.BytesIO(raw), encoding="utf-8-sig", newline=None\n'
            "        ) as stream:\n"
            "            records = parse_table(stream.read())\n"
            '        conversions = ["BOM removed"] if raw.startswith(b"\\xef\\xbb\\xbf") else []\n'
            '        if b"\\r" in raw:\n'
            '            conversions.append("CR/CRLF read as LF")\n'
            '        return records, "; ".join(\n'
            '            ["Coordinates round half up to font units", *conversions]\n'
            '        ) + "."\n'
            "    except (OSError, UnicodeError, csv.Error) as error:\n"
            '        raise ValueError(f"Cannot read CSV: {error}") from error\n'
            "\n"
            "\n"
            "def file_table(path: str) -> dict[str, dict[str, tuple[int, int]]]:\n"
            '    """Read the rounded table for callers that do not need its conversion report."""\n'
            "    return load_table(path)[0]\n"
            "\n"
            "\n"
            "def import_changes(\n"
            "    layer: Any, values: dict[str, tuple[float, float]]\n"
            ") -> list[anchor_writer.Change]:\n"
            '    """Keep equal points untouched; refuse repeated target names through the writer."""\n'
            "    current = anchor_writer.anchor_points(layer)\n"
            "    return [\n"
            "        anchor_writer.Change(\n"
            '            name, str(current.get(name, "missing")), str(point), ("set", name, point)\n'
            "        )\n"
            "        for name, point in values.items()\n"
            "        if current.get(name) != point\n"
            "    ]\n"
        ),
    ),
}
