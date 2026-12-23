# this_file: src/fontlabapp/features/identity_tools/__init__.py
"""Preserved feature source and exploration panels; implementations load lazily."""

from typing import Any

#: The preview text shows this many base and alternate pairs of a longer plan.
PROOF_PAIRS = 30


def prepare(panel: Any, action: str, action_help: str) -> Any:
    """Set up the inherited Font Info controls before adding the feature views."""
    from fontlabapp.qt.help import set_help

    root = panel.prepare()
    panel.apply_button.setText(action)
    set_help(panel.apply_button, action, action_help)
    set_help(
        panel.close_button,
        "Close",
        "Closes the window without saving any further changes.",
    )
    set_help(
        panel.table,
        "Feature data",
        "Lists feature information shared by all masters of the font.",
    )
    return root
