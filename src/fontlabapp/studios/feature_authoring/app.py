# this_file: src/fontlabapp/studios/feature_authoring/app.py
# SPDX-License-Identifier: Apache-2.0
"""Assemble the preserved native feature panels in the shared App shell."""

from typing import Any

from fontlabapp.studios.feature_explorer import app as explorer

ROUTES = [
    (
        "Build Suffix Substitution",
        "suffix_substitution",
        "Dialog",
        "apply",
        "Append to feature",
    ),
    ("Classes Browser", "classes_browser", "Dialog", None, ""),
    ("Feature Code Viewer", "feature_code_viewer", "Dialog", None, ""),
    (
        "Generate Random Alternates Feature",
        "random_alternates",
        "panel_type",
        "apply",
        "Write feature",
    ),
    *explorer.ROUTES,  # Alternates, Ligatures and Suffixes are tabs of this window
]
#: The historical route of the three reports opens the first of them.
_ALIASES = {"Feature Explorer": "Alternate Preview"}
TAB_NAMES = {
    "suffix_substitution": "Substitutions",
    "classes_browser": "Classes",
    "feature_code_viewer": "Code",
    "random_alternates": "Random alternates",
    **explorer.TAB_NAMES,
}
REFRESH_HELP = {
    "suffix_substitution": "Reads the font’s glyphs and feature code again and updates the proposed substitutions.",
    "classes_browser": "Reads feature classes from the current font again and reapplies your filter.",
    "feature_code_viewer": "Reads the font’s prefix and feature code again, keeping your chosen tag if it still exists.",
    "random_alternates": "Regenerates rules from the current font and settings. Clears permission to replace existing feature code.",
    **explorer.REFRESH_HELP,
}
PREVIEW_HELP = {
    "suffix_substitution": "Checks the pairs and the existing feature code before you append substitutions.",
    "random_alternates": "Generates contextual alternates for the current font and compares the new code with the existing feature.",
}
APPLY_HELP = {
    "suffix_substitution": "Adds the listed substitutions to the font’s feature code in one Undo step. Compile it in the Features panel.",
    "random_alternates": "Writes the generated feature for the whole font in one Undo step. Replacing different code requires your tick. Compile it in the Features panel.",
}
MORE = {
    "suffix_substitution": ("copy_button",),
    "classes_browser": ("apply_button",),
    "feature_code_viewer": ("apply_button",),
    "random_alternates": ("copy_button",),
    "ligature_finder": ("apply_button",),
    "suffix_report": ("apply_button",),
}
#: The blue button of a tab; the tabs that write use the bar's Apply.
_PRIMARY = {
    "classes_browser": "apply_button",
    "feature_code_viewer": "apply_button",
    "alternate_preview": "refresh",
    "ligature_finder": "apply_button",
    "suffix_report": "apply_button",
}
SIGNALS = {
    "suffix_substitution": (("suffix", "textChanged"), ("tag", "textChanged")),
    "classes_browser": (("table", "itemSelectionChanged"), ("search", "textChanged")),
    "feature_code_viewer": (("feature", "currentIndexChanged"),),
    "random_alternates": (("source_edit", "textChanged"),),
    **explorer.SIGNALS,
}


def build(module: str, factory: str, parent: Any) -> Any:
    """Load a task only when the shell builds its tab."""
    from fontlabapp.fontui import identity_panel

    group = "feature_explorer" if module in explorer.TAB_NAMES else "feature_authoring"
    return identity_panel(
        f"features.identity_tools.{group}.{module}",
        factory,
        parent,
        factory_type=factory == "panel_type",
    )


def show(*, tab: str | None = None, parent: Any = None, **kwargs: Any) -> Any:
    """Open the studio, preserving the requested historical task route."""
    from fontlabapp.fontui import identity_route as Route
    from fontlabapp.fontui import identity_studio as assemble

    titles = [row[0] for row in ROUTES]
    tab = _ALIASES.get(tab, tab)
    if tab is not None and tab not in titles:
        raise ValueError(f"Unknown Feature Authoring tab: {tab}")
    routes = [
        Route(
            title,
            lambda parent, module=module, factory=factory: build(
                module, factory, parent
            ),
            short_title=TAB_NAMES[module],
            refresh="refresh" if action else "reload",
            refresh_help=REFRESH_HELP[module],
            preview="preview_changes"
            if module == "random_alternates"
            else "refresh"
            if action
            else None,
            primary=_PRIMARY.get(module, ""),
            preview_help=PREVIEW_HELP.get(module, ""),
            more=MORE.get(module, ()),
            apply_help=APPLY_HELP.get(module, ""),
            apply=action,
            apply_label=label or "Apply Changes",
            preview_signals=SIGNALS[module],
            preview_text=lambda panel: panel.proof_text(),
            glyph_column=0
            if module in ("suffix_substitution", "ligature_finder")
            else None,
        )
        for title, module, factory, action, label in ROUTES
    ]
    shell = assemble(
        "Feature Authoring", routes, preview="tmetrics", parent=parent, **kwargs
    )
    if tab is not None:
        shell.tabs.setCurrentIndex(titles.index(tab))
    return shell
