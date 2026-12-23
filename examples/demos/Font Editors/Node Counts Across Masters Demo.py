# this_file: examples/demos/Font Editors/Node Counts Across Masters Demo.py
# SPDX-License-Identifier: Apache-2.0
"""Compare glyph point counts across the captured font masters.

What: Choose a reference master and select a glyph in the browser to compare its point counts. Differences describe stored contour points; they do not change outlines or repair compatibility. Missing master layers remain explicit rather than appearing as empty outlines.

Use: Open a FontLab font, then run this demo in the Script panel. The window borrows the
captured document handles and owns only its controls, preview and callbacks.
Changing the active document does not retarget a captured font silently. Close
this window when finished; reopening it captures the available documents again.

Safety: These are read-only reports of stored font data, not unfinished edits
held in a different scripting wrapper. No font is created, saved, edited or
closed, and no master or document selection is changed by the report. A missing
or closed font is reported by the shared window. Native rendering, window
lifetime and complete font/history preservation require separate host checks.

The separate node-editing mini-app is composed in fontlabapp.fontui.node_editor;
fontlabapp.studios.node_editor retains its studio namespace. These are source
references only: this demo reports node counts and does not edit nodes.
"""


def main():
    """Capture the explicit target once and return the shared window owner."""
    from fly.fp.world import FontWorld
    from fly.ap.fontui.node_counts_masters import show

    return show(FontWorld().CurrentFont())


if __name__ == "__main__":
    main()
