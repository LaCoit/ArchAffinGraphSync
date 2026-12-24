import math
import unittest

from graphicsync.clipping import contains_box, flatten
from graphicsync.merging import merge_fragments
from graphicsync.pdf_scene import MM, read_scene
from graphicsync.visual import difference

from .samples import label, sheet


def strokes(count, x=100, y=100, step=2):
    """Uma linha partida em pedaços, como faz o Archicad."""
    return [f"0 G 1 w {x + i * step} {y} m {x + (i + 1) * step} {y} l S" for i in range(count)]


def scenes(*content):
    data = sheet("\n".join(content))
    return data, read_scene(data, merge=False), read_scene(data)


class MergingTest(unittest.TestCase):
    def test_fragments_become_one_object_with_the_same_image(self):
        data, raw, merged = scenes(*strokes(50), *strokes(50, y=300))
        self.assertEqual((len(raw["objects"]), len(merged["objects"])), (100, 2))
        self.assertEqual(sum(len(o["commands"]) for o in merged["objects"]), 200)
        self.assertEqual(difference(data, merged), 0)

    def test_paint_order_is_never_crossed(self):
        cover = "1 1 1 rg 100 90 40 20 re f"
        data, _, merged = scenes(*strokes(10), cover, *strokes(5, x=130))
        self.assertEqual([bool(o["fill"]) for o in merged["objects"]], [False, True, False])
        self.assertEqual(difference(data, merged), 0)

    def test_other_styles_and_text_stay_apart(self):
        red = [s.replace("0 G", "1 0 0 RG") for s in strokes(5, x=110)]
        _, raw, merged = scenes(*strokes(5), *red, label("Sala"), *strokes(5, x=120))
        self.assertEqual([o["type"] for o in merged["objects"]], ["path", "path", "text", "path"])
        self.assertEqual(merged["objects"][2]["text"], "Sala")

    def test_overlapping_fills_leave_no_holes(self):
        # Sentidos opostos e sobrepostos: num só caminho dariam um buraco se não fossem virados.
        data, raw, merged = scenes("0 g 100 100 m 160 100 l 160 160 l 100 160 l h f",
                                   "0 g 130 130 m 130 190 l 190 190 l 190 130 l h f")
        self.assertEqual((len(raw["objects"]), len(merged["objects"])), (2, 1))
        # Só pode mudar o píxel do contorno (0,04 %); o buraco seriam mais 0,18 %.
        self.assertLess(difference(data, merged), 0.0005)

    def test_transparent_or_star_shapes_are_left_alone(self):
        path = {"type": "path", "bounds": [0, 0, 1, 1], "fill": None}
        ink = {"rgba": [0, 0, 0, 128], "width_mm": 1, "cap": "butt", "join": "miter", "dash_mm": [], "dash_phase_mm": 0}
        line = {**path, "commands": [["M", 0, 0], ["L", 1, 1]], "stroke": ink}
        bow = {**path, "commands": [["M", 0, 0], ["L", 1, 1], ["L", 1, 0], ["L", 0, 1], ["Z"]],
               "fill": {"rgba": [0, 0, 0, 255], "rule": "evenodd"}, "stroke": None}
        self.assertEqual(merge_fragments([line, line]), [line, line])
        self.assertEqual(merge_fragments([bow, bow]), [bow, bow])

    def test_a_local_change_only_touches_the_local_object(self):
        _, _, before = scenes(*strokes(50), *strokes(50, y=300))
        _, _, after = scenes(*strokes(49), *strokes(50, y=300))
        self.assertNotEqual(before["objects"][0]["commands"], after["objects"][0]["commands"])
        self.assertEqual(before["objects"][1], after["objects"][1])


class CurveClippingTest(unittest.TestCase):
    CIRCLE = "0 G 1 w 150 150 m 150 155.5 145.5 160 140 160 c 134.5 160 130 155.5 130 150 c " \
             "130 144.5 134.5 140 140 140 c 145.5 140 150 144.5 150 150 c S"

    def test_circle_inside_a_slanted_clip_stays_a_curve(self):
        _, _, scene = scenes(f"q 60 60 m 300 80 l 290 260 l 50 240 l h W n {self.CIRCLE} Q")
        (item,) = scene["objects"]
        self.assertNotIn("clip", item)
        self.assertIn("C", [cmd[0] for cmd in item["commands"]])

    def test_circle_on_the_edge_is_cut(self):
        _, _, scene = scenes(f"q 140 60 m 300 80 l 290 260 l 140 240 l h W n {self.CIRCLE} Q")
        (item,) = scene["objects"]
        self.assertNotIn("unsupported", item)
        self.assertGreaterEqual(min(cmd[1] for cmd in item["commands"]), 140 * MM - 0.01)

    def test_flatten_stays_within_tolerance(self):
        k = 0.5522847498
        arc = [["M", 10, 0], ["C", 10, 10 * k, 10 * k, 10, 0, 10]]
        points = [cmd[1:] for cmd in flatten(arc)]
        self.assertEqual(points[-1], [0, 10])
        for a, b in zip(points, points[1:]):
            middle = math.hypot((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            self.assertLess(abs(middle - 10), 0.015)

    def test_concave_clip_never_counts_as_containing(self):
        notch = [["M", 0, 0], ["L", 10, 0], ["L", 10, 10], ["L", 5, 1], ["L", 0, 10], ["Z"]]
        self.assertFalse(contains_box(notch, [1, 0.5, 9, 0.9]))
        self.assertTrue(contains_box(notch[:3] + [["L", 0, 10], ["Z"]], [1, 1, 9, 9]))


if __name__ == "__main__":
    unittest.main()
