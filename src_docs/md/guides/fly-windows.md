---
this_file: src_docs/md/guides/fly-windows.md
---

# Fly windows and the TText preview

A script supplies its controls and its actions. FontLab App supplies the window: the tabs, the preview, the size, the bar with the buttons, one Undo step per Apply and F1 help. All FontLab scripts from FontLab use this layout, so your tool looks and works like them.

## The parts

| Name | What it is | Use |
| --- | --- | --- |
| `FlyWidget` | The whole tool: tabs, preview, controls, action bar. No window of its own. | Embed it, or give it to a container. |
| `FlyPalette` | A floating, non-modal window that holds one `FlyWidget`. | Most tools. |
| `FlyDialog` | A modal window that holds one `FlyWidget`. `exec_()` returns True when the user confirms. | Ask once, then go on. |
| `FlyPage` | The controls area of one tab: `inputs`, `process`, `extras`. | One for each tab. |
| `TText` | The preview: one glyph, one line or many lines. | `fly.set_preview(...)` |

All are in `fontlabapp.ui` (`from fly.ap.ui import FlyWidget, FlyPalette, FlyDialog, FlyPage, TText`).
`AppShell` and `show_app` are older names for a `FlyWidget` that opens in a `FlyPalette`.

```
+--------------------------------------------------------+
| Tab one | Tab two                          [sidebar]   |  only with two or more tabs, or with extras
|--------------------------------------------------------|
| PREVIEW (TText), full width, resizable                 |  optional
| [text or /glyphs]  [masters]  [View]                   |  optional bar
|======================= drag ===========================|
| INPUTS       | PROCESS                      | EXTRAS   |
| what changes | how it changes, the result   | output,  |
|              |                              | settings |
|--------------------------------------------------------|
| i status text    [other actions] [Refresh] [Close][Apply]|
+--------------------------------------------------------+
```

## What goes where

- **Inputs (left):** what the tool works on. Glyph list, master list, pair list, scope, filter for these lists.
  Changing an input changes the target, never the method. If the tool works only on the font selection, show it here as text with "Use font selection".
- **Process (middle, required):** the settings of the operation and the result table. It gets all spare space. It may hold tabs of its own.
- **Extras (right, optional, narrow, can be hidden by the user):** output format, export, safety options (edit bases, edit hinted layers, keep compatible), rarely used settings.
  Do not make a right area for one check box that belongs to the operation.
- **Action bar:** status text at the left. Buttons at the right: other actions, Refresh, Close, and the main action last. No other place has Apply or Refresh buttons.
  A button that belongs to one field (Browse, Use font selection) stays next to that field.
- A small tool with a few controls uses only Process. Do not split four controls into three areas.
- A tab is a function of the tool, as a separate window would be. Do not use tabs for steps of one function.
- Credits and licence are behind the "i" button in the action bar, not in a tab.
- **Primary button:** each tab has exactly one blue button, its main verb. `set_actions(page, ..., primary=)` names it: `"apply"`, `"preview"`, `"refresh"`, a button from `more=`, or `None` for no blue button. By default it is the first of apply, preview and refresh that the tab has. The blue button follows the current tab.
- **Keys:** `show_script_tool`, and `FlyPalette(fly, escape=True)`, close the window with Escape. A tab whose `dirty=` is true keeps it open; the Close button closes it anyway. With `return_presses = True` in the class, Return presses the blue button. A preview text, a glyph list and a table filter keep Return for themselves.
- **Errors:** an exception in a slot connected with `fly.connect` or `page.connect` shows as "Error: …" in the bar.
- **Another font:** `view.set_font(font)` gives a `TText` another font. A preview that the window made itself changes with Refresh.
- **Extra buttons and tabs without glyphs:** `more=[button]` always shows the button on its tab; `more=[(button, visible)]` shows it only while `visible()` is true (`update_actions()` asks again). `page.uses_preview = False` hides the preview while that tab is open. `host_fly(dialog, title)` and `open_fly(fly, dialog)` from `fontlabapp.ui` put a Fly layout into a dialog that you already own.
- **Outside Fly:** `from fontlabapp.ui import set_primary; set_primary(button)` makes a `QPushButton` blue and every other button in the same window gray. It works in dialogs and in plain windows. Never paint a button blue with a style sheet: FontLab draws the default button blue. In a `QDialog`, Return also presses the default button. `QToolButton` cannot be blue.
- **First size:** a big window opens at 5:3 (width to height), 70 % of the height of the screen that FontLab is on. It becomes smaller, still 5:3, on a narrow screen, and larger only when its controls need it. A window is big when it has a preview or a tab with two or three areas. `big = True` or `big = False` on the class overrides this. A small window fits its controls.

## Who does what

| `FlyWidget` | The script |
| --- | --- |
| Window, size, screen position, margins, text size | Title and summary |
| Tab strip, splitters, hiding empty areas | Controls and where they go |
| Preview widget, its text field, masters and View menu | Which text, glyph or lines to show for a selected row |
| Refresh, Preview, Apply, Close; stale and unsaved checks | The callbacks and `ready` |
| One Undo step for each Apply (`history`) | The change itself |
| Status text and errors | What happened, in the user's words |

## TText

```python
view = TText(font, parent)
view.load("a", "Bold")                       # one glyph with details
view.set_text("Hamburg")                     # one line, current master
view.set_lines([Line("Hamburg", "Regular"), Line("Hamburg", "Bold")])
view.set_masters("Hamburg", ["Regular", "Bold"])   # the same, shorter
view.set_text("/a@Bold/a@Regular bc")        # a master for one glyph, written in the text
view.set_style(fill="tint", outline="master", nodes=True)
```

- Text and glyph names mix as in FontLab: `A/B.sc/C`. `/name@Master` shows one glyph from that master.
- Kerning applies between glyphs of the same master. There is none where the master changes.
- Text is as large as the pane allows. When the user drags the pane, the text grows.
- `TextStyle`: `fill` (`solid`, `tint`, `none`), `opacity`, `outline` (`none`, `same`, `master`, `contour`), `nodes`, `handles`, `anchors`, `guides`, `metrics`, `sidebearings`, `kerning`, `labels`. Ready styles: `FILLED`, `SPACING`, `DETAIL`.
- In glyph mode it behaves as `TGlyph`: zoom, pan, select points, highlights, overlay, and editing when `read_only=False`.

## A tool

```python
from fly.ap.ui import FlyPage, FlyPalette, FlyWidget

class Rounder(FlyWidget):
    def build(self):
        page = self.add_page("Round")
        self.glyphs = page.add_glyphs()           # left: glyph list with "Use font selection"
        self.masters = page.add_masters()         # left: ticked masters
        self.step = page.process_row("Round to", spin(...), help="...")
        self.table = page.add_table(("Glyph", "Now", "After"))
        self.set_actions(page, refresh=self.read, apply=self.write, ready=lambda: bool(self.plan))

FlyPalette(Rounder("Rounder", preview="text")).show()
```

A complete example that needs no other file is `examples/demos/Widgets/Fly Window Demo.py`.
