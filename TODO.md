---
this_file: TODO.md
---

# FontLab App

The [plan](PLAN.md) gives the shared test conditions and release requirements. Issue 123 remains paused. Private Pages and publication need owner approval. For Issue 234 upstream defects, include a privacy-safe reproducer and suggested fix in [fontlab/fl issues](https://github.com/fontlab/fl/issues) only. Do not open Proteus, FontGate or pyfontgate pull requests.

**Closed in source.** Paths below are relative to `src/fontlabapp/` unless they start at the repository root.

- Kerning Studio, Spacing Studio and Metrics subscribe to history in `studios/kerning_studio/app.py`, `studios/spacing_studio/app.py` and `metrics/panel/ui.py`. The Pair Editor tracks stale drafts in `studios/kerning_studio/pairs.py`.
- Compact defaults and inspector layout have regression tests in `tests/test_compact_default.py` and `tests/test_issue253_reporters_inspectors_layout.py`. Node Table follows history in `fontui/teaching_writers/node_table.py`.
- TMetrics reuses outlines and reads current-master kerning. See `tests/test_fontui_tmetrics_outline_once.py`, `tests/test_tmetrics_font_reads.py` and the v1.2.40 Lato readback in [CHANGELOG](CHANGELOG.md).
- Selected-layer filters handle translated coordinates in `plugins/filters/apply.py` with cases in `tests/plugmix/test_filter_coordinates.py`.
- Style Linker has a panel and `apply_links` in `glyphs/identity_tools/character_consistency/style_linker.py`. The teaching labs have a host in `fontui/teaching/host.py` and writers in `fontui/teaching_writers/`.
- Shared Pens draw the paths in `contours/transform/model.py` and measure area in `contours/selection/model.py`. `pyproject.toml` requires Pens, fontTools and uharfbuzz.
- `install.vfpy` delegates to Instamix. [WORK](WORK.md) records the Issue 271 template match. [PLAN](PLAN.md#delivery-checks) now requires Scriptmix S1/S2 after UI wording changes.
- The batch recipe demo filename is pinned by `tests/test_fontui_batch_recipes_demo.py`. The [changelog](CHANGELOG.md) records P2 generated-page parity.

## Native checks for the owner

Use matching installed packages and check cached code origins. Run only on owned fixtures after D43 recovery and admission. Preserve unrelated fonts, selection, pending edits, caches and history. For each writer, compare the whole font after Apply, Undo, Redo and save/reopen. For each window, test both themes, failed Close, cleanup and reopen.

- [ ] Test App install, reinstall, interrupted uninstall and startup block removal on macOS and Windows. Use a disposable user folder and check retained files and receipts (I-4–I-11).
- [ ] Check lowercase bundle migration, conflicts with modified or unowned targets, bootstrap and partial failures. Optionally count the 50 Plugmix Demo bundles after restart.
- [ ] Verify Extensions discovery at launch, Tools registration and selection, Window panels, Reporter toggles, View synchronization and Hide All.
- [ ] Test reporter paint failures, changing messages, same-named classes, replacement instances, bounded cache reset and teardown.
- [ ] Check Kern Indicator junctions, signs, zoom limits and zero omission. Check Em Star Polygon from its Glyph window.
- [ ] Exercise canvas timer reuse, watch replacement, last removal, reentrant sinks, in-flight getters, repaint and registration. Check both ID reads and mouse/token removal.
- [ ] Test canvas timer/filter construction failures, connection cleanup, painter ownership, falsy handles and view failure reset on reopen.
- [ ] Recheck `examples/native_ui.py`, TypeRig and Fly startup after the Remopy bridge crash in fontlab/fl#8657 clears.
- [ ] Verify qtsafe, Drawing and EditorPainters on the GUI thread, including mapping, failed painting and teardown.
- [ ] Test OwnedMenus removal inside callbacks, title-bar Close and Glyport plugin, filter and export dialogs. Check colour, alpha, cancel and quiet mode (N267).
- [ ] Check priority for shared launchers, Examples, 12 failed constructors, child and print panels and 18 warning/question routes. Retry refused Close.
- [ ] Run Scriptmix vfjo and Object JSON demos in 9.1. Test import, skipped glyphs, active layers and selection. Paste shapes manually and check 9.0 refusal.
- [ ] Check that a clean App install supplies fontTools and uharfbuzz. Shape text on the default master in Text Editors Lab.
- [ ] Time TMetrics panel and Glyph-window typing on i2-lato with current Fontport and 630edf1. Capture first and warm frames, external width edits and slash-name misses.
- [ ] Switch masters both ways. Check TMetrics outlines, widths, signed kerning, RSB nudge, hint_check, write echoes and other windows’ cached layer handles after refresh.
- [ ] Test bidirectional TGlyph/TMetrics edits and literal Glyph-window text. Check named and layer-specific streams separately before enabling writes.
- [ ] Verify TGlyph smooth-only redraw, selected points, structural cancellation, view retention and same-name glyphs across fonts.
- [ ] Check embedded TGlyph refuses O, drag, delete, nudge, clipboard and direct edits. Exercise failed Close in both editors.
- [ ] Compare every Issue 253 window and palette to FontLab controls. Capture both themes, small displays, frame clamping, splitters, preview halves and retained resize.
- [ ] Check all 24 Font Info fields, compact and default scrolling, fixed controls, drafts and read-only refusals.
- [ ] Check Master Text binding (fontlab/fl#8576), all master/layer slots, delimiters, proof dispatch, IME, UTF-16, NUL, settings and parent destruction.
- [ ] Load `MasterBlaster-presets.txt` from a disposable FontLab user folder’s Scripts directory. Keep multiline input disabled and exclude original presets and executables from distributions.
- [ ] Check Node Table actions, history and fit below 420 px. Check Anchor/Unicode tables, repeated and non-BMP selections, resizing and scroll.
- [ ] Verify three Reporter columns on Qt 5, all toggles, rescans, long names and live glyph/master previews. Scroll Glyph Browser and Node Counts on Lato.
- [ ] Check E01’s four tables on small displays and Table Filter’s five actions, eight readable rows per view and content-sized columns.
- [ ] Run all five coordinate filters on Bold-only, mixed-layer and multi-glyph selections. Check translations, deletion guards and refusal reasons.
- [ ] Test all eight WP03 studios, including missing and refused history hooks. Check Kerning Studio’s two controllers, active editors, staged drafts across history, fresh pair identities, frozen columns and stale Apply refusal.
- [ ] Check Spacing Studio retains controls, offsets and targets across history. Refresh reference and clipboard data and require explicit Preview after invalidation.
- [ ] Test Metrics and Zero-Width Marks “Only marks” after Undo/Redo. Check manual Refresh, dependency consent and refusal after font switch or close.
- [ ] Check composite/base double shifts in Scale Advances, Round Advances, Tabular Width, Italic Sidebearings, Copy Metrics From Reference, Sidebearings Tuner and Zero-Width Marks.
- [ ] Verify non-default-master write refusals name the target in Kerning Studio and TMetrics and leave history unchanged.
- [ ] Scale kerning by 0.5 in memory. Check refusal names master, pair and value. Edit another master through Fontport and compare the fraction before and after Undo and reopen.
- [ ] Compare all 378 Cutoff/Symmetry cases, including zero, absence and legacy leading-@ names.
- [ ] Exercise all ten WP05 editors. Check topology, raw flags, shape notes, staged previews and refusals. Edit Lato a/o and verify aacute follows Outline Doctor and Transform Studio.
- [ ] Test all nine WP07 tools and 31 tabs. Check names, encoding, duplicate Unicode, tags, marks, notes, exact feature text, U+2029 refusal and Style Linker instance writes and export.
- [ ] Check WP08 tab targets, sorting, numeric alignment, resizing and proof rendering. Test Open Contours gap markers, Nodes Near Zones tolerance and double-click actions.
- [ ] Test WP09’s nine labs and 51 profiles for IME, deferred MIME, source identity, numeric sort, editor retention, local master switches, Escape and dock cleanup.
- [ ] Drag all six E06 handles to Finder or a Glyph text bar and verify payloads. Click a Glyph Review Priorities star with the mouse.
- [ ] Run all 16 WP10 labs, checking staged Refresh, preview layers, font-switch refusals and writers. Run GetGo separately with no document.
- [ ] Apply Stem Blend with the same glyph’s editor open. Check one labelled Undo and exact nodes. If it fails, pass the editor window to the history commit.
- [ ] Check one labelled Undo per studio Apply, including Component Studio deep history, Derived Glyphs creation steps and cross-font Advance Widths and Anchor Transfer.
- [ ] Exercise shared Metrics, Names, Anchors, Components and Contours writers repeatedly. Check package notifications and one Undo for two visible edited glyphs in Glyph, Metrics and Kerning windows.
- [ ] Compare in-place and detached transforms on Smooth flags, notes and manual composites in Centre In Advance, Zero-Width Marks, Italic Sidebearings and Transform Background.
- [ ] Check component reference counts on a multi-element base, mark propagation to automatic layers, glyph creation and contour copy, exact layer tabs and rebuild refusals.
- [ ] Run the external `issue122-native2/drivers/p2_app.py` on both masters for zones and master metrics. Check three refusals, one history step, queue, tags, locks and `ps_zonesT/B` against guides.
- [ ] Test Node Duplicator’s current, all and handles actions on all four fonts, including window priority. Verify Italic Angle on the same fixtures.
- [ ] Check both scopes of Raise Ascender and background clearing plus Perpendicular Guides. Inspect queue disclosure, dates, partial failures, deadlines and interrupted cleanup.
- [ ] Test additive selection in duplicate and filtered chart cells. Run `p2_app.py` m1 for selection and master switching without UpdateAll.
- [ ] Test text and named tabs, eight context proofs, random proofs, four kerning proofs and group peers for exact symbols, repeats, empty scopes and tab ownership.
- [ ] Verify Common Glyphs reports and OS clipboard, Case Coverage proofs and inactive-view selection, and Smallcap Consistency’s modern and legacy findings and both group sides.
- [ ] Test Text Simplifier, extrema, bracket layers, compatibility, both worksheets, graph panels, Near Miss, spinboxes, sliders and report pairs against original results.
- [ ] Check Point Counter MIME, Dangerous Offcurves equivalence and exact proof layer, and Small Contours destruction on Close, button and Escape.
- [ ] Check both sort/filter profiles, calendars, glyph trees, completers and Pattern Lab for virtuals, locale, menus and refresh.
- [ ] Test Cocoa, Vanilla, NIB and plugin layouts, keyboard and resize events, numeric limits, choices, selection, nested callbacks and deferred signals.
- [ ] Check both Image Viewers, high-DPI resources, accessory dialogs, OS choosers and printing.
- [ ] Test both Character Maps and Text Holder for painting, clipboard, NUL, IME, replacement, Return history and persistent frame recovery.
- [ ] Check both Find Files directory controls, popups, history, decoding, progressive results, desktop opening and cancellation.
- [ ] Verify Issue 234 Tool capture, component opt-in, Task 12 teardown and Tabular Width Audit painting.
- [ ] Check Open Fonts, Master Compatibility, Node Counts, Master Width and Interpolation previews for stale targets, master identity, missing locations and mixed outlines.
- [ ] Test Designspace Source Comparison’s external layers, metrics, glyph sets, compatibility, chooser and retained report after failure.
- [ ] Verify Kerning Proof and Group Explorer on two fonts, both previews, representative overrides, group refusals, readback and four-owner cleanup.
- [ ] Check Detached Transform’s captured layer, generation, current proof, borrowed caches, pending edits and all three cleanup acknowledgements.
- [ ] Check Feature Source and Proof against exact UFO text. Exercise UFO Roundtrip with pending edits and deadlines and verify Representation Explorer’s notifications, cache and observer cleanup.
- [ ] Run Batch UFO Workbench with no font, external Python, cancellation and Close. Compare reopened output geometry and verify both cleanup acknowledgements, child exit and scratch removal on Darwin sockets and other platforms’ pipes.
- [ ] Verify shared Pens paths and area on explicit layers and elements with installed App and Fontport. Retest Glyport VanillaSession, Font Info, Groups, Features and batch editors.

## Defects

- [ ] In `objects/json_data.py::paste_glyphs`, skip automatic rebuilds before reserving names and Unicode values for later glyphs.
- [ ] Fix missed dotless and default recipes in `glyphs/creation.py::auto_candidates`. Keep `auto_changes` and consent checks until prediction is reliable.
- [ ] Reproduce stale automatic layers after Add Glyph Redo on a shareable Regular-only fixture. Document reopening as recovery and update the unfiled report 18 draft.
- [ ] Recheck `contentLocked` on locked and unlocked outlines for fontlab/fl#8637. Compare UI component locks with VFJ `locked` and restore the prototype guard if they differ.
- [ ] Reproduce VFJ fractional kerning rounding (report 37). Align App and Fontport refusal scope only after testing loss on an untouched master.
- [ ] Resolve duplicate no-op Undo rows for TMetrics kerning, Fontport empty layers and Suffix Substitution without losing notifications.
- [ ] If feature Undo fails again (F19-1), capture active font ID, writer and both history states before filing.
- [ ] Migrate Vertical Metrics off `write_font_info` and its UpdateAll. Check Names and Version callers before narrowing the helper and verify one native Undo.
- [ ] Show and log Node Table `follow_change` read failures. Confirm whether glyph or context switches should change its target.
- [ ] Stop TGlyph refitting on live changes before the first zoom. Read once per notification and match font as well as glyph name.
- [ ] Detect same-type point reorders before reusing TGlyph selections or committing edits.
- [ ] Investigate the intermittent Qt teardown crash in `tests/_text_lab.py` and Master Text’s unconfirmed native lifetime failure.
- [ ] Reproduce the coordinate-filter NaN failure and check whether selection alone should invalidate a plan. Replace `outline_shapes(layer)[1]` with named unpacking.
- [ ] Investigate the partial-disconnect test failure and compare regenerated shim output with the delivered source.
- [ ] Reconcile the eight WP05 G12 panel overrides with installed public hooks and resolve the B09 nonblocking read fixture errors.
- [ ] Reconcile API-map counts with source and verify both provenance hashes, immutable links and generated output.
- [ ] Replace stale WORK references in `src_docs/md/assets/NOTICE` with specific evidence or open checks and regenerate the site.
- [ ] Recheck Issue 211’s four fixes and native probes against Issue 207 and the later 208/209/M12 changes.
- [ ] Check affine singular limits, Matrix types, main-window identity and non-finite painter cleanup. Reproduce dialog coercion, duplicate layer scans and anchor refusal wording before changing them.

## Features

- [ ] Show the active master name in TMetrics’ Current master control. Review raw text observers and decide with the owner whether LSB edits move guidelines.
- [ ] Add undoable non-default-master kerning writes when Fontport supports them. Decide whether to allow deleting stale-class pairs.
- [ ] Group auto-repeated TGlyph nudges into one native Undo step.
- [ ] Support lossless named and layer-specific Glyph-window text and literal U+2029 feature edits.
- [ ] Add Common Glyphs’ all-font charcoal action after fontlab/fl#8564 supplies glyph-only mark history. Preserve inherited layer marks.
- [ ] Add the Alignment Zones menu after route A passes. Keep serializer capture blocked on ABI and payload verification in fontlab/fl#8554.
- [ ] Finish Resistenza ShortNames from `fonts/style_names.py` and check exported instance names.
- [ ] Compare A19 Node Inspector branches and WP04/04b/07 with current source. Port missing actions and add About and credits to Phase D studios.
- [ ] Complete WP08 S28–S36 and S56–S58 gaps. Embed Revision Compare and add the TMetrics sidebearing overlay before retiring standalone tools.
- [ ] Verify S27, S55, S59 and S60–S66 launcher parity before adoption, including reference images, geometry and master audits, revision and metric reports. Retain Live Glyph Info and TGlyph routes until equivalent.
- [ ] Match WP10 labs to WP09 profiles and Examples tests. Cover embedded `show()` branches and reconcile WP11/12 Lessons, compatibility launchers and menu inventory.
- [ ] Compare all 18 Issue 234 workflows with the 8,723 obligations. Finish missing compositions and link catalogue entries to revisions containing their sources.
- [ ] Check genuine archives, rebuilt wheels, two fresh installs, RECORD and origins for Issue 234 and the eight-package set. Verify callbacks and the matching App, Scriptmix, Plugmix and Fly versions.
- [ ] Verify App-before-Plugmix migration and conditional sibling dependencies. Check GrabLab, Python Examples and Aidus Agentus installers against foreign targets.
- [ ] Complete 27 Examples constructor, parent-death and disconnect checks. Preserve refused-Close recovery and test shared launcher priority.
- [ ] Audit external callers after one migration release before removing the Plugmix shim and Vanilla tombstone.
- [ ] Finish remaining original tools and reporters against the 130 samples. Verify D11/D12/D17 release ancestry and downloaded R053 for the two additions.
- [ ] Review the 53 mixed or MIT headers, native UI licence and package metadata with the owner. Preserve third-party NOTICE terms and update Scriptmix’s Sansomatic G13 checks together.
- [ ] Compare Point Counter with Reza Bohloul’s original when lawfully available and verify its credit.
