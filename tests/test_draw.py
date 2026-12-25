"""Run with: python3 -m unittest discover tests"""
import contextlib
import copy
import glob
import io
import json
import os
import re
import sys
import tempfile
import unittest
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "skills", "exam-diagram", "scripts"))
import draw  # noqa: E402
import handfont  # noqa: E402


def plan(*elements, **page):
    return {"title": "Test", "pages": [dict({"type": "diagram", "title": "Test", "must_have": ["A"], "elements": list(elements)}, **page)]}


A = {"type": "box", "id": "a", "text": "A", "x": 0, "y": 0, "w": 150, "h": 80}
B = {"type": "box", "id": "b", "text": "B", "x": 600, "y": 0, "w": 150, "h": 80}


class Examples(unittest.TestCase):
    def test_examples_are_clean(self):
        files = glob.glob(os.path.join(ROOT, "examples", "*.json"))
        self.assertGreaterEqual(len(files), 3)
        for path in files:
            with open(path, encoding="utf-8") as f:
                _, report, errors = draw.build(json.load(f))
            self.assertEqual(errors, 0, "\n".join(report))
            self.assertFalse([line for line in report if "warning" in line], report)


    def test_bundled_example_matches(self):
        paths = ("examples/process-states.json", "skills/exam-diagram/references/example-plan.json")
        texts = []
        for p in paths:
            with open(os.path.join(ROOT, p), encoding="utf-8") as f:
                texts.append(f.read())
        self.assertEqual(*texts)


class Checks(unittest.TestCase):
    def errors(self, spec):
        _, report, count = draw.build(spec)
        return count, "\n".join(report)

    def test_clean_plan(self):
        self.assertEqual(self.errors(plan(A, B, {"type": "arrow", "from": "a", "to": "b", "label": "data"}))[0], 0)

    def test_missing_label(self):
        count, text = self.errors(plan(A, must_have=["A", "Control Unit"]))
        self.assertEqual(count, 1)
        self.assertIn("Control Unit", text)

    def test_must_have_matches_whole_words(self):
        self.assertIn("missing", self.errors(plan(dict(A, text="ALU"), must_have=["AL"]))[1])

    def test_must_have_ignores_subscript_style(self):
        self.assertEqual(self.errors(plan(dict(A, text="H₂O and V_{out}"), must_have=["H2O", "Vout"]))[0], 0)

    def test_overlapping_text(self):
        self.assertIn("overlaps", self.errors(plan(A, {"type": "text", "x": 80, "y": 42, "text": "Hello"}))[1])

    def test_line_through_text(self):
        self.assertIn("crosses", self.errors(plan(A, B, {"type": "text", "x": 380, "y": 40, "text": "Middle"}, {"type": "line", "from": "a", "to": "b"}))[1])

    def test_arrow_through_shape(self):
        mid = {"type": "box", "id": "m", "text": "M", "x": 300, "y": 0, "w": 150, "h": 80}
        self.assertIn("passes through", self.errors(plan(A, mid, B, {"type": "arrow", "from": "a", "to": "b"}))[1])

    def test_off_page(self):
        self.assertIn("runs off the page", self.errors(plan(dict(A, x=950)))[1])

    def test_text_too_big_for_shape(self):
        self.assertIn("does not fit", self.errors(plan(dict(A, text="Microprogrammed", w=60), must_have=[]))[1])

    def test_script_that_cannot_be_drawn(self):
        self.assertIn("cannot write", self.errors(plan(dict(A, text="स्मृति"), must_have=[]))[1])

    def test_bad_plans_explain_themselves(self):
        for bad, hint in ((plan({"type": "arrow", "from": "x", "to": "y"}), "no such shape"), (plan({"type": "blob"}), "unknown type"),
                          (plan({"type": "box", "text": "A"}), "must be a number"), (plan(A, A), "used twice"), ({"pages": []}, "pages"),
                          (plan({"type": "graph", "x": 0, "y": 0, "w": 9, "h": 9, "curves": [{"wave": "zigzag"}]}), "unknown wave")):
            with self.assertRaises(draw.SpecError) as e:
                draw.build(bad)
            self.assertIn(hint, str(e.exception))

    def test_stages_must_match_steps(self):
        spec = plan(dict(A, step=1), dict(B, step=2))
        spec["pages"].append({"type": "notes", "sections": [{"heading": "Order", "stages": ["only one"]}]})
        with self.assertRaises(draw.SpecError):
            draw.build(spec)

    def test_sideways_tree_boxes_fit_their_text(self):
        # The box height must be measured with the same wrapping that the text is drawn with.
        page = draw.Page(1)
        text = "Information maintenance"
        col = handfont.width(text, 25) + 15
        draw.do_tree(page, {"x": 0, "y": 0, "w": col * 2 + 80, "level_gap": 80, "size": 25, "direction": "right",
                            "root": {"text": "Calls", "children": [text]}})
        box = page.shapes[text]["box"]
        self.assertAlmostEqual(box[3] - box[1], 25 * 1.88)

    def test_every_shape_draws(self):
        for i, kind in enumerate(draw.SHAPES):
            count, text = self.errors(plan({"type": kind, "text": "A", "x": 100, "y": 100, "w": 200, "h": 160}))
            self.assertEqual(count, 0, "%s: %s" % (kind, text))

    def test_every_component_draws(self):
        for kind in draw.COMPONENTS:
            for end in ([500, 200], [300, 500], [520, 420]):
                count, text = self.errors(plan({"type": "component", "kind": kind, "from": [300, 200], "to": end, "label": "A"}))
                self.assertEqual(count, 0, "%s: %s" % (kind, text))


