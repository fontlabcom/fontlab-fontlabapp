---
this_file: src_docs/md/development-and-limits.md
---

# Development and limits

## Developer demos

The developer examples in `examples/demos/` show how to use App through `fly.ap`.
They stay out of FontLab’s Script menu. With a font open, open and run
**Kerning Inspect Demo.py** from `examples/demos/Kerning/` in FontLab’s Script panel.

## Testing

Run `./test.sh -q` with sibling checkouts of fontlab-python-pens, Fontport, Glyport and Fly. The reporter tests also read `Extensions/` and `tests/bundle-map.json` from `../fontlab-python-plugmix`. Production discovery never searches sibling checkouts.

Run from this repository. Set `FONTLAB_TEST_SCRATCH` to an existing writable directory on your external scratch volume. Use a fresh writable cache and an existing writable TMPDIR there. uv needs network access for packages not cached. Build from reviewed Git history so hatch-vcs supplies the genuine version required by the local Fontport/Glyport dependency floor. Do not reuse a cache containing App metadata from another build.

```sh
: "${FONTLAB_TEST_SCRATCH:?Set FONTLAB_TEST_SCRATCH to your external scratch directory}"
export UV_CACHE_DIR="$FONTLAB_TEST_SCRATCH/app-doc-check-cache"
export TMPDIR="$FONTLAB_TEST_SCRATCH/tmp"
mkdir -p "$UV_CACHE_DIR" "$TMPDIR"
export PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export QT_QPA_PLATFORM=offscreen
uv venv --python cpython-3.11-macos-aarch64-none "$TMPDIR/app-venv"
uv pip install --python "$TMPDIR/app-venv/bin/python" -e ../fontlab-python-pens -e '.[test]'
uv pip install --python "$TMPDIR/app-venv/bin/python" -e ../fontlab-python-pens -e ../fontlab-fontport -e ../fontlab-glyport
uv pip install --python "$TMPDIR/app-venv/bin/python" --no-deps -e ../fontlab-fly
"$TMPDIR/app-venv/bin/python" -B -m pytest -q -p no:cacheprovider
```

The source distribution includes the five unchanged files in
`generated/fontlabapp_shim` for the documentation and delivered-shim replay
checks; this fixture is separate from the installed runtime. A fresh extraction
must pass the complete suite with the same peers and `-B`, without precompiling
the package. Bytecode caches are transient hidden entries, while the required
private `_legacy` source must still exist and have its exclusion reason.
For ordinary-wheel verification, install the wheel and qualified peer wheels
in a fresh environment, unset `PYTHONPATH`, and add `-o pythonpath=` to the
pytest command from the extracted sdist. This selects the installed parent
runtime; some tests deliberately inspect or import extracted source in child
processes. Keep a separate `python -I -B` installed-only smoke check from an
unrelated directory, with import-origin and wheel RECORD verification.

There is a separate `tests_docs/` suite for the documentation site. With the same exports, run the guide migration contract and public-surface/dependency checks:

```sh
"$TMPDIR/app-venv/bin/python" -B -m pytest -q -p no:cacheprovider tests/test_public_surface.py tests/test_package_boundaries.py tests/test_tombstones.py
"$TMPDIR/app-venv/bin/python" -B -m pytest -q -p no:cacheprovider tests/test_public_surface.py::test_guide_when_read_then_moved_table_names_every_tombstone
uv run --python cpython-3.11-macos-aarch64-none --no-project --with ruff==0.14.10 ruff check --no-cache --select F821 src tests examples/demos
```

The lint command checks undefined names; there is no configured full lint gate. Offline tests cover Python logic and doubles. Standalone Qt uses a different binding. Neither establishes native FontLab acceptance.

## Write boundaries and acceptance

History helpers preflight before mutation, initialize history, mutate, stamp, notify once and read back. `retain=` enrolls removed component objects with deep history. Failures after history starts raise `PartialWriteError` with Undo guidance; that guidance is not a guarantee of complete recovery.

Rename, Unicode and geometry edits refuse automatic-layer owners and automatic composite bases; explicit consent can allow supported base edits. Metadata edits refuse automatic-layer owners. Writers disclose queued ids and the possible modification-date changes (FontLab issue 8537); `history.commit` defaults to `settled=False` and always captures the queue once before writing. Its result supports `result["pending_updates"]` and `result["pending_note"]` (empty when no ids). Writers carry both fields to their results; panels append the stored note with `edit_guards.append_note`. Legacy scalar writers can fill a `disclosure` output dictionary or print the disclosure for console use. Use `edit_guards.pending_updates(native: Any = None) -> tuple[int, ...]` before a write and `pending_note(ids: Sequence[int]) -> str` in its status. `require_settled` remains an explicit opt-in refusal. `history.commit`, `glyph_creation.create_glyphs` and App writers that notify directly call `edit_guards.require_history_scope`: with a Glyph window as the active canvas they refuse ("Switch to the Font window first…") unless every owner glyph (matched by font id and glyph name) is in that canvas and no glyph is new (FontLab issue 8573). Glyport and Fontport host notifiers are not guarded yet. Never notify an automatic layer, clear the queue or normalise unrelated dates. Existing-anchor moves to (0, 0) are refused because of a measured Redo defect. Clones must retain raw node flags, names and shape notes.

