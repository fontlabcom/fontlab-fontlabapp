---
this_file: README.md
---

# FontLab App

`fontlabapp` is the shared Python library behind FontLab scripts and plugins.
Use it to inspect fonts, build tool windows with a glyph or text preview, draw
overlays and make edits with history checks. Geometry and other pure helpers also work outside FontLab.

## Install

Open [install.vfpy](install.vfpy) from this checkout in FontLab 9. Instamix
installs the library into FontLab’s Python environment. Install
[Fly 1.3.0 or later and its providers](https://github.com/fontlabcom/fontlab-fly#install)
in the same interpreter for scripts, demos and plugin startup, then restart
FontLab. FontParts editors also need the `fontport` extra, which requires
Fontport 1.2.2 or later.

For development, place `fontlab-python-pens` 1.0.0 or later beside this checkout
and run `uv sync --python 3.11 --extra test`. See the
[installation guide](src_docs/md/installation.md) for optional dependencies and
the [testing guide](src_docs/md/development-and-limits.md#testing) for the full suite.

## Three examples

Run the first two examples inside FontLab. This one reads the application version
with the optional UI and PrefLib setup disabled.

```python
from fly.ap import Application

app = Application(with_ui=False, with_preflib=False)
print(app.versions.app_version)
```

With a font open, print the current package’s native font ID.

```python
import fly.ap.core.scripting as scripting

package = scripting.current_package()
print(scripting.font_id(package))
```

Move a point 50 units to the right and 10 down, even outside FontLab.

```python
from fontlabapp.contours.affine import apply

print(apply((1, 0, 0, 1, 50, -10), 20, 30))  # (70, 20)
```

## Tool windows

Most FontLab tools from this project share one window layout. `FlyWidget` holds the
preview at the top, the controls in the middle and one bar with the buttons at
the bottom. `FlyPalette` shows it as a floating window and `FlyDialog` as a modal
one. `TText` is the preview: one glyph, a line of text or many lines, each in
its own master. The [guide](src_docs/md/guides/fly-windows.md) explains how to
build a tool. [Fly Window Demo.py](examples/demos/Widgets/Fly%20Window%20Demo.py)
is a small example.

## Developer demos

The developer examples in `examples/demos/` show how to use App through `fly.ap`.
They stay out of FontLab’s Script menu. With a font open, open and run
[Kerning Inspect Demo.py](examples/demos/Kerning/Kerning%20Inspect%20Demo.py) in
FontLab’s Script panel.

## Main modules

Import these modules under `fly.ap`.

| Module | Use |
| --- | --- |
| `core`, `objects` | Read application state, access host objects and manage history |
| `qt`, `ui`, `menus`, `signals` | Build tool windows and widgets, paint overlays and connect actions |
| `fonts`, `masters` | Inspect font information, layers and interpolation |
| `glyphs`, `components`, `anchors` | Inspect and edit glyph structure |
| `contours`, `guides`, `hints` | Work with outlines, guides and hints |
| `metrics`, `kerning` | Compare spacing, audit pairs and prepare adjustments |
| `features`, `proof` | Inspect feature code and build proofs |
| `studios` | Open multi-tab tools for outlines, metrics, anchors and other font edits |
| `fontui` | Fly windows and the `TText` preview, FontParts editors and UFO inspectors |
| `plugins` | Discover and run plugin bundles |

## Guides

- [Fly windows and TText](src_docs/md/guides/fly-windows.md)
- [Domains, editors and migration](src_docs/md/domains-and-usage.md)
- [API map](src_docs/md/guides/api-map.md) and [runtime reference](src_docs/md/guides/runtime-reference.md)
- [Plugins and reporters](src_docs/md/plugmix.md)
- [Background tools](src_docs/md/guides/background-family.md)
- [Testing and native limits](src_docs/md/development-and-limits.md)
- [Licences and attribution](src_docs/md/licence.md)
