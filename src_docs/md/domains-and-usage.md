---
this_file: src_docs/md/domains-and-usage.md
---

# Domains and shared UI

## API map

The [module and domain map](guides/api-map.md) lists every App module, its public
names and purpose. Additive lazy facades give the main capabilities shorter
import paths without loading PythonQt when the facade itself is imported:

```python
from fly.ap.objects import FontLab, current_package
from fly.ap.ui.actions import Action, ActionDisabledError
from fly.ap.ui.canvas import EditorPainters
from fly.ap.ui.dialogs import run_standard_message_box
from fly.ap.menus import OwnedMenus
from fly.ap.signals import track_connection
from fly.ap.qtsafe_api import qt_list
```

The other facades are `fontlabapp.ui.panels`, `.widgets`, `.windows`,
`fontlabapp.ui`, `fontlabapp.shortcuts` and `fontlabapp.qtsafe_api`. Accessing
native objects still requires FontLab. The legacy `fontlabapp.actions` package
attribute remains the live host action tree; the facade lives at
`fontlabapp.ui.actions`. The Qt helper facade uses `qtsafe_api` so its path
cannot differ from the existing lazy `fontlabapp.Qt` name only by case.

Case Coverage provides the original four report controls, complete detached
case diagnostics and an explicit existing-view chooser when inactive views are
ambiguous. GlyphData metadata is supplied by the Scriptmix caller. Exact native
text-block binding and proof usability remain unqualified; a capability refusal
is not native acceptance.

## UI and drawing

`FontLab()` or `Application.control` reads fonts, glyphs, metrics and live views; it also exposes native open/new/save/close and tool calls. Tool results and errors retain their JSON form. Raw wrapper reads can produce different Python objects; compare native IDs. `output()` reads Output without clearing it.

