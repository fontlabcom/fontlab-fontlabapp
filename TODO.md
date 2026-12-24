---
this_file: TODO.md
---

# FontLab App: open work

Larger work is in the [plan](PLAN.md). For a check that writes to a font, compare the whole font after Apply, Undo, Redo, save and reopen. For a window, check both themes, small displays, resizing, a failed Close, cleanup and opening it again. Run these checks with matching installed packages, after the recovery and admission step of the owner's decision D43. The WP, S and E numbers come from the original work lists of issues 242, 250 and 253.

## Release

- [ ] Publish to PyPI: PyPI and the GitHub releases have 1.2.44; the Fly windows start with 1.2.45, which has only a tag.
- [ ] Install the released App, Fontport, Fly and Pens into a clean FontLab 9.2. Check that fontTools and uharfbuzz arrive and that Text Editors Lab shapes text on the default master.
- [ ] After the next push, check the [published documentation](https://code.fontlab.com/fontlab-fontlabapp/): the Fly windows page and the API map must match the source.

## Fly windows and preview

- [ ] Run the 244 of 285 tools that were not run live after the last changes. Look for errors, clipped text and missing F1 help. Start with a fresh FontLab and stop at 15 GB of memory.
- [ ] Check the live writes one at a time on a small font: Kerning Batch (all actions), Slant, Smart slant, Rotate, Ascenders, Superaligner, Nudge, Overlap, Simplify, Curve Editor, Rename, Suffix, Unicode, Duplicates, Batch notes, Tags, Marks, Names, Version, Trial, Append to feature, Random alternates and Case Pairs.
- [ ] Look at every Fly window and preview in the light theme.
- [ ] Compare the windows and palettes with the controls of FontLab itself: small displays, windows kept inside the screen, splitters, kept sizes, and the four tables of E01.
- [ ] Test Fly windows, previews and their first size in FontLab for Windows.
- [ ] Measure the memory of the whole-font loops that still read FontLab objects (Fontlab/fl#8772): `guides/inspect/model.py`, `core/sharing.py` and `masters/layers/extrema/native.py`. Before you use FontGate there, prove live that it returns the same automatic-layer flags, components and bounds.
- [ ] Labs tabs with an empty preview: set `uses_preview = False` and give each a blue button.
- [ ] Correct two faults of the action bar: `more=` buttons added after the window is shown keep the larger font, and `set_actions(replaces=...)` overwrites the F1 help of the button.
- [ ] Decide which twin stays: `studios/outline_doctor`, `transform_studio` and `align_nudge`, or the `fontui/outline_*.py` windows that the menu opens.
- [ ] Find the cause of the crash in about half of the parallel test runs (`-n 6`), at `QTextDocument` in `feature_source.py`. Check the native lifetime of Master Text separately.
- [ ] When FontLab fixes them, remove the workarounds: `core/history/_dependents.py` (fl#8770), the empty Undo step before a font-level change (fl#8768), backup names without `@` in `studios/layer_manager/_use_master.py` (fl#8769) and `stop_background_save` (fl#8771). Also follow fl#8767 and fl#8772.

## Checks in FontLab: install, plugins and shared UI

- [ ] Install, reinstall, interrupted uninstall and startup block removal on macOS and Windows, in a disposable user folder. Check the files and receipts that stay.
- [ ] Migration to lowercase plugin bundles: conflicts with changed or foreign targets, bootstrap and partial failures. Count the 50 Plugmix Demo bundles after a restart.
- [ ] Extensions at launch, Tools registration and selection, Window panels, Reporter toggles, View synchronization and Hide All.
- [ ] Reporters: paint failures, changing messages, same-named classes, replaced instances, cache reset, teardown, three columns, rescans and long names. Kern Indicator: junctions, signs, zoom limits, zero omission. Em Star Polygon from its Glyph window.
- [ ] Canvas watch: timer reuse and failed construction, replacement, last removal, reentrant sinks, getters in flight, repaint, painter ownership, both ID reads and mouse or token removal.
- [ ] `examples/native_ui.py`, TypeRig and Fly startup. The bridge crash fl#8657 that blocked this was not seen on 9.2.9835.
- [ ] `qtsafe`, Drawing and EditorPainters on the GUI thread, with mapping, failed painting and teardown.
- [ ] OwnedMenus removal inside callbacks, title-bar Close, and the Glyport plugin, filter and export dialogs with colour, alpha, cancel and quiet mode.
- [ ] Window priority for shared launchers, Examples, 12 failed constructors, child and print panels and 18 warning or question routes. Retry a refused Close.
- [ ] Controls and layouts: Cocoa, Vanilla, NIB and plugin layouts, keyboard and resize events, numeric limits, selection, nested callbacks, deferred signals, calendars, glyph trees, completers, both sort and filter profiles, and Pattern Lab.

## Checks in FontLab: text, preview and font data

- [ ] TMetrics on a large font: first and warm typing time in the panel and the Glyph window, width edits from outside, slash-name misses, master switches both ways, signed kerning, RSB nudge and write echoes.
- [ ] Edits from TGlyph and TMetrics to literal Glyph-window text and back. Check named and layer-specific text separately before writing is enabled.
- [ ] TGlyph: smooth-only redraw, selected points, cancelled gestures, same-name glyphs across fonts. The embedded view must refuse O, drag, delete, nudge, clipboard and direct edits.
- [ ] Font Info: all 24 fields, scrolling, drafts and read-only refusals. Node Table: actions, history and a height below 420 px. Anchor and Unicode tables: repeated and non-BMP selections. Table Filter: its five actions. Scroll Glyph Browser and Node Counts on Lato.
- [ ] Master Text: binding (fl#8576), all master and layer slots, delimiters, IME, UTF-16, NUL and settings. Load `MasterBlaster-presets.txt` from the Scripts folder of a disposable user folder. Keep multiline input off and the original presets out of the packages.
- [ ] Both Character Maps, Text Holder, Find Files, both Image Viewers, printing and system file choosers: painting, clipboard, NUL, IME, Return history, decoding, progressive results and cancellation.
- [ ] Drag all six drag handles (E06) to Finder or a Glyph text bar and check the data. Click a Glyph Review Priorities star with the mouse.
- [ ] Object JSON and vfjo demos in 9.1 or later: import, skipped glyphs, active layers, selection and shapes pasted by hand. Check the refusal in 9.0.

## Checks in FontLab: tools that write

- [ ] All studios: one named Undo per Apply, also for Component Studio deep history, Derived Glyphs creation, and Advance Widths and Anchor Transfer across fonts.
- [ ] The five coordinate filters on Bold-only, mixed-layer and multi-glyph selections: translations, deletion guards and refusal reasons.
- [ ] The kerning studios: missing and refused history hooks, active cell editors, drafts across Undo, fresh pair identities, frozen columns, refusal of a stale Apply, and refusal on other masters with their name.
- [ ] Spacing Studio, Metrics and Zero-Width Marks: controls, offsets and targets after Undo and Redo, reference and clipboard data, "Only marks", dependency consent, and refusal after a font switch or close.
- [ ] Base and composite must not shift twice in Scale Advances, Round Advances, Tabular Width, Italic Sidebearings, Copy Metrics From Reference, Sidebearings Tuner and Zero-Width Marks.
- [ ] Scale kerning by 0.5 in memory: the refusal names master, pair and value. Edit another master through Fontport and compare the fraction before and after Undo and reopening.
- [ ] Compare all 378 Cutoff and Symmetry cases, with zero, absence and old names with a leading `@`.
- [ ] The ten outline editors (WP05): topology, raw flags, shape notes, previews and refusals. Edit a and o in Lato and check that aacute follows Outline Doctor and Transform Studio.
- [ ] The nine identity and feature tools (WP07, 31 tabs): names, encoding, duplicate Unicode, tags, marks, notes, exact feature text, U+2029 refusal, Style Linker instances and export.
- [ ] The report tools (WP08): tab targets, sorting, alignment and proofs; Open Contours gap markers; Nodes Near Zones tolerance and double-click.
- [ ] The labs (WP09, WP10): 51 profiles in nine labs and all 16 teaching labs for IME, deferred MIME, sorting, local master switches, Escape, font-switch refusals and writers. Run GetGo with no document.
- [ ] Stem Blend with the Glyph window of the same glyph open: one named Undo and exact nodes. If it fails, pass the window to the history commit.
- [ ] Repeated writes of Metrics, Names, Anchors, Components and Contours, and one Undo for two visible glyphs in Glyph, Metrics and Kerning windows.
- [ ] In-place and detached transforms: Smooth flags, notes and manual composites in Centre In Advance, Zero-Width Marks, Italic Sidebearings and Transform Background.
- [ ] Component counts on a base with several elements, marks in automatic layers, glyph creation, contour copy, layer tabs and rebuild refusals.
- [ ] Alignment zones and master metrics on both masters: three refusals, one Undo step, queue, tags, locks and `ps_zonesT/B` against the guides.
- [ ] Node Duplicator (current, all and handles), Italic Angle, both scopes of Raise Ascender, background clearing and Perpendicular Guides on all four test fonts: partial failures, deadlines, dates and cleanup.
- [ ] Glyph charts, text and named tabs, context, random and kerning proofs: additive selection, exact symbols, repeats, empty scopes and tab ownership.

## Checks in FontLab: reports, comparison and files

- [ ] Common Glyphs with the system clipboard, Case Coverage proofs, and Smallcap Consistency with modern and old findings on both group sides.
- [ ] Compare with the original tools: Text Simplifier, extrema, bracket layers, compatibility, both worksheets, graph panels, Near Miss, Point Counter MIME, Dangerous Offcurves and Small Contours.
- [ ] Open Fonts, Master Compatibility, Node Counts, Master Width, Interpolation, Tabular Width Audit and Designspace Source Comparison: stale targets, missing locations, mixed outlines, external layers and a kept report after a failure. Also Tool capture, component opt-in and teardown (issue 234).
- [ ] Kerning Proof, Group Explorer and Detached Transform on two fonts: both previews, overrides, refusals, readback, pending edits and complete cleanup.
- [ ] Feature Source and Proof against exact UFO text. UFO Roundtrip with pending edits and deadlines. Representation Explorer notifications, cache and cleanup.
- [ ] Batch UFO Workbench with no font, external Python, cancellation and Close: reopened geometry, child exit and removal of scratch files, with sockets on macOS and pipes elsewhere.
- [ ] Pens paths and area on explicit layers and elements with installed App and Fontport. Retest Glyport VanillaSession, Font Info, Groups, Features and the batch editors.

## Defects

- [ ] In `paste_glyphs` (`objects/json_data.py`), skip automatic rebuilds before names and Unicode values are reserved for later glyphs.
- [ ] Find the dotless and default recipes that `auto_candidates` (`glyphs/creation.py`) misses. Keep `auto_changes` and the consent until the prediction is reliable.
- [ ] Reproduce stale automatic layers after Redo of Add Glyph on a Regular-only font that can be shared. Describe reopening as the recovery and report the defect.
- [ ] Recheck `contentLocked` on locked and unlocked outlines (fl#8637). Compare locks from the component UI with `locked` in VFJ, and restore the prototype guard if they differ.
- [ ] Reproduce the rounding of fractional kerning in VFJ. Align the refusals of App and Fontport only after a test of the loss on an untouched master.
- [ ] Remove duplicate Undo rows without a change for TMetrics kerning, empty Fontport layers and Suffix Substitution, and keep the notifications.
- [ ] If feature Undo fails again, record the active font ID, the writer and both history states before you report it.
- [ ] Move Vertical Metrics off `write_font_info` and its `UpdateAll`. Check Names and Version first and prove one Undo.
- [ ] Show and log read failures of Node Table when it follows a change. Decide whether a glyph switch changes its target.
- [ ] TGlyph: do not refit on live changes before the first zoom. Read once for each notification, and compare the font as well as the glyph name.
- [ ] TGlyph: detect reordered points of the same type before a selection is reused or an edit is written.
- [ ] Reproduce the NaN failure of the coordinate filter. Decide whether a new selection alone makes a plan stale. Replace `outline_shapes(layer)[1]` with named values.
- [ ] Replace the references to WORK.md in `src_docs/md/assets/NOTICE` with evidence or open checks.
- [ ] Recheck the four fixes and the native probes of issue 211 against the current code.
- [ ] Check affine singular limits, Matrix types, main-window identity and non-finite painter cleanup. Reproduce dialog coercion, duplicate layer scans and the anchor refusal text before you change them.

## Features

- [ ] Show the name of the active master in the "Current master" entry of TMetrics. Decide with the owner whether an LSB edit moves guidelines.
- [ ] Undoable kerning writes on other masters, when Fontport supports them. Decide whether pairs with stale classes may be deleted.
- [ ] Group repeated TGlyph nudges into one Undo step.
- [ ] Named and layer-specific Glyph-window text, and feature edits with a literal U+2029, without loss.
- [ ] Charcoal marking of Common Glyphs in all fonts, after fl#8564 gives mark history for glyphs only. Keep inherited layer marks.
- [ ] Alignment Zones menu, after the zone and metrics writers pass in FontLab. Zone serializer capture stays on hold until its data format is proven (fl#8554).
- [ ] Finish Resistenza ShortNames from `fonts/style_names.py` and check the names of exported instances.
- [ ] Compare the Node Inspector variants and WP04 and WP07 with the current source, port missing actions, and check that the "i" button shows the credits of each studio.
- [ ] Close the gaps S28–S36 and S56–S58 (WP08). Embed Revision Compare and add the TMetrics sidebearing overlay before the single tools are removed.
- [ ] Check that S27, S55, S59 and S60–S66 match their old launchers before adoption: reference images, geometry and master audits, revision and metric reports. Keep Live Glyph Info and the TGlyph routes until then.
- [ ] Match the WP10 labs to the WP09 profiles and the Examples tests. Compare the lessons, compatibility launchers and menu lists (WP11, WP12).
- [ ] Issue 234: finish the 18 workflows against the 8,723 obligations, and link catalogue entries to commits that contain their source. The list of obligations is lost and must be restored or made again.
- [ ] Check archives, rebuilt wheels, two fresh installs, RECORD and import origins for the matching App, Scriptmix, Plugmix and Fly versions.
- [ ] Check the App-before-Plugmix migration, conditional sibling dependencies, and the installers of GrabLab, Python Examples and Aidus Agentus against foreign targets.
- [ ] Finish 27 checks of constructors, parent deletion and disconnection for Examples.
- [ ] Look for external callers after one migration release, then remove the Plugmix shim and the Vanilla tombstone.
- [ ] Finish the remaining original tools and reporters against the 130 samples. Verify the release ancestry of D11, D12 and D17 and the downloaded R053 for the two additions.
- [ ] Review the 53 mixed or MIT headers, the native UI licence and the package metadata with the owner. Keep third-party NOTICE terms and update the Sansomatic checks of Scriptmix together.
- [ ] Compare Point Counter with Reza Bohloul's original when it is lawfully available, and check its credit.