class Output(unittest.TestCase):
    def run_cli(self, spec, *extra):
        folder = tempfile.mkdtemp()
        src, out = os.path.join(folder, "plan.json"), os.path.join(folder, "My diagram.pdf")
        with open(src, "w", encoding="utf-8") as f:
            json.dump(spec, f)
        with contextlib.redirect_stdout(io.StringIO()) as said:
            code = draw.main([src, "-o", out] + list(extra))
        return code, out, said.getvalue()

    def test_pdf_is_well_formed_and_searchable(self):
        code, out, _ = self.run_cli(plan(dict(A, text="Control (Unit)", w=300), must_have=["Control Unit"]))
        self.assertEqual(code, 0)
        with open(out, "rb") as f:
            data = f.read()
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        start = int(re.search(rb"startxref\n(\d+)", data).group(1))
        self.assertEqual(data[start:start + 4], b"xref")
        for n, off in enumerate(re.findall(rb"(\d{10}) 00000 n", data), 1):
            self.assertTrue(data[int(off):].startswith(b"%d 0 obj" % n))
        text = zlib.decompress(re.search(rb"FlateDecode >>\nstream\n(.*?)\nendstream", data, re.S).group(1))
        self.assertTrue(rb"(Control \(Unit\)) Tj" in text)

    def test_previews_and_exit_codes(self):
        code, out, said = self.run_cli(plan(dict(A, x=980)))
        self.assertEqual(code, 1)
        with open(out[:-4] + "-1.png", "rb") as f:
            self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")
        self.assertEqual(self.run_cli({"pages": []})[0], 2)

    def test_same_plan_gives_same_drawing(self):
        spec = plan(A, B)
        self.assertEqual(draw.build(copy.deepcopy(spec))[0], draw.build(copy.deepcopy(spec))[0])

    def test_font_covers_what_the_reference_promises(self):
        import string
        promised = string.ascii_letters + string.digits + string.punctuation + "αβγδεηθκλμνπρστφχψωΓΔΘΛΠΣΦΨΩ→←↑↓↔⇒⇌×÷±≤≥≠≈∞√∑∫∂°·₹€£éüñçşłßà₀₁₂⁺⁻²³–—•…"
        self.assertEqual(handfont.unsupported(promised), [])


if __name__ == "__main__":
    unittest.main()
