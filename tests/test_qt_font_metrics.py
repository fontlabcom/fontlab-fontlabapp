# this_file: tests/test_qt_font_metrics.py
"""PySide6 accepts font metrics calls that fail in FontLab's PythonQt."""

import ast
from pathlib import Path


def test_sources_when_measuring_text_then_use_pythonqt_font_metrics() -> None:
    root = Path(__file__).resolve().parents[1]
    offenders = []
    for path in (root / "src").rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        if "fontMetrics" not in source and "horizontalAdvance" not in source:
            continue
        safe = set()
        for node in ast.walk(ast.parse(source)):
            match node:
                case ast.BoolOp(
                    ast.Or(),
                    [
                        ast.Call(
                            ast.Name("getattr"),
                            [ast.Name(name), ast.Constant("width"), ast.Constant(None)],
                        ),
                        ast.Attribute(ast.Name(owner), "horizontalAdvance") as fallback,
                    ],
                ) if name == owner and name != "QFontMetrics":
                    safe.add(fallback)
                case ast.Attribute(_, member) | ast.Constant(member):
                    if (
                        member in ("fontMetrics", "horizontalAdvance")
                        and node not in safe
                    ):
                        offenders.append(
                            f"{path.relative_to(root)}:{node.lineno} {member}"
                        )
    assert not offenders, offenders


def test_sources_when_filtering_events_then_no_qobject() -> None:
    """FontLab's PythonQt exports no QObject; event filters derive from QWidget."""
    root = Path(__file__).resolve().parents[1]
    offenders = [
        f"{path.relative_to(root)}:{node.lineno}"
        for path in (root / "src").rglob("*.py")
        if "QObject" in (source := path.read_text(encoding="utf-8"))
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Attribute)
        and node.attr == "QObject"
        or isinstance(node, ast.ImportFrom)
        and any(name.name == "QObject" for name in node.names)
    ]
    assert not offenders, offenders