Font-level master writes use `font_history.commit_masters(package, title, {master: MasterEdit(save, write, read, verify, restore)})`. It refuses off the GUI thread and unless a Font window of the font is active (no Glyph window canvas; text "Activate the Font window before editing font masters."). It calls `checkInitHistoryState(0)` on the package and `mastersContainer()`, writes and reads back each master after `setMaster(name, False)`, restores the original master and sends ONE `notifyChangesApplied(title, [package, container], False)`. The result has `values`, `pending_updates` and `pending_note`. Unlike `history.commit`, a failure before the notification (also an interrupt, which is then re-raised) restores every written master and the original master and notifies nothing: `RolledBackError` (a `ValueError`) when the restore holds, `UnrestoredError` (a `PartialWriteError` with no Undo advice) when it does not or when the notification fails. Callers: `master_metrics.write_master_metrics(package, {master: {field: value}}, title)` for `ascender`, `descender`, `xHeight`, `capsHeight` and `lineGap` (`capHeight` is an alias of `capsHeight`; unknown fields and non-finite values are refused; double read-back tolerance 1e-9), and `zone_native.backend()`, the production `zone_editor.Backend` (Font Info's `convertZonesToGuidelines` + `updateZonesFromGuidelines`; the thread and Font-window guards run before any master switch; empty or repeated names and zero-width rows of the other kind raise `zone_native.RowRefusal`, and `Editor.add` names new rows as FontLab does (`T: 500`, `T: 500.1`); a zone rollback re-creates the zone guides with new ids and says so; a read-back gap after the commit raises `history.unstored_error`; it does not use the held serializer, fl#8554). The Alignment Zones panel stays usable after a `RowRefusal` or `RolledBackError` and locks after a stale source, `UnrestoredError` or a read-back gap. **Known FontLab defect:** after Undo or Redo of such a step, both masters show only the zone guidelines, not the six font-metric guidelines, until `updateFontMetrics()` runs or the font is reopened; the saved file is correct (9.0.9790, fl#8574). `select_glyphs` and `master_switcher.switch` call no `UpdateAll()`: it queued glyph ids and changed nothing visible.

Glyph creation uses `fontpr.set_glyph(create=True)` and checks the created result; existing names are refused before the call. Components for a new glyph travel in its creation data. Adding components to existing layers requires a qualified plain component prototype. Creation can use multiple native steps; do not promise one Undo for the whole workflow. Unmeasured automatic-layer rebuilding stays guarded.

Earlier releases have bounded native receipts in CHANGELOG. Those receipts do not qualify later shared writers or the full migration. Zone serializer ABI/payload preservation remains open; the route-A zone and metrics writers have no native receipt yet. Open checks are listed in [TODO](https://github.com/fontlabcom/fontlab-fontlabapp/blob/main/TODO.md). Native proof requires installed artifacts in owned FontLab fixtures, exact source hashes, complete state comparison, real controls, Undo/Redo and saved reopening for writers. Source and standalone Qt checks do not qualify native behavior.

## Reading a whole font in FontLab 9.2

FontLab 9.2.9835 never releases the strings and `fl*` objects that its getters return to Python ([Fontlab/fl#8772](https://github.com/Fontlab/fl/issues/8772)). One read is small, but a loop over a whole font that runs on every refresh can use gigabytes.

- In a loop over a whole font, read glyph names, Unicode values and layers from `package.fgPackage` and `fgGlyph.layers`, not from `flGlyph.layers`, `findName` or `findLayer`. Do this only for a package that is open in FontLab: reading `fgPackage` of an unregistered package can crash it.
- FontGate cuts the location off a layer name: `Brace:wt=400` becomes `Brace`. Do not use a FontGate name as the layer name unless it contains a colon, or is a master that occurs once in the glyph. For other names read that glyph from FontLab. `layer_names`, `glyph_names` and `has_layer` of Fontport 1.2.23 do this check.
- FontGate shows a layer that a script adds, renames or removes only after `notifyChangesApplied` or `flGlyph.update()`.
- Read once and keep the result until the font changes.

Before you read kerning classes, call `core.edit_guards.stop_background_save()`. FontLab can crash when its autosave runs at the same time ([Fontlab/fl#8771](https://github.com/Fontlab/fl/issues/8771)).

## Documentation builds

Use a separate Python 3.13 environment with the exact hash-locked `src_docs/requirements.txt`; run `sh src_docs/build.sh` and `python -m unittest discover -s tests_docs -v`. ProperDocs builds the site with fly-january 0.4.0 or later (remote theme assets), FontLab chrome and local search. The every-main workflow builds source X and independently qualifies generated child Y using X’s epoch and source identity; unexpected tracked, ignored or untracked output and concurrent changes refuse publication. This is a generated-docs commit pipeline only. Check the [published documentation](https://code.fontlab.com/fontlab-fontlabapp/) separately.

## Preserved qualification boundaries

The [runtime reference](guides/runtime-reference.md) covers CurrentGlyph, editor, writer and Undo/Redo limits. The [background tools guide](guides/background-family.md) documents the rich-copy hold on all three workflows. The paused native work and reserved zone and master work remain on hold. The [plugin guide](plugmix.md) covers legacy import compatibility. Source, distribution archives, installed wheels, native behavior and publication require separate checks.
