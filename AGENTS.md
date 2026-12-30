---
this_file: AGENTS.md
---

# FontLab App: guide for contributors

`fontlabapp` is the shared Python library for FontLab: application access, windows, previews, drawing, and font edits with Undo and checks.

## Owner priority: functional progress first

Make large, swift advances in working functionality. Start with visible user problems and useful, coherent features. This sets the work order and replaces older requirements to finish exhaustive tests or test infrastructure before ordinary implementation.

- Keep packages compatible. Check shared APIs, imports and lazy aliases, data formats, dependency direction, object ownership and lifetime, installers, launchers and examples. Change a provider and its users together, keep supported behaviour and avoid dependency cycles.
- While you implement, use the smallest useful smoke checks and focused regression tests. Exhaustive coverage, broad performance studies and full acceptance matrices follow in a later testing pass. Build test infrastructure only for a concrete defect or a necessary safety limit. Review paperwork must not become the main project.
- Record deferred checks and known limits plainly. Never call untested native, installed or published behaviour verified.
- Keep mandatory delivery hooks, preservation rules, licence and privacy obligations, repository exclusions and native or publication holds. When one action is held, continue other authorized work.
- Limit the time for supporting investigation. When focused checks show a usable increment, go on with the next feature or shared fix.

## Layout

| Path | Content |
| --- | --- |
| `src/fontlabapp/` | One package for each domain: `core`, `qt`, `glyphs`, `proof`, `fonts`, `masters`, `components`, `anchors`, `contours`, `metrics`, `kerning`, `guides`, `features`, `hints` |
| `src/fontlabapp/fontui/` | Fly windows (`fly.py`, `fly_page.py`, `fly_windows.py`, `hosting.py`), the `TText` preview (`ttext*.py`) and the FontParts editors |
| `src/fontlabapp/studios/` | Tools with several tabs |
| `src/fontlabapp/plugins/` | Reporter, filter, palette and tool plugins. `plugmix/` is the deprecated import shim for it |
| `src/fontlabapp/_legacy.py` | The 382 old module names and three old package names |
| `examples/demos/` | Demos that use App through `fly.ap` |
| `tests/`, `tests_docs/` | Offline tests; tests of the documentation site |
| `src_docs/`, `docs/` | Source of the site; generated site |

- General UI belongs here. FontParts and UFO code belongs in Fontport, Glyphs.app emulation in Glyport.
- App never imports Glyport. It may import Fontport only inside `fontui/`, and only when needed.
- Scripts and demos import App through `fly.ap` (Fly 1.3.0 or later). Library code imports the real packages, to avoid dependency cycles.
- Keep imports lazy: importing a package must not load PythonQt or need FontLab.
- Domain packages load their models lazily and forward reads, writes and deletions to them. Keep child package names and dunders local, and keep patch undo and reload working.
- `tools/restructure.py` documents a migration that is finished. Do not run it again. Keep it free of Git operations and of imports outside the standard library, and keep the hashes in `MIGRATION.json`.

## Commands

Use arm64 Python 3.11 (`cpython-3.11-macos-aarch64-none`) and no later syntax. `./test.sh` does not choose the Python version itself. Eight panel tests fail on Python 3.14, which FontLab does not use.

```sh
export UV_PYTHON=cpython-3.11-macos-aarch64-none
./test.sh -q                                    # all tests; needs the sibling checkouts
./test.sh -q tests/test_public_surface.py       # one file
uv run --python cpython-3.11-macos-aarch64-none --no-project --with ruff==0.14.10 ruff check --no-cache --select F821 src tests examples/demos
```

