# this_file: src/fontlabapp/proof/inspect/__init__.py
"""proof.inspect domain helpers; children load only when explicitly imported."""

from typing import Any


def clear_canvas(view: Any) -> None:
    """Discard cached master rows or waterfall runs without scheduling repeated empty paints."""
    if view is not None:
        if hasattr(view, "rows") and view.rows:
            view.rows = []
            view.update()
        elif hasattr(view, "run") and (view.run or view.sizes):
            view.run, view.sizes, view.width_units = [], [], 0
            view.update()
