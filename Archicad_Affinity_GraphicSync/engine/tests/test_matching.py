import random
import time
import unittest

from graphicsync.matching import match_objects
from graphicsync.pdf_scene import read_scene
from tests.samples import DOOR, HATCH, WALL, label, sheet


def objects(*content):
    # Sem juntar fragmentos: aqui testa-se a correspondência, objeto a objeto.
    return read_scene(sheet("\n".join(content)), merge=False)["objects"]


def match(old, new):
    ids = {f"o{i}": item for i, item in enumerate(old)}
    return match_objects(ids, new)


def lines(n, dx=0, x=100):
    return [f"0 G 1 w {x + i * 5 + dx} 100 m {x + i * 5 + dx} 200 l S" for i in range(n)]


class MatchingTest(unittest.TestCase):
    def assert_clean(self, m):
        self.assertEqual((m.ambiguous_old, m.ambiguous_new), ([], []))

    def test_identical(self):
        old = objects(HATCH, WALL, label("A"))
        m = match(old, objects(HATCH, WALL, label("A")))
        self.assertEqual(m.pairs, {0: "o0", 1: "o1", 2: "o2"})
        self.assertEqual((m.new, m.removed), ([], []))
        self.assert_clean(m)

    def test_reorder_keeps_identity(self):
        m = match(objects(HATCH, WALL), objects(WALL, HATCH))
        self.assertEqual(m.pairs, {0: "o1", 1: "o0"})

    def test_insert_and_remove(self):
        m = match(objects(HATCH, WALL), objects(HATCH, label("Novo", 500, 500)))
        self.assertEqual((m.pairs, m.new, m.removed), ({0: "o0"}, [1], ["o1"]))
        self.assert_clean(m)

    def test_text_edited_in_place(self):
        m = match(objects(HATCH, label("Sala")), objects(HATCH, label("Quarto")))
        self.assertEqual(m.pairs, {0: "o0", 1: "o1"})

    def test_moved_unique_object(self):
        m = match(objects(HATCH, label("Sala", 100, 100)), objects(HATCH, label("Sala", 600, 400)))
        self.assertEqual(m.pairs, {0: "o0", 1: "o1"})

    def test_colour_change_in_place(self):
        m = match(objects(HATCH), objects(HATCH.replace("0.8 0.8 0.8", "1 0 0")))
        self.assertEqual(m.pairs, {0: "o0"})

    def test_group_moved_together(self):
        m = match(objects(*lines(20)), objects(*lines(20, dx=2.5)))
        self.assertEqual(m.pairs, {i: f"o{i}" for i in range(20)})

    def test_one_of_many_equal_lines_removed(self):
        remaining = lines(6)
        del remaining[2]
        m = match(objects(*lines(6)), objects(*remaining))
        self.assertEqual(m.pairs, {0: "o0", 1: "o1", 2: "o3", 3: "o4", 4: "o5"})
        self.assertEqual(m.removed, ["o2"])
        self.assert_clean(m)

    def test_ambiguous_is_not_guessed(self):
        # Duas etiquetas iguais: uma desaparece e a outra aparece noutro sítio.
        m = match(objects(label("P1", 100, 100), label("P1", 300, 300)), objects(label("P1", 200, 200)))
        self.assertEqual((m.pairs, m.new, m.removed), ({}, [], []))
        self.assertEqual((sorted(m.ambiguous_old), m.ambiguous_new), (["o0", "o1"], [0]))

    def test_same_length_elsewhere_does_not_steal_identity(self):
        def wall(y, length):
            return f"0 G 1 w 100 {y} m {100 + length} {y} l S"
        # A linha de baixo cresce até ao comprimento antigo da de cima, que também cresce.
        m = match(objects(wall(100, 80), wall(300, 100)), objects(wall(100, 100), wall(300, 130)))
        self.assertEqual(m.pairs, {0: "o0", 1: "o1"})

    def test_swapped_texts_are_not_guessed(self):
        m = match(objects(label("Sala", 100, 100), label("Quarto", 400, 300)),
                  objects(label("Quarto", 100, 100), label("Sala", 400, 300)))
        self.assertEqual((m.pairs, len(m.ambiguous_old), len(m.ambiguous_new)), ({}, 2, 2))

    def test_every_object_is_accounted_for_once(self):
        rng = random.Random(7)
        pool = [label(t, x, y) for t in "ABC" for x in (100, 104, 300) for y in (100, 300)]
        pool += lines(6) + [HATCH, WALL, DOOR]
        for _ in range(60):
            old = objects(*rng.choices(pool, k=8))
            new = objects(*rng.choices(pool, k=8))
            m = match(old, new)
            self.assertEqual(sorted([*m.pairs, *m.new, *m.ambiguous_new]), list(range(len(new))))
            self.assertEqual(sorted([*m.pairs.values(), *m.removed, *m.ambiguous_old]),
                             sorted(f"o{i}" for i in range(len(old))))

    def test_large_sheet_stays_fast(self):
        rng = random.Random(1)
        base = [(rng.uniform(0, 800), rng.uniform(0, 500), rng.uniform(5, 40)) for _ in range(6000)]
        draw = lambda s: f"0 G 1 w {s[0]:.2f} {s[1]:.2f} m {s[0] + s[2]:.2f} {s[1] + 3:.2f} l S"
        changed = [(x, y, w + 6) if i % 3 == 0 else (x, y, w) for i, (x, y, w) in enumerate(base)]
        old, new = objects(*map(draw, base)), objects(*map(draw, changed))
        start = time.perf_counter()
        m = match(old, new)
        self.assertLess(time.perf_counter() - start, 10)
        wrong = [i for i, old_id in m.pairs.items() if old_id != f"o{i}"]
        self.assertEqual(wrong, [])
        # Linhas quase sobrepostas podem ficar por resolver, mas têm de ser poucas.
        self.assertGreater(len(m.pairs), 0.95 * len(new))
        self.assertEqual((m.new, m.removed), ([], []))


if __name__ == "__main__":
    unittest.main()