`./test.sh` needs `../fontlab-python-pens` and uses `../fontlab-fontport`, `../fontlab-glyport` and `../fontlab-fly` when they exist. Some reporter tests read `../fontlab-python-plugmix`. Explain every skip. The [testing guide](src_docs/md/development-and-limits.md#testing) shows how to prepare a separate environment.

The site needs Python 3.13 and the locked packages:

```sh
uv venv --python 3.13 .docs-venv && . .docs-venv/bin/activate
uv pip install --require-hashes -r src_docs/requirements.txt
sh src_docs/build.sh
python -m unittest discover -s tests_docs -v
```

- Write in `src_docs/md/`; never edit `docs/` by hand. Every push to `main` builds the site in CI and commits it. A local build also changes `docs/`: build in a copy, because the push gate refuses a changed tree.
- The push gate does not run `tests_docs`. They pin the number of modules and pages and the hash of two guides. When you add a module, add its row to `src_docs/md/guides/api-map.md` and update the pins after you checked the row.
- Keep the complete guides and their statements about untested behaviour. The workflow must not request a Pages build or a Pages permission; a test checks this.

## Rules for windows

- Build tools on `FlyWidget`. Read the [Fly guide](src_docs/md/guides/fly-windows.md) first. A script does not make its own preview, status line, Apply button or window size.
- Every control has F1 help (`set_help`). `missing_help(window)` must be empty.
- Never paint a button blue with a style sheet; use `set_primary`.
- PythonQt widgets are in `QtGui`; `QObject` is in `PythonQt.private`. Do not create a `QApplication` or load another Qt binding.
- Call native event methods of the base class explicitly. Do not add attributes to raw wrappers or shadow native slots. Bind senders explicitly.
- Disconnect your own signals before deletion and after the dispatch returns. Do not mix native slots and bound methods as receivers; wrap native slots.
- Use `qt.safe.qt_list` on the GUI thread. Read only known Qt properties: `currentFrame` of an SVG that is not loaded can crash.
- Catch errors while painting and end the painter in `finally`. No exception may leave a paint event or a Qt slot.

## Rules for font edits

- Use `core.history` and the guards in `core.edit_guards`. One Apply is one named Undo step.
- `fontpr` uses `package.fgId`: call `scripting.font_id`.
- FontLab gives an Undo step for several glyphs only to the glyphs in the active Glyph window (Fontlab/fl#8573). `history.commit` and `create_glyphs` refuse this case with `require_history_scope`; a writer that notifies directly must call it too. Compare glyphs by font id and name, not by the id of `CurrentGlyph()`.
- A linked sidebearing can move other glyphs. Add them to the Undo step or name them in the result.
- Show `pending_updates` and `pending_note` in the result. Queued ids alone do not block a write; `require_settled` is an explicit option. Never change unrelated dates, notify automatic layers or clear `updatedFgGlyphs`.
- Keep the guards of each operation for owners and bases: geometry, name and Unicode edits refuse the owners of automatic layers and the bases of automatic composites, unless the user consents where the tool offers it.
- Creating a glyph can replace layers: refuse existing names. Do not add bare FontGate glyphs. Never read `fgPackage` of a package that is not registered.
- Refuse to move an existing anchor to (0, 0). A new named pin needs an explicit appearance.
- Clones must keep raw Smooth bits and shape notes. Check node types after reopening. Keep removed component objects alive with `retain=`.
- Flags for the role of a layer are properties, guide angles are radians, and `shape.selected` differs from active. Read metadata without `glyph.fgGlyph`.
- Writing a selection needs an active Font window. Close Glyph windows before you save a `.vfc` file (Fontlab/fl#8572).
- The serializer for alignment zones stays on hold (Fontlab/fl#8554).

## Rules for plugins

- Glyph geometry and metrics are read in `snapshot.py`, the canvas painter is used in `backend.py`, startup imports are in `boot.py`.
- `compute()` of a reporter is pure and needs no FontLab. Use the overlays and `QAction` ownership of App; do not write another viewport poller or teardown.
- Plugins write no font data. The only preference file they write is `fontlab-plugmix.json`.

## Rules for installers

Instamix installs the package. When you change installer code: keep the original requirements and let uv resolve versions, extras and markers. Protect managed local packages by origin and by version, including transitive references, and keep the versions of packages that the installer manages. Without uv only bare names can be checked: refuse what cannot be verified before you replace anything. Record ownership before a dependency step that can fail. Test both the interpreter mode and the target mode with real resolver fixtures.

## FontLab traps

- FontLab 9.2.9835 never frees the strings and `fl*` objects that its getters return to Python (Fontlab/fl#8772). In a loop over a whole font read names, Unicode values and layers from `package.fgPackage` and `fgGlyph.layers`. FontGate layer names lack the location (`Brace:wt=400` becomes `Brace`): do not use them as layer names without a check. A FontGate name is exact only when it contains a colon, or is a master that occurs once in the glyph; read any other glyph from FontLab.
- Call `core.edit_guards.stop_background_save()` before you read kerning classes. FontLab can crash when its autosave runs at the same time (Fontlab/fl#8771).
- FontLab 9.2 stores masks inside their layer and overwrites the offset of components that are placed by anchors.
- FontLab's PythonQt has no `widget.fontMetrics()` and no `horizontalAdvance`.
- Never start Paste from code. `setActiveCanvas` with the canvas of a Font window, followed by `exportTo`, crashes FontLab.
- Pass real Qt objects (`QByteArray`, `QRectF`) to native calls that expect them. Plain Python data crashed older builds.

## Work and delivery

- Read [PLAN](PLAN.md) and [TODO](TODO.md) first. Name the task, find all callers, tests, fixtures, exports and documentation, and make the smallest complete change.
- Run a graph impact check before you change a symbol and a graph change check before a commit. A stale, unknown, empty or partial result proves nothing: check the source.
- For graph work in a separate clone or worktree, set `GITNEXUS_HOME` and `GITNEXUS_STORAGE_PATH` to two separate folders of the task, and `GITNEXUS_LBUG_EXTENSION_INSTALL=load-only`, before the first command. Do not use the global MCP server, `list-repos` or global setup there, and do not edit the global registry without review. Record the commands and the environment. If a command wrote outside the task folders, keep the evidence and get a separate review before you integrate; a repair may change only your own entry in the current file. Never restore an old copy of the registry.
- Work in a fresh clone or worktree of `origin/main`. Never pull, switch, reset, rebase, stash or clean the owner's checkout or the worktree of another agent. Preserve owner edits, branches, indexes, tags, licences, sealed evidence, reference corpora, archives, recovery data and private data.
- You may delegate bounded work as the workspace guide describes. One writer for each worktree, and a separate read-only reviewer. Agents that get a delegated task never commit, push or tag.
- Before you push, fetch again and merge `origin/main`. Resolve conflicts by keeping the intent of both sides and every CHANGELOG, PLAN and TODO entry. Repeat the checks on the merged tree and get an independent review. Then push to `main` without force, and verify the remote commit and its CI. A local tracking ref proves nothing.
- Never use `--no-verify`, never bypass a hook, never force-push and never rewrite history.
- Do not run a formatter over the repository. Some files are generated or pinned by their hash.
- Remove old branches or files only after you proved that their work is integrated or recoverable and that nobody uses them.
- Commit, push, tag, publish and delete only when the task authorizes it. Read Git with `GIT_OPTIONAL_LOCKS=0 git --no-optional-locks`.
- Each complete changed production module keeps at least 80 % coverage.
- CHANGELOG holds finished, verified work. TODO is a flat list of open work and open checks. PLAN holds the larger remaining work.
- Respect the repository exclusions of the workspace guide: never open, search, build, change or push an excluded repository. TypeRig is for reading only; do not copy its code without its licence.
- Put no credentials, private configuration, private font data or machine paths in the repository.
- Report defects of FontLab, FontGate, pyfontgate and Proteus only as issues in [fontlab/fl](https://github.com/fontlab/fl/issues), with a small reproducer without private data and a suggested change. Do not open pull requests in those repositories and never edit a local copy of their C++ source.
- Issue 123 is paused by the owner. Do not resume it. The Issue 207 candidate is separate from the current source: compare it with later work before you integrate any of it.

## Release

1. Put the entries under `## X.Y.Z — date` in CHANGELOG and commit.
2. Run the push gate by hand in the workspace checkout: `bash ../.metaswarm/quality.sh coverage . fontlab-fontlabapp`. The `pre-push` hook runs the same gate. It refuses uncommitted and untracked files, new lint errors and failed tests.
3. Run `./release.py`. `uvx gitnextver` commits and tags, `./build.py` builds the tag, then the branch and the tag are pushed together. Every pushed `vX.Y.Z` tag starts `release.yml`, which makes the GitHub release and uploads to PyPI with trusted publishing; no token is needed. `./publish.py` does the same and waits for PyPI.
4. The tag is made before the push. If the gate fails then, delete the local tag, fix the fault and start again.
5. Release App before packages that need a newer App. Verify the tag, CI, the GitHub release and PyPI separately.

`install.vfpy` is a generated stub for Instamix. Keep it byte-identical in every installer repository.

## Tests in FontLab

- Tests outside FontLab use stand-ins. They do not prove FontLab behaviour, Undo, saved files or a clean install.
- One native run at a time. Use the workspace lock for live scripts.
- You may test and edit the font that is open in FontLab 9, and save it when that helps. If no font is open, open one of the VFJ files that the owner put on the desktop for agents. Do not change FontLab preferences, Output folders or global update queues. Do not quit or restart FontLab, and do not close fonts from Python: that has crashed it.
- Install only released, checked packages into the FontLab user folder. Record the installed version first, so that it can be restored. The owner manages the editable installs: a merge in an owner checkout can change FontLab at its next start.
- Check the import origin of the installed code. For a change to a font compare the whole font after Apply, Undo, Redo, save and reopen.
- A remote script must end within five seconds. A timeout of the client does not stop the script in FontLab. Never clear pending async exceptions.
- FontLab keeps the memory of a long test run. Watch it, and ask the owner for a restart before it fills the disk.
- Call a constructor from FontLab or FontGate (`fg*`, `fl*`) only with arguments that the C++ source or an earlier test proves. A wrong call can crash FontLab and lose open documents. Do not probe unknown attributes of `fgShape`.
