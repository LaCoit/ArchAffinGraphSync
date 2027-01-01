import json
import tempfile
import unittest
from pathlib import Path

from graphicsync import progress


class ProgressTests(unittest.TestCase):
    def test_words_and_fraction(self):
        text, detail, part, over = progress.describe({"step": "apply", "sheet": 2, "total": 4, "name": "Corte", "done": 50, "of": 100})
        self.assertEqual((text, detail, over), ("A colocar a folha 2 de 4", "Corte · 50 de 100 objetos", False))
        self.assertAlmostEqual(part, 0.375)
        self.assertEqual(progress.describe({"step": "done", "total": 3, "placed": 2})[::3], ("Pronto: 2 de 3 folha(s).", True))
        self.assertTrue(progress.describe({"step": "failed"})[3])
        for broken in ({"step": "apply", "total": "x", "of": None, "done": -5}, {"step": "?", "sheet": 99}):
            self.assertTrue(0 <= progress.describe(broken)[2] <= 1)

    def test_only_recent_and_whole_files(self):
        with tempfile.TemporaryDirectory() as folder:
            roots = [Path(folder) / "a", Path(folder) / "b", Path(folder) / "c"]
            for root, text in zip(roots, (json.dumps({"step": "plan"}), "{partido")):
                (root / "affinity").mkdir(parents=True)
                (root / "affinity" / progress.FILE).write_text(text, encoding="utf-8")
            self.assertEqual(progress.latest(roots, 0)["step"], "plan")
            self.assertIsNone(progress.latest(roots, 2e10))
