# this_file: tests/_font_audit_originals.py
"""Pure functions of the Scriptmix scripts Font Audit absorbs, extracted verbatim for parity tests.

Generated with ``ast`` from Scriptmix origin/main 25c86b4 (``git show origin/main:Scripts/<dir>/<tool>.py``),
not retyped. Each entry is ``(names, sha256 of the joined source, source)``; the tests exec the
source with fakes for ``fontlab`` and compare its results with ``fontlabapp.studios.font_audit.model``.
"""

ORIGINALS = {
    "Font Overview": (
        ("component_names", "overview"),
        "c1a0d95927e638e0d6118c324db0ee7393769931b06c8041c2676126e8574dc4",
        "def component_names(layer: Any) -> list[str]:\n"
        '    """Base glyph names of the layer\'s components."""\n'
        "    names = []\n"
        "    for shape in layer.shapes:\n"
        '        base = shape.shapeData.componentGlyph if shape.shapeData is not None else ""\n'
        "        if base:\n"
        "            names.append(base)\n"
        "    return names\n"
        "\n"
        "\n"
        "def overview(package: Any) -> tuple[dict[str, int], list[tuple]]:\n"
        '    """{card: value} and [(master, ascender, caps, x-height, descender, kerning pairs)]."""\n'
        "    font = fontlab.CurrentFont()\n"
        "    glyphs = list(font.glyphs)\n"
        "    masters = list(package.masters)\n"
        "    current = package.master\n"
        "    codes = [code for glyph in glyphs for code in glyph.unicodes]\n"
        "    composites = empty = marked = notes = 0\n"
        "    for fg in glyphs:\n"
        "        glyph = package.findName(fg.name)\n"
        "        if glyph is None:\n"
        "            continue\n"
        "        layers = [glyph.findLayer(m) for m in masters]\n"
        "        layers = [layer for layer in layers if layer is not None]\n"
        "        if any(component_names(layer) for layer in layers):\n"
        "            composites += 1\n"
        "        layer = glyph.findLayer(current)\n"
        "        if layer is not None and not layer.getContours() and not component_names(layer):\n"
        "            empty += 1\n"
        "        marked += 1 if int(glyph.mark or 0) else 0\n"
        '        notes += 1 if (glyph.note or "").strip() else 0\n'
        "    cards = {\n"
        '        "Glyphs": len(glyphs),\n'
        '        "Encoded glyphs": sum(1 for g in glyphs if list(g.unicodes)),\n'
        '        "Code points": len(set(codes)),\n'
        '        "Masters": len(masters),\n'
        '        "Composites": composites,\n'
        '        f"Empty on {current}": empty,\n'
        '        "Marked": marked,\n'
        '        "With notes": notes,\n'
        "    }\n"
        "    rows = []\n"
        "    for master in masters:\n"
        "        metrics = fontlab.FontMetrics(package, master)\n"
        "        rows.append(\n"
        "            (\n"
        "                master,\n"
        "                metrics.ascender,\n"
        "                metrics.capsHeight,\n"
        "                metrics.xHeight,\n"
        "                metrics.descender,\n"
        "                len(package.kerning(master)),\n"
        "            ),\n"
        "        )\n"
        "    return cards, rows\n",
    ),
    "Glyph Table CSV": (
        ("component_names", "table", "to_csv", "write_csv"),
        "6514266192d26690ee0982c91af9ae463f8369a7304cf23da4574bc24d6a7acb",
        "def component_names(layer: Any) -> Any:\n"
        '    """Return component base names in the layer shape order."""\n'
        "    names = []\n"
        "    for shape in layer.shapes:\n"
        '        base = shape.shapeData.componentGlyph if shape.shapeData is not None else ""\n'
        "        if base:\n"
        "            names.append(base)\n"
        "    return names\n"
        "\n"
        "\n"
        "def table(package: Any, names: Any) -> Any:\n"
        '    """(header, rows) with one row per glyph; widths per master, counts on the current master."""\n'
        "    masters = list(package.masters)\n"
        "    header = (\n"
        '        ["glyph", "unicode"]\n'
        '        + [f"width {m}" for m in masters]\n'
        '        + ["contours", "components"]\n'
        "    )\n"
        "    rows = []\n"
        "    for name in names:\n"
        "        glyph = package.findName(name)\n"
        "        if glyph is None:\n"
        "            continue\n"
        '        codes = " ".join(f"{c:04X}" for c in glyph.fgGlyph.unicodes)\n'
        "        widths = []\n"
        "        for master in masters:\n"
        "            layer = glyph.findLayer(master)\n"
        '            widths.append(round(layer.advanceWidth, 2) if layer is not None else "")\n'
        "        layer = glyph.findLayer(package.master)\n"
        "        contours = len(layer.getContours()) if layer is not None else 0\n"
        '        components = " ".join(component_names(layer)) if layer is not None else ""\n'
        "        rows.append([name, codes, *widths, contours, components])\n"
        "    return (header, rows)\n"
        "\n"
        "\n"
        "def to_csv(header: Any, rows: Any) -> Any:\n"
        '    """Encode report rows with standard CSV quoting and LF line endings."""\n'
        "    buffer = io.StringIO()\n"
        '    writer = csv.writer(buffer, lineterminator="\\n")\n'
        "    writer.writerow(header)\n"
        "    writer.writerows(rows)\n"
        "    return buffer.getvalue()\n"
        "\n"
        "\n"
        "def write_csv(path: Any, header: Any, rows: Any) -> Any:\n"
        '    """Write the CSV (UTF-8 with BOM so spreadsheets detect it); returns the byte size."""\n'
        "    pathlib.Path(path).write_text(\n"
        '        to_csv(header, rows), encoding="utf-8-sig", newline=""\n'
        "    )\n"
        "    return pathlib.Path(path).stat().st_size\n",
    ),
    "Unicode Coverage": (
        ("font_codes", "assigned", "coverage"),
        "a0b359afa787f41467a2fa8a56adeb3d5ab8faa7c093c2429f28a06457db278e",
        "def font_codes() -> Any:\n"
        '    """{code point: glyph name} of the current font (first glyph wins)."""\n'
        "    font = fontlab.CurrentFont()\n"
        "    out = {}\n"
        "    for glyph in font.glyphs if font is not None else []:\n"
        "        for code in glyph.unicodes:\n"
        "            out.setdefault(code, glyph.name)\n"
        "    return out\n"
        "\n"
        "\n"
        "def assigned(start: Any, end: Any) -> Any:\n"
        '    """Number of assigned characters (not Cn) in a range."""\n'
        "    return sum(\n"
        '        1 for code in range(start, end + 1) if unicodedata.category(chr(code)) != "Cn"\n'
        "    )\n"
        "\n"
        "\n"
        "def coverage(codes: Any, show_all: Any = False) -> Any:\n"
        '    """[(start, end, block, covered, assigned)] for blocks the font touches (or all blocks)."""\n'
        "    (rows, outside) = ([], set(codes))\n"
        "    for start, end, name in BLOCKS:\n"
        "        inside = [c for c in codes if start <= c <= end]\n"
        "        outside.difference_update(inside)\n"
        "        if inside or show_all:\n"
        "            rows.append((start, end, name, len(inside), assigned(start, end)))\n"
        "    return (rows, sorted(outside))\n",
    ),
    "Empty Glyphs": (
        ("is_empty", "is_whitespace", "scan"),
        "81bf25d2f1daecea43f41a0ace6e65671f1386fd60834a2cf6ae55a1fe78de3f",
        "def is_empty(layer: Any) -> bool:\n"
        '    """Nothing drawn: no contours, counting the contours of its components."""\n'
        "    return not layer.getContours()\n"
        "\n"
        "\n"
        "def is_whitespace(name: str, codes: list[int]) -> bool:\n"
        '    """Recognise intentional empty glyphs by Unicode category and conventional names."""\n'
        "    if any(\n"
        '        unicodedata.category(chr(c)) in {"Zs", "Zl", "Zp", "Cc", "Cf"} for c in codes\n'
        "    ):\n"
        "        return True\n"
        "    return name in {\n"
        '        ".notdef",\n'
        '        ".null",\n'
        '        "nbspace",\n'
        '        "space",\n'
        '        "CR",\n'
        '        "nonmarkingreturn",\n'
        '    } or name.endswith("space")\n'
        "\n"
        "\n"
        "def scan(package: Any, skip_whitespace: bool) -> list[tuple]:\n"
        '    """[(glyph name, [master, ...] where empty)] in font order."""\n'
        "    font = fontlab.CurrentFont()\n"
        "    masters = list(package.masters)\n"
        "    out = []\n"
        "    for fg in font.glyphs:\n"
        "        if skip_whitespace and is_whitespace(fg.name, list(fg.unicodes)):\n"
        "            continue\n"
        "        glyph = package.findName(fg.name)\n"
        "        if glyph is None:\n"
        "            continue\n"
        "        empty = []\n"
        "        for master in masters:\n"
        "            layer = glyph.findLayer(master)\n"
        "            if layer is None or is_empty(layer):\n"
        "                empty.append(master)\n"
        "        if empty:\n"
        "            out.append((fg.name, empty))\n"
        "    return out\n",
    ),
    "Label Statistics": (
        ("HUES", "font_labels", "suffix_of", "mark_label", "statistics"),
        "7ca9795a6c912b8522897f88e6586c9388a44dd8ffc87d2c6c4bf6dec6d71333",
        "HUES = [\n"
        '    (15, "red"),\n'
        '    (45, "orange"),\n'
        '    (70, "yellow"),\n'
        '    (160, "green"),\n'
        '    (200, "teal"),\n'
        '    (255, "blue"),\n'
        '    (290, "purple"),\n'
        '    (335, "pink"),\n'
        '    (361, "red"),\n'
        "]\n"
        "\n"
        "\n"
        "def font_labels() -> Any:\n"
        '    """[(glyph name, mark)] of the current font, in font order."""\n'
        "    font = fontlab.CurrentFont()\n"
        "    return [(g.name, int(g.mark or 0)) for g in font.glyphs] if font is not None else []\n"
        "\n"
        "\n"
        "def suffix_of(name: Any) -> Any:\n"
        "    \"\"\"'.ss01.sc' for 'a.ss01.sc'; '' for 'a' and '.notdef'.\"\"\"\n"
        '    (_head, dot, tail) = name[1:].partition(".")\n'
        '    return "." + tail if dot else ""\n'
        "\n"
        "\n"
        "def mark_label(mark: Any) -> Any:\n"
        '    """Describe FontLab colour marks using the original hue buckets."""\n'
        "    if mark <= 0:\n"
        '        return "Unmarked"\n'
        "    if 1000 <= mark <= 1255:\n"
        '        return f"Grey {mark - 1000}"\n'
        "    if mark > 360:\n"
        '        return f"Mark {mark}"  # FontGate defines only hues 1-360 and greys 1000-1255.\n'
        "    hue = mark - 1\n"
        "    return (\n"
        "        next(name for (limit, name) in HUES if hue < limit).capitalize()\n"
        '        + f" (hue {hue}°)"\n'
        "    )\n"
        "\n"
        "\n"
        "def statistics(labels: Any) -> Any:\n"
        '    """([(mark, [names])], [(suffix, [names])]) sorted by count, largest first."""\n'
        "    (marks, suffixes) = ({}, {})\n"
        "    for name, mark in labels:\n"
        "        marks.setdefault(mark, []).append(name)\n"
        "        suffixes.setdefault(suffix_of(name), []).append(name)\n"
        "\n"
        "    def order(item: Any) -> Any:\n"
        '        """Order."""\n'
        "        return (-len(item[1]), str(item[0]))\n"
        "\n"
        "    return (sorted(marks.items(), key=order), sorted(suffixes.items(), key=order))\n",
    ),
}