`create_panel`, `create_dialog` and `create_widget` in `fontlabapp.qt.widgets` build owned UI under MainWindow. Keep handles alive; close them when finished, and retry Close if it returns False or raises. Context exit removes owned controls and overlays. It preserves user views and fonts. Failed factory cleanup exposes both errors and its exact recovery owner. Floating docks and plugin tools request priority. See [window recovery](https://github.com/fontlabcom/fontlab-fontlabapp/blob/a5a8732e4cdf2cd5a5bfb75f51f33708868cdec3/examples/owned_windows.md) for six standalone experiments; native acceptance remains separate.

`fontlabapp.qt.views.Drawing` paints one widget. Glyph overlays accept pixel or canvas coordinates; canvas coordinates are not implicit glyph-local coordinates. `fontlabapp.qt.painting.editor.EditorPainters` registers after-native-layer callbacks across visible glyph windows, with affine mapping and active/inactive layer filters. Before-native-layer painting is refused. `fontlabapp.qt.menus.OwnedMenus` owns actions and tool windows; removal inside its own connected slots is deferred until dispatch returns. Other slots must queue their own teardown. `_defer(fn, first=True)` queues prerequisite cleanup before pending teardown.

`fontlabapp.qt.safe.qt_list` converts widget lists with cyclic GC disabled on the GUI thread. `fontlabapp.qt.safe.main_window` raises `MainWindowNotFound`. `fontlabapp.qt.dialogs` executes owned input/file/message dialogs and releases them on exit. Caller adapters retain button, conversion and cancel policy. The extracted painter/menu/dialog workflows still need native acceptance. Offline tests do not establish PythonQt safety.

`fontlabapp.qt.dialogs.run_standard_message_box(qt, parent, title, text, icon, buttons, default_button=None)` runs an owned priority dialog with static warning/question semantics. Pass `"Warning"` or `"Question"` for the icon; the title and primary text stay separate. It preserves standard-button results, explicit No defaults and automatic defaults, and deletes the box on every exit.

`fontlabapp.fontui` also holds the editors for FontParts-style fonts: `font_info_editor(font, parent=None, on_apply=None)`, `groups_editor(font, parent=None, on_apply=None)`, `kerning_editor(font, parent=None, on_apply=None)`, `transform_editor(font, name=None, parent=None, on_change=None, on_invalidate=None)` (a detached affine glyph transform), `batch_panel(recipe, parent=None, on_finish=None, python=None)` (a recipe over source UFOs) and `glyph_sequence(font, parent=None, on_select=None)` (text or slash-separated glyph names). They validate and apply data with Fontport, so install it with `pip install "fontlab-fontlabapp[fontport]"`; without it a factory raises `ImportError` that names the extra. Importing `fontlabapp.fontui` loads neither PythonQt nor an editor module. Batch work runs in a separate Python 3.11+ that has `fontlab-fontport`: pass `python=` or set `FONTLABAPP_BATCH_PYTHON`. [The transform example](https://github.com/fontlabcom/fontlab-fontlabapp/blob/a5a8732e4cdf2cd5a5bfb75f51f33708868cdec3/examples/font_transform.py) connects preview and batch. These editors moved from `fontlab_fontport.ui` after one release. Moved editor interaction still needs native acceptance.

[The external native UI example](https://github.com/fontlabcom/fontlab-fontlabapp/blob/a5a8732e4cdf2cd5a5bfb75f51f33708868cdec3/examples/native_ui.py) uses `fontlab-remopy` in
ordinary external Python to create a native panel, modeless dialog and removable
Preview drawing. Install App inside FontLab first; `--typerig` also needs TypeRig
in FontLab. From this source checkout or an extracted sdist, run
`python examples/native_ui.py --seconds 5` with Remopy installed in
the external interpreter. It retains its handles across calls, waits outside the
UI thread and removes only its own resources in `finally`. The example retains
its [Fontlab Ltd proprietary licence](assets/LICENSE-native-ui); it is included
in the sdist, separate from the installed App runtime. Native requalification
against the current combined cohort remains pending.

See [drawing](https://github.com/fontlabcom/fontlab-fontlabapp/blob/a5a8732e4cdf2cd5a5bfb75f51f33708868cdec3/examples/drawing.py), [font browser](https://github.com/fontlabcom/fontlab-fontlabapp/blob/a5a8732e4cdf2cd5a5bfb75f51f33708868cdec3/examples/font_browser.py), [features](https://github.com/fontlabcom/fontlab-fontlabapp/blob/a5a8732e4cdf2cd5a5bfb75f51f33708868cdec3/examples/font_features.py), [native smoke](https://github.com/fontlabcom/fontlab-fontlabapp/blob/a5a8732e4cdf2cd5a5bfb75f51f33708868cdec3/examples/native_smoke.py), [Text Holder](https://github.com/fontlabcom/fontlab-fontlabapp/blob/a5a8732e4cdf2cd5a5bfb75f51f33708868cdec3/examples/text_holder.md), [Find Files](https://github.com/fontlabcom/fontlab-fontlabapp/blob/a5a8732e4cdf2cd5a5bfb75f51f33708868cdec3/examples/find_files.md), [Character Map](https://github.com/fontlabcom/fontlab-fontlabapp/blob/a5a8732e4cdf2cd5a5bfb75f51f33708868cdec3/examples/character_map.md), [Raise Ascender](https://github.com/fontlabcom/fontlab-fontlabapp/blob/a5a8732e4cdf2cd5a5bfb75f51f33708868cdec3/examples/raise_ascender.md) and [kerning proofs](https://github.com/fontlabcom/fontlab-fontlabapp/blob/a5a8732e4cdf2cd5a5bfb75f51f33708868cdec3/examples/kerning_proofs.md).

## Help and layout

Most windows of our tools have the same layout: the preview at the top, the
controls in the middle and one bar with the buttons at the bottom. Build new
tools on `FlyWidget`; see [Fly windows and TText](guides/fly-windows.md). All
windows use FontLab's margins and text size and explain each control.
The shared code does most of it. The Fly windows, `show_script_dialog` and the
dialogs of `fontlabapp.qt.widgets` call `polish(window)` before they show a
window. A window you build yourself needs one line:

```python
from fontlabapp.ui import missing_help, polish, set_help

polish(dialog)
dialog.show()
```

`polish` uses 11 px text in windows wider than 700 or taller than 600 px, caps
margins at 6 px and gaps at 4 px, hides a heading that repeats the window title,
keeps buttons and number fields as narrow as their content, and fits table
columns and rows. You can call it again after you add controls.

Help is shown when the user presses F1 over a control. `set_help` writes it, and
the tooltip, for the control and for its label:

```python
set_help(
    self.lsb,
    "Left sidebearing",
    "Space between the left edge of the glyph and its outline, in font units.",
)
assert missing_help(window) == []  # in the test of the tool
```

- Write for a type designer: what the control does to the font, in at most about
  60 words. Say what is not changed, and what to do when a button is off.
- `set_help` raises `ValueError` for a text that only repeats the title, for `|`
  and for a leading `@`, which FontLab treats as commands. Pass glyph, master
  and file names through `escape_help`.
- Studio tabs give the text to the factories of `studios/_kerning_ui.py`:
  `button(owner, layout, "Copy table", self.copy, help="Copies ...")`; `check`,
  `combo`, `spin`, `line_edit`, `number_field` and `row` take `help=` too.
- A Fly window has one action bar with Refresh, Preview Changes, Close and Apply
  Changes at the right. It shows only the buttons that the current tab uses.
  `set_actions(panel, ..., replaces=[self.refresh_button])` hides a button of the
  tab that does the same; `in_tab=("preview",)` says that the tab
  has its own Preview button, so the bar hides Preview Changes on that tab.
- The main button of a window is blue. `FlyWidget` does this for each tab; in
  other windows call `fontlabapp.ui.set_primary(button)`.
- Small dialogs start with `panel_root` and end with `panel_footer` (other buttons,
  status text, main action, Close) from
  `fontlabapp.qt.compact`.

## Font inspectors and editors

Use `from fly.ap import fontui` with the Fontport extra. The **Font UI Lab Demo**
opens three inspectors on a detached UFO sample. To inspect your own borrowed
font, use `fontui.glyph_metrics.show(font)`, `fontui.anchor_components.show(font)`
or `fontui.unicode_order.show(font)`. Keep the returned controller alive. Closing
an inspector leaves the font open.

- `fontui.tabular_audit.show(world)` compares unrounded advances against the first selected row. Refresh rereads the open fonts.
- Master Width Comparison reads fractional widths from a captured native font. Select a glyph occurrence to see missing layers. This requires a registered FontLab font.
- `fontui.ufo_roundtrip.show(font)` exports to temporary storage, reopens and imports the UFO, and reports differences at each step. Only data visible to the adapter can be compared.
- `fontui.representation_notifications.show(font)` shows scripting notifications and representation states. Reading a representation populates its cache.
- `fontui.detached_transform.show(font)` previews an affine transform on a captured glyph and layer. Refresh reads stored data. Save writes a new settings file only.
- `fontui.batch_recipes.show(python=...)` requires Python 3.11+ with Fontport. Choose source UFOs and an output folder outside them. Start creates new files. Cancel stops between files and keeps completed outputs.
- `fontui.kerning_proof.show(font)` keeps its captured font across focus changes. Apply a zero to override group fallback or Delete to restore fallback. Group proofs use the first member. Native edits follow the current master and may refuse fractional values.
- `fontui.kerning_groups.show(font)` lets you set either pair key from a group. Renaming or deleting a group leaves stored pair keys unchanged. Proofs show effective kerning, which can differ from the selected row.

For `transform_editor`, use `on_invalidate()` to clear linked proof before an update,
intensity change, reset or load. Registration follows the initial preview. A
cancelled chooser leaves proof intact. Avoid reentry and check that the new
preview was published before marking it valid.

## Designspace source report

The Source Comparison view offers **Open designspace…** beside its captured-font
refresh control. External reports identify their file and retain the previous
complete report on cancel or failure. Install the existing `fontport` extra.
The Qt-free `fontlabapp.fontui.designspace_sources` module also supports:

```python
from fly.ap.fontui.designspace_sources import compare, render, refresh
report = compare("Family.designspace")
print(render(report))
# Update a view after a complete read:
refresh("Family.designspace", view.setPlainText)
```

For an ordinary Python command-line report (with Fly, App and Fontport installed):

```sh
python "examples/demos/Font Editors/Designspace Source Report Demo.py" Family.designspace
```

`Report` contains ordered sources, axis bounds/maps, design/user locations,
UPM/ascender/descender/xHeight/capHeight/italicAngle, glyph-set differences
relative to source 1, and sorted per-glyph advances/structural diagnostics.
Metrics are raw source units; unset values remain unset. Named source layers
use their glyphs and the UFO's shared font info. Missing glyphs and single-source
reports are not comparable. `refresh(path, set_text)` reads the complete report
before calling the supplied text setter; errors propagate to the caller.

This uses Fontport's FontTools designspace adapter and UFO readers. Continuous
axes and UFO sources are supported; discrete axes, anisotropic locations and
multi-axis mappings are refused. FontTools discards dimensions for undefined
axes during parsing. Compatibility uses App's ordered node types and anchor/
component name sets; it does not certify interpolation or export. No fonts are
written, no Qt is imported and no widget is owned. C5 view wiring, native
PythonQt behavior and ordinary artifact qualification remain open.

## TMetrics and TGlyph windows

`TMetrics.set_text()` uses a successful synchronous refresh from the public
`text_control.textChanged` signal. Observers that change font data or need to
retry a failed refresh after an earlier successful refresh must call `refresh()`
explicitly; `set_text()` does not add a trailing refresh after those observers.

Two modeless windows in `fontlabapp.fontui` follow and edit a FontParts-style
font. Inside FontLab they open on the current font through Fontport, so they
need the `fontport` extra. App includes HarfBuzz shaping. FontLab edits
and Undo/Redo refresh both windows within the follow delay. Their own writes are
recognised and do not refresh them twice.

`show_tmetrics(font=None, text=None)` (`fontlabapp.fontui.tmetrics`) sets text
or `/names` with features, direction, script and language. It draws the
shaped rows with metric lines, glyph boxes, sidebearing marks and kerning, and
reads out the selected glyph's advance, LSB and RSB and the pair before it.
Click or Left/Right/Home/End select; double-click opens the glyph in TGlyph.
The LSB, RSB, Width and Kerning fields write on Return. Alt+Left/Right nudges
the RSB and Ctrl+Alt+Left/Right the pair kerning by 1; Shift makes it 10. On
macOS the kerning keys are Control+Option or Command+Option with Left/Right.
A kerning write to a group pair names the group keys in the status line, for
example `Kerning public.kern1.A/public.kern2.V (group pair for A V): -50.`
Marks (GDEF class mark, or a glyph whose own width is 0 when the font has no
glyph classes) get no kern bar. The Master/layer selector targets glyph outlines and metric writes explicitly.
Kerning can be edited on the default master only. On another master its kerning is
shown, but an edit is refused and changes nothing. Each glyph write uses the
existing named Fontport transaction; native Undo/Redo remains unqualified.
Press Return in the text field to send literal Unicode text to the captured
FontLab Glyph-window block. External text changes refresh the window unless
there is an unsubmitted draft. Named/layer-specific symbol streams stay local.

`show_tglyph(font=None, name=None, layer=None)` (`fontlabapp.fontui.tglyph`)
shows one glyph on an explicit layer: outline, points and handles, start
point, components, anchors and metric lines. Zoom with the wheel, `+`/`-` or
`0` (fit); pan with space-drag or a middle-button drag. Click, Shift-click or
drag a rectangle to select points; drag them, nudge with the arrows (Shift: 10)
or press Delete. `O` toggles selected on/off-curve points while preserving their
coordinates; open endpoints and contours with no remaining on-curve point are
refused. `P` starts the pen tool: the first click places a pending point in
the preview only, the second click writes a two-point open contour, later clicks
add points, clicking the first point closes it, and Escape or a tool switch
discards a pending point. `V` returns to selection. Each gesture writes the
shown layer once. "Follow FontLab current glyph" tracks FontLab's glyph.

In Scriptmix, choose **Metrics > Spacing Studio**. On the **Strings** tab,
click **Open TMetrics window**. For TGlyph, run
`fontlab-python-examples/Scripts/Contours/TGlyph Window.py` in FontLab.

Known limits:

- Live FontLab round-trip is unverified; offline tests use fakes.
- Optional `host=` injection provides text and follow notifications for tests;
  native operation uses the existing Fontport explicit-layer edit boundary.
- The host write refuses glyphs with several, transformed or hinted shapes,
  and fractional anchors.
- A UFO opened through Fontport cannot write glyphs with anchors (a Fontport bug).
- Each auto-repeated nudge is a separate undo step.
- Before the first zoom or pan, the view refits on each live change.
- Deleting points normalises segments: a cubic curve left with one handle
  becomes a line; a quadratic curve keeps its single off-curve point.

## Text reports

Common Glyphs compares all open fonts in the first font's glyph order. Supply
GlyphData production names to resolve names. Use Copy Characters or Copy Original
Report for exact text when ordinary Qt selection normalises whitespace. JSON
escapes preserve NUL and line separators. Charcoal marking is unavailable.

Master Text Comparison opens a new proof with named glyph and layer symbols.
Custom input is single-line. Use UTF-8 presets for paragraph separators.

## Module map

The implementation is grouped by domain under `fontlabapp`:

| Package                                                        | Responsibility                                                                                                                       |
| -------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| `core`                                                         | Application context, host access, guards, histories, signals, completion, utilities and hotkeys                                      |
| `qt`                                                           | Owned widgets, painting, events, layouts, tables, trees, calendars, images, search and completion                                    |
| `glyphs`                                                       | Creation, copies, names, catalog, trees, Unicode, coverage and selection                                                             |
| `proof`                                                        | Reports, inspectors, proof tabs, numeric worksheets and text tools                                                                   |
| `fonts`                                                        | Font information, style names and revision comparison                                                                                |
| `masters`                                                      | Inspection, angles, switching, interpolation, layers, backgrounds and text comparison                                                |
| `components`                                                   | Inspection, creation, writers, recipes and graph views                                                                               |
| `anchors`                                                      | Inspection, writers, copying, coordinates, duplicate and cross-font tools                                                            |
| `contours`                                                     | Geometry, transforms, nodes, selection, diagnostics, SVG commands and point counts                                                   |
| `metrics`                                                      | Advance editing, sidebearings, worksheets, offsets, vertical metrics and alignment zones                                             |
| `kerning`                                                      | Identity, batch editing, groups, symmetry, persistence and proof text                                                                |
| `guides`                                                       | Inspection, records, rewriting, perpendicular guides and editing                                                                     |
| `features`                                                     | Feature code, class cleanup and category XML                                                                                         |
| `hints`                                                        | PostScript hint helpers                                                                                                              |
| `fontui`                                                       | Browsers, editors, feature staging, designspace display and sequence canvas, including the editors moved here from Fontport in 1.2.0 |
| `plugins`                                                      | Native reporter, filter, palette, tool and General plugins with their menu install (see [Plugmix](plugmix.md#plugmix))               |
| `objects`, `ui`, `menus`, `shortcuts`, `signals`, `qtsafe_api` | Additive lazy facades over the domain modules (see the [API map](guides/api-map.md))                                                 |

Feature packages keep host-free entry points in `model.py`; native dialogs and
views live beside them in `ui.py`, `views.py`, or other role-specific modules.
Import these modules directly in new code, for example:

```python
from fly.ap.qt.safe import qt_list
from fly.ap.glyphs.names import model as names
from fly.ap.masters.inspect import model as masters
```

The package root contains only `__init__.py`, `_legacy.py` and domain package
directories. Proof words and kerning texts are packaged in
`proof/random_proof_words.json` and `kerning/kerning_proof_texts.json`.
Tests, examples and captured shim output stay in their existing directories.

### Migration from flat module names

All 382 reviewed old module names remain importable through `fontlabapp._legacy`. Old imports such as
`fontlabapp.qtsafe`, `from fontlabapp import qtsafe`, `fly.ap.qtsafe` and
`importlib.import_module("fontlabapp.qtsafe")` resolve to the same module object
as `fontlabapp.qt.safe`. Existing monkeypatch targets therefore affect the
canonical implementation. New code should use the new domain paths.

The six old names `anchors`, `components`, `guides`, `hints`, `masters` and
`proof` also name domain packages. Their packages lazily expose the moved
implementation's attributes and forward model writes and deletions, including
private monkeypatch targets and patch undo. Each model is a separate normal
module with its canonical name, file and import metadata. The packages retain
their own children, metadata and resource access.
No child implementation or PythonQt module is loaded just by importing a
domain package. Root public exports remain in place; `fontlabapp.fontui` also
received the Fontport editors and active-font feature helpers in 1.2.0.
`application`, `hotkey` and `utils`, including their old child module names,
are aliases under `core`.

The Vanilla tombstone is importable for alias identity, but requesting
`VanillaSession` still raises its Glyport migration error and imports no peer.

The retained stdlib-only [migration tool](https://github.com/fontlabcom/fontlab-fontlabapp/blob/a5a8732e4cdf2cd5a5bfb75f51f33708868cdec3/tools/restructure.py) and
[reviewed mapping](https://github.com/fontlabcom/fontlab-fontlabapp/blob/a5a8732e4cdf2cd5a5bfb75f51f33708868cdec3/tools/fontlabapp-mapping.json) document the historical
one-off migration that produced this layout. They are migration evidence,
not a maintenance command to rerun on the current source tree.

## Moved in 1.2.0

App never imports Glyport and imports Fontport only inside `fontlabapp.fontui`,
behind the `fontport` extra. FontLab editors and active-font feature helpers
belong in App. Fontport owns
DesignSpace/UFO/fontParts and its FontLab backend. Install
`fontlab-fontlabapp[fontport]` for these editors; native operations still need
FontLab's PythonQt and existing event loop.

| Old                                                                                               | Current home                                | Compatibility                                                                    |
| ------------------------------------------------------------------------------------------------- | ------------------------------------------- | -------------------------------------------------------------------------------- |
| `fontlabapp.vanilla.VanillaSession` / `fontlabapp.core.legacy.vanilla.VanillaSession`             | `fontlab_glyport.ui.session.VanillaSession` | Session access/from-import raises `ImportError`; module imports remain available |
| `fontlab_fontport.ui` factories/modules                                                           | `fontlabapp.fontui` matching names          | Old access raises `ImportError` with the new home                                |
| `fontlab_fontport.feature_blocks`                                                                 | `fontlabapp.fontui.feature_blocks`          | Deprecated lazy forwarder; Fontport's `fontlab` extra supplies App               |
| `fontlabapp.core.scripting.read_feature_blocks`, `fontlabapp.core.scripting.write_feature_blocks` | `fontlabapp.fontui.feature_blocks`          | Restored lazy function wrappers                                                  |
| extras `[fontedit]`, `[fontsequence]`                                                             | `[fontport]`                                | Install the current extra                                                        |
| `fontlabapp._qtsafe`                                                                              | `fontlabapp.qt.safe`                        | Old import raises `ModuleNotFoundError`                                          |
| text match on "main window not found"                                                             | `fontlabapp.qt.safe.MainWindowNotFound`     | Same text and `RuntimeError` base                                                |

Example: `from fontlab_fontport.ui import kerning_editor` becomes `from fly.ap.fontui import kerning_editor`; `import fontlab_fontport.ui.kerning` becomes `import fly.ap.fontui.kerning`.

The lazy factories on `fontlabapp.fontui` preserve their signatures:

| Factory                                                          | Purpose                                 |
| ---------------------------------------------------------------- | --------------------------------------- |
| `font_info_editor(font, parent=None, on_apply=None)`             | Stage font information                  |
| `groups_editor(font, parent=None, on_apply=None)`                | Edit groups                             |
| `kerning_editor(font, parent=None, on_apply=None)`               | Inspect/edit kerning                    |
| `transform_editor(font, name=None, parent=None, on_change=None)` | Preview affine glyph transforms         |
| `batch_panel(recipe, parent=None, on_finish=None, python=None)`  | Run a UFO recipe in a child interpreter |
| `glyph_sequence(font, parent=None, on_select=None)`              | Preview placed glyph sequences          |

Importing the facade loads neither Qt nor Fontport. Call a factory inside
FontLab, retain the handle, and call `close()` when finished. Batch requires an
installed Python 3.11+ with Fontport; pass `python=` or set
`FONTLABAPP_BATCH_PYTHON`. See [the transform example](https://github.com/fontlabcom/fontlab-fontlabapp/blob/a5a8732e4cdf2cd5a5bfb75f51f33708868cdec3/examples/font_transform.py).
`fontui.feature_blocks.read_feature_blocks(package)` reads ordered VFJ source;
`write_feature_blocks(package, expected, updated, references=..., undo_name=...)`
checks the active font, source snapshot and glyph references, restores the master,
and returns `{"changed": 0 or 1}`. Unexpected host failures can leave partial changes.

## Demo scripts

The developer examples in `examples/demos/` show how to use App through `fly.ap`.
They stay out of FontLab’s Script menu. With a font open, open and run
**Kerning Inspect Demo.py** from `examples/demos/Kerning/` in FontLab’s Script panel.

Named but not run, and why. The coverage test counts a module that a demo names, so some are named or summarised without running, for these reasons:

- `components.panel`, `contours.panel`, `anchors.panel` and `guides.rewrite` hold the writer panels of the component, contour, anchor and guide scripts, and `contours.copy` and `anchors.edit` copy contours and run point transactions. Their buttons change glyphs, so Component Writers, Contour Panels, Anchor Plans and Guide Plans compute the plans on made-up data and only name the panels.
- On macOS, `core.hotkey.HotkeyManager.run()` installs a Quartz event tap on
  the current run loop and returns. In FontLab, call it on the main thread.
  `stop()` removes the tap and leaves FontLab's run loop running.
  `run(block=True)` is for a caller with an application context and no running
  loop. Global capture needs Accessibility permission and still needs native
  verification. Windows raises `NotImplementedError`. Signals And Hotkeys
  only checks whether the backend can load.
- `core.legacy`: `examples` launches relocated scripts with `runpy`, and `vanilla` is a tombstone that raises `ImportError` naming Glyport. Core Utilities shows their summaries.
- `fontlabapp.ui.actions`, `canvas`, `dialogs`, `panels`, `widgets` and `windows` re-export objects of `qt` and `core`. Owned Lifetime runs `create_widget`, `create_panel` and `create_dialog` through that facade; the rest need live native objects or act on FontLab (`actions` triggers menu items, `canvas` registers painters on the glyph editor, `windows` wraps native glyph and preview windows), so Toolkit Reference lists their `__all__` only.

Six demos open the same window as a Scriptmix tool, so running one closes the other: Glyph Map and Character Map, Glyph Tree and Glyph Metadata Tree, Component Graph (App) and Component Graph (Scriptmix), Spacing Offset and Sidebearing Offset Preview, Find Files and Find Font Files, Image Viewer and Reference Image Viewer.

Browse the category folders under `examples/demos/` for the full list. FontParts editors require the `fontport` extra. Object JSON requires FontLab 9.1 or later. Check each demo’s safety notes before running it on a working font.

## Object JSON (FontLab 9.1)

FontLab 9.1 writes glyphs, layers, elements and contours as object JSON (`"dataType": "com.fontlab.objects"`) and reads that JSON back into detached objects. `fontlabapp.objects.json_data` parses and edits the JSON in plain Python (`Envelope`, `describe`, `rename_glyphs`, `unique_glyph_names`, `filter_layers`, `set_advance_width`) and wraps the native calls (`export`, `decode`, clipboard and file helpers). `paste_glyphs` creates new glyphs through `create_glyphs` (each glyph its own Undo step, the outlines one more), with names made unique; a Unicode value already in the font or earlier in the paste is dropped with a note, and a name that may make FontLab rebuild automatic glyphs is skipped unless `allow_rebuild=True`. If the write stops part way, the scripts report what exists and point to Edit > Undo; `paste_shapes` adds shapes or contours to one layer as one Undo step. `decode` always hands FontLab a `QByteArray`: Python `bytes` crash FontLab 9.1.9812. On FontLab 9.0 the Objects scripts say they need 9.1 and change nothing.

`fontlabapp.vfjo` (VFJ Objects) puts the same JSON into a python-box tree for scripts: `vfjo.from_glyphs()`, `vfjo.load(path)` or `vfjo.from_clipboard()` return `Objects`, whose `data` reads as `objs.data.glyph.layers[0].advanceWidth`. Reading a missing key raises, and a misspelt new key raises `UnknownKeyError` (`vfjo.add_key` adds one on purpose). `move`, `scale`, `edit_nodes`, `rename`, `set_width` and `add_suffix` edit the tree; components and transformed elements change their transform, anchors, guidelines and hints follow, and `edit_nodes` refuses a change in point count. `vfjo.paste` passes the result to `paste_glyphs` or `paste_shapes`, with the same Undo steps.
