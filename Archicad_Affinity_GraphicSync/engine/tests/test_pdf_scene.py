import unittest
from unittest import mock

from graphicsync import GraphicSyncError
from graphicsync.pdf_scene import MM, object_hash, read_scene, scene_hash
from graphicsync.raster import png
from graphicsync.visual import difference
from tests.samples import DOOR, HATCH, WALL, graphics, label, patterned, plan, sheet


def types(scene):
    return [o["type"] for o in scene["objects"]]


class SceneTest(unittest.TestCase):
    def test_paint_order_text_above_hatch(self):
        scene = read_scene(plan())
        self.assertEqual(types(scene), ["path", "path", "path", "text"])
        self.assertEqual(scene["objects"][3]["text"], "Cozinha")
        self.assertEqual([o["z"] for o in scene["objects"]], [0, 1, 2, 3])
        below = read_scene(sheet("\n".join([label("Cozinha"), HATCH])))
        self.assertEqual(types(below), ["text", "path"])

    def test_page_size_and_coordinates_in_mm(self):
        scene = read_scene(plan())
        self.assertAlmostEqual(scene["page"]["width_mm"], 297, places=1)
        self.assertAlmostEqual(scene["page"]["height_mm"], 210, places=1)
        x0, y0, x1, y1 = scene["objects"][0]["bounds"]
        self.assertAlmostEqual(x0, 100 * 25.4 / 72, places=2)
        self.assertAlmostEqual(y1, 210 - 100 * 25.4 / 72, places=1)
        self.assertAlmostEqual(x1 - x0, 200 * 25.4 / 72, places=2)

    def test_stroke_and_dash(self):
        wall, door = read_scene(plan())["objects"][1:3]
        self.assertAlmostEqual(wall["stroke"]["width_mm"], 2 * 25.4 / 72, places=2)
        self.assertIsNone(wall["fill"])
        self.assertEqual(wall["commands"][-1], ["Z"])
        self.assertEqual([round(v, 2) for v in door["stroke"]["dash_mm"]], [1.41, 0.71])
        self.assertEqual(door["commands"][1][0], "C")

    def test_hash_ignores_metadata_but_not_content(self):
        base = scene_hash(read_scene(plan()))
        other = plan(date="20270101", file_id="ff")
        self.assertNotEqual(plan(), other)
        self.assertEqual(base, scene_hash(read_scene(other)))
        self.assertNotEqual(base, scene_hash(read_scene(plan("Sala"))))

    def test_hash_depends_on_order_and_page(self):
        a, b = sheet(f"{HATCH}\n{WALL}"), sheet(f"{WALL}\n{HATCH}")
        self.assertNotEqual(scene_hash(read_scene(a)), scene_hash(read_scene(b)))
        larger = sheet(f"{HATCH}\n{WALL}", size=(1190.55, 841.89))
        self.assertNotEqual(scene_hash(read_scene(a)), scene_hash(read_scene(larger)))

    def test_form_is_flattened_with_its_matrix(self):
        scene = read_scene(graphics("q 1 0 0 1 100 200 cm /Form Do Q"))
        self.assertEqual(types(scene), ["path", "path"])
        x0, _, x1, _ = scene["objects"][0]["bounds"]
        self.assertAlmostEqual(x0, 100 * 25.4 / 72, places=2)
        self.assertAlmostEqual(x1 - x0, 40 * 25.4 / 72, places=2)

    def test_alpha_is_kept_and_blend_is_flagged(self):
        scene = read_scene(graphics(f"/Half gs {HATCH}"))
        self.assertEqual(scene["objects"][0]["fill"]["rgba"][3], 128)
        self.assertNotIn("unsupported", scene["objects"][0])
        scene = read_scene(graphics(f"/Multiply gs {HATCH}"))
        self.assertEqual(scene["objects"][0]["unsupported"], ["blend_or_mask"])

    def test_pattern_becomes_lines(self):
        for name, content in {
            "simples": "/Pattern cs /P1 scn 10 10 90 90 re f",
            "matriz e contorno côncavo":
                "q 0.8 0.3 -0.3 0.8 200 50 cm /Pattern cs /P1 scn 0 0 m 300 0 l 300 200 l 150 60 l 0 200 l h f Q",
            "traço por cima": "/Pattern cs /P1 scn 1 0 0 RG 3 w 100 100 200 80 re B",
            "uma cor": "/Tint cs 0.2 0.4 0.9 /P2 scn 50 50 200 100 re f",
            "dentro de um formulário": "q 2 0 0 2 100 100 cm /Tiled Do Q",
        }.items():
            with self.subTest(name):
                data = patterned(content)
                scene = read_scene(data)
                self.assertEqual(set(types(scene)), {"path"})
                self.assertFalse(any("unsupported" in o for o in scene["objects"]))
                self.assertLess(difference(data, scene, dpi=288), 0.008)  # a 72 dpi o PDFium arredonda o azulejo

    def test_huge_pattern_becomes_an_image(self):
        with mock.patch("graphicsync.patterns.MAX_TILES", 10):
            scene = read_scene(graphics("/Pattern cs /P1 scn 10 10 90 90 re f"))
        self.assertEqual(types(scene), ["image"])

    def test_images_and_gradients_keep_their_place_and_look(self):
        content = (f"{HATCH} q 100 0 0 50 200 200 cm /Img Do Q {WALL} "
                   "q 400 100 100 100 re W n 1 0 0 1 400 0 cm /S1 sh Q")
        data = graphics(content)
        scene = read_scene(data)
        self.assertEqual(types(scene), ["path", "image", "path", "image"])
        image, gradient = scene["objects"][1], scene["objects"][3]
        self.assertEqual([round(v / MM) for v in image["bounds"]], [200, 345, 300, 395])
        width, height, pixels = scene["images"][image["fill"]["image"]]
        self.assertEqual(list(pixels[:4]), [255, 0, 0, 255])
        self.assertEqual([round(v / MM) for v in gradient["fill"]["box"]], [400, 395, 500, 495])
        self.assertLess(difference(data, scene, with_images=True), 0.004)
        self.assertEqual(scene_hash(scene), scene_hash(read_scene(data)))
        self.assertEqual(png(width, height, pixels)[:8], b"\x89PNG\r\n\x1a\n")

    def test_what_nobody_can_see_is_left_out(self):
        hidden = read_scene(sheet(f"q 150 120 20 60 re W n {label('Fora', x=400)} Q"))
        self.assertEqual(hidden["objects"], [])

    def test_clip_only_kept_when_it_cuts(self):
        inside = read_scene(sheet(f"q 0 0 800 500 re W n {HATCH} Q"))
        self.assertNotIn("clip", inside["objects"][0])
        cut = read_scene(sheet(f"q 150 120 50 50 re W n {HATCH} Q"))["objects"][0]
        self.assertNotIn("clip", cut)
        self.assertAlmostEqual(cut["bounds"][2] - cut["bounds"][0], 50 * 25.4 / 72, places=2)
        outside = read_scene(sheet(f"q 700 500 50 50 re W n {HATCH} Q"))
        self.assertEqual(outside["objects"], [])
        text = read_scene(sheet(f"q 150 120 20 60 re W n {label('Cortado')} Q"))["objects"][0]
        self.assertEqual(text["type"], "image")
        self.assertLessEqual(text["bounds"][2] - text["bounds"][0], 20 * MM + 0.01)

    def test_hatch_lines_are_cut_by_concave_outline(self):
        outline = "100 100 m 400 100 l 400 200 l 250 200 l 250 400 l 100 400 l h W n"
        hatch = " ".join(f"{x} 0 m {x + 400} 500 l S" for x in range(-300, 500, 12))
        data = sheet(f"q {outline} 0 G 1 w {hatch} Q")
        scene = read_scene(data)
        self.assertTrue(all("clip" not in o for o in scene["objects"]))
        self.assertLess(difference(data, scene), 0.003)

    def test_rejects_bad_files(self):
        for data in (b"", b"nada", b"%PDF-1.7\nlixo"):
            with self.subTest(data), self.assertRaises(GraphicSyncError) as caught:
                read_scene(data)
            self.assertEqual(caught.exception.code, "pdf_invalid")

    def test_neighbour_on_the_same_line_does_not_change_a_text(self):
        alone = read_scene(sheet(label("A", 100, 100)))["objects"][0]
        together = read_scene(sheet(label("A", 100, 100) + "\n" + label("B", 300, 100)))["objects"][0]
        self.assertEqual(object_hash(alone), object_hash(together))

    def test_redrawn_scene_looks_like_the_pdf(self):
        cases = {
            "planta": plan(),
            "acentos e rotação": sheet(
                f"{HATCH} q 0.866 0.5 -0.5 0.866 200 50 cm {label('Área útil: 12 m²', 50, 50)} Q"),
            "form e alfa": graphics(f"{WALL} /Half gs {HATCH} q 1 0 0 1 300 200 cm /Form Do Q"),
            "clip": sheet(f"q 120 120 m 280 130 l 200 240 l h W n {HATCH} {WALL} Q {DOOR}"),
            "furo par-ímpar": sheet("0 0.5 0 rg 100 100 200 200 re 150 150 100 100 re f*"),
        }
        for name, data in cases.items():
            with self.subTest(name):
                self.assertLess(difference(data, read_scene(data), with_text=True), 0.002)

    def test_visual_check_detects_wrong_order(self):
        data = plan()
        scene = read_scene(data)
        scene["objects"].reverse()
        self.assertGreater(difference(data, scene, with_text=True), 0.002)


if __name__ == "__main__":
    unittest.main()
