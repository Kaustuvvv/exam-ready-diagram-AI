# The drawing plan (JSON)

Contents: [Page setup](#page-setup) · [Shapes](#shapes) · [Arrows and lines](#arrows-and-lines) · [Text and labels](#text-and-labels) · [Free drawing](#free-drawing) · [Circuits](#circuits) · [Graphs](#graphs) · [Tables and trees](#tables-and-trees) · [Notes page](#notes-page) · [The report](#the-report)

A complete, checked plan to copy from: [example-plan.json](example-plan.json).

## Page setup

```json
{"title": "Process State Diagram", "subject": "Operating Systems", "paper": "plain",
 "pages": [
  {"type": "diagram", "title": "Process State Diagram", "caption": "Fig. 1: Five-state model",
   "must_have": ["New", "Ready", "Running"], "max_minutes": 8, "elements": []},
  {"type": "notes", "title": "What to Write With It", "sections": []}]}
```

- Coordinates: `x` goes right and `y` goes **down** from the top left of the drawing area. Portrait is **1000 wide and about 1340 high** (1406 without a title). `"orientation": "landscape"` is 1472 wide and about 870 high. Title and caption are placed for you, and the drawing is centred across the page.
- Size guide: normal text is 26 high in units and one letter is about 13 wide. A box for "Program Counter" is about 230 x 80.
- `paper`: `plain` (best for printing), `ruled` or `grid`.
- Colors: `black` for lines and `blue` for text by default, `pencil` for construction lines, and `red` or `green` sparingly. Most exams allow only blue, black and pencil, so the meaning must not depend on color.
- Text may use Greek, maths and arrows (`α Ω π ≤ → ⇌ √ ₹`), subscripts and superscripts (`H₂O`, `x²`, or `V_{out}`, `10^{-6}`), and `\n` for a new line. Only Latin and Greek letters can be drawn; write other scripts in Latin letters.
- Any element can have `step` (a whole number), which the `stages` pictures use.
- Elements are drawn in order. Something an arrow refers to must come before the arrow.

## Shapes

`{"type": "box", "id": "cpu", "text": "CPU", "x": 100, "y": 200, "w": 220, "h": 90}`

`x, y` is the top left corner; `d` can replace `w` and `h`. Text wraps and shrinks to fit.

| Use | Types |
|---|---|
| General | `box` `double_box` `round` `pill` `ellipse` `circle` `double_circle` `hexagon` `triangle` `triangle_down` `triangle_right` `trapezoid` `cloud` |
| Flowcharts | `pill` start/end, `box` process, `diamond` decision, `parallelogram` input/output, `document` |
| Computing | `cylinder` database or disk, `alu`, `mux`, `actor` person |
| Logic gates (no text needed) | `and` `or` `not` `nand` `nor` `xor` `xnor` `buffer` |
| Electronics, lab, optics | `opamp` `beaker` `flask` `test_tube` `convex_lens` `concave_lens` |

Options: `text_pos` (`center`, `top`, `bottom`, `above`, `below`), `size`, `fill` (`hatch`, `dense`, `cross`, `horizontal`, `vertical`, `dots`), `dashed`, `thick`, `color`, `text_color`, `no_label` (a separate label names it), `overlap_ok` (it overlaps another shape on purpose).

To put parts inside a bigger block, draw the outer box first with `"text_pos": "top"`, then the inner ones.

## Arrows and lines

`{"type": "arrow", "from": "cpu", "to": "ram.left", "label": "Address bus"}`

- `from` and `to` take an `id`, a side (`"cpu.right"`), a place along a side (`"cpu.right:0.25"`, counted from the top or left), or a point `[x, y]`.
- Between two ids that face each other the arrow comes out straight. Two arrows between the same shapes need different places, such as `:0.3` and `:0.7`.
- `route`: `straight`, `elbow` (right angles; `mid` from 0 to 1 moves the bend) or `curve` (`bend` 0.2; negative bends the other way). `via: [[x, y], ...]` sets the path exactly.
- `heads`: `end`, `start`, `both`, `none`. Also `dashed`, `thick`, and `"bus": true` for a wide data-bus arrow (straight only).
- `label` finds a free place by itself. If it lands badly, set `label_at: [x, y]`. `label_width` controls wrapping.
- `line` is the same with no arrowhead.

## Text and labels

- `{"type": "text", "x": 500, "y": 80, "text": "Kernel mode", "align": "center"}`; options `size`, `w` (wrap width), `rotate`, `underline`, `bold`, `color`.
- **Pointer label**, for anatomy and apparatus: `{"type": "label", "text": "Nucleus", "at": [700, 200], "to": [420, 260]}`. Several targets: `"to": [[..], [..]]`. The text starts at `at` and runs away from the target; `align` (`left` or `right`) overrides that.
- **A tidy column of pointer labels**, sorted so that the lines do not cross: `{"type": "labels", "side": "right", "x": 760, "items": [{"text": "Cell wall", "to": [600, 120]}, {"text": "Vacuole", "to": [450, 300]}]}`; options `w`, `gap`, `range: [top, bottom]`.
- `{"type": "brace", "from": [600, 100], "to": [600, 400], "text": "Transport layers"}`; a downward brace bulges right, `flip` reverses it.

## Free drawing

- `{"type": "curve", "points": [[x, y], ...], "closed": true}`: a smooth line through the points. Options `fill`, `dashed`, `thick`, `heads`, `color`. 8 to 14 points make a good organic outline.
- `{"type": "polyline", ...}`: the same with straight pieces; use it for wires and rays.
- `{"type": "tube", "points": [...], "width": 30}`: two parallel walls, for vessels, tubules, pipes and nerve fibres. `end_width` tapers it, `cap` closes an end (`start`, `end`, `both`), and `flow: [0.3, 0.7]` puts direction arrows inside. A tube covers what lies under it, so draw the main vessel first and let the branch end inside it to make an open joint.
- `{"type": "arc", "at": [x, y], "r": 50, "start": 0, "end": 60, "text": "θ"}`: angles in degrees, anticlockwise from the right. A half circle of `r` 12 is the "jump" where wires cross without joining.
- `{"type": "dot", "at": [x, y]}`: a junction or point. It can have an `id`.

## Circuits

`{"type": "component", "kind": "resistor", "from": [100, 200], "to": [300, 200], "label": "R₁"}`

Draws the symbol halfway along, with its wires. `kind`: `resistor` `capacitor` `inductor` `cell` `battery` `diode` `zener` `led` `switch` (`"closed": true`) `lamp` `fuse` `ammeter` `voltmeter` `galvanometer` `ac_source` `wire`. It works at any angle. Diodes point from `from` to `to`; the long (positive) plate of a cell is on the `from` side. Leave about 120 units or more. Use `dot` where wires join and `{"type": "ground", "at": [x, y]}` for earth. Use `polyline` for plain wires. Two facing inductors with two short lines between them make a transformer.

## Graphs

```json
{"type": "graph", "x": 120, "y": 100, "w": 600, "h": 400, "xlabel": "Quantity", "ylabel": "Price",
 "xrange": [0, 10], "yrange": [0, 10],
 "curves": [{"points": [[1, 9], [5, 5], [9, 1.5]], "label": "D"}, {"points": [[1, 1], [9, 9]], "label": "S"}],
 "points": [{"at": [5, 5], "text": "E", "guide": true, "pos": "n"}],
 "xticks": [{"at": 5, "text": "Q₀"}], "yticks": [{"at": 5, "text": "P₀"}]}
```

- Points inside a graph use the graph's own units, with `y` going **up**.
- `curves` take `smooth: false`, `dashed`, `color`, `label_at`, or a ready-made shape: `{"wave": "sine", "cycles": 2, "period": 2, "amp": 1, "start": 0, "offset": 0}` with `sine`, `half`, `full`, `square`, `triangle`, `sawtooth` or `damped`.
- `points`: `guide` (`true`, `"x"`, `"y"`) draws dashed lines to the axes; `pos` is a compass direction for its text.
- `areas`: `{"points": [...], "fill": "hatch", "label": "Loss"}`. `xlabel_end` puts the axis name past the arrow. `origin: false` hides the O.

## Tables and trees

- `{"type": "table", "x": 100, "y": 100, "w": 700, "header": ["Tag", "Line", "Word"], "cols": [2, 1, 1], "rows": [["5", "10", "4"]]}`: `cols` are relative widths, `row_h` a minimum height. With an `id`, arrows can point to it. Good for memory layouts, packet formats and truth tables.
- `{"type": "tree", "x": 0, "y": 0, "w": 1000, "root": {"text": "Memory", "children": [{"text": "Primary", "children": ["RAM", "ROM"]}, "Secondary"]}}`: lays itself out. Use `"direction": "right"` for more than about 6 end branches, and `level_gap` for spacing.

## Notes page

`sections` is a list. Each has a `heading` and any of:

- `text`: a paragraph
- `bullets`, `numbered`: lists of strings
- `terms`: `[["Glomerulus", "filters the blood."], ...]`
- `table`: `{"header": [...], "rows": [...], "cols": [...]}`
- `stages`: one caption for each different `step` in the diagram, in order. `page` picks the diagram (default 1).
- `sources`: `[{"title": "...", "url": "https://..."}]`

Text flows onto extra pages by itself.

## The report

- `ERROR`: something a reader would see as a fault, such as touching text, a line through a label, a missing `must_have` label, or anything off the page. The exit code is 1 until none are left. The PDF is still written, so you can look at it.
- `warning`: probably wrong, sometimes intended.
- Exit code 2 means that the plan could not be read; the message names the element.
- The redrawing time is a rough guess. Set `max_minutes` to be warned when a figure gets too big for the exam.
