import unittest

from graphicsync.matching import match_objects
from graphicsync.pdf_scene import MM, read_scene
from graphicsync.texts import merge_texts
from graphicsync.visual import difference

from .samples import HATCH, label, sheet


def words(*parts, x=100, y=300, size=18, style="0 0 0 rg"):
    """Uma linha como o Archicad a escreve: cada palavra um Tj, com a posição da seguinte num Td."""
    out, step = [f"BT /F1 {size} Tf {style} {x} {y} Td"], 0
    for part in parts:
        out.append(f"{step:.4f} 0 Td ({part}) Tj")
        step = sum(WIDTHS[letter] for letter in part) * size / 1000
    return " ".join([*out, "ET"])


WIDTHS = {" ": 278, "A": 667, "B": 667, "C": 722, "1": 556, "2": 556, ",": 278, "a": 556, "b": 556}  # Helvetica


def texts(*content, merge=True):
    return [o for o in read_scene(sheet("\n".join(content)), merge)["objects"] if o["type"] == "text"]


class TextsTest(unittest.TestCase):
    def test_words_of_a_line_become_one_text(self):
        content = words("Aa ", "Bb ", "C")
        self.assertEqual(len(texts(content, merge=False)), 3)
        (line,) = texts(content)
        self.assertEqual(line["text"], "Aa Bb C")
        self.assertAlmostEqual(line["x"], 100 * MM, places=2)
        data = sheet(content)
        self.assertLess(difference(data, read_scene(data), with_text=True), 0.0005)

    def test_split_word_and_double_space(self):
        self.assertEqual(texts(words("Aa", "bb  ", "C"))[0]["text"], "Aabb  C")

    def test_lines_of_a_paragraph_become_one_text(self):
        content = [words("Aa ", "B", y=300 - 21 * i) for i in range(3)]
        (paragraph,) = texts(*content)
        self.assertEqual(paragraph["text"], "Aa B\nAa B\nAa B")
        self.assertAlmostEqual(paragraph["leading_mm"], 21 * MM, places=2)
        data = sheet("\n".join(content))
        self.assertLess(difference(data, read_scene(data), with_text=True), 0.0005)

    def test_rotated_text_is_joined_too(self):
        content = f"q 0 1 -1 0 400 0 cm {words('Aa ', 'B', y=100)} {words('Aa ', 'C', y=79)} Q"
        self.assertEqual([t["text"] for t in texts(content)], ["Aa B\nAa C"])

    def test_neighbours_stay_apart(self):
        cases = {
            "cotas na mesma linha": [words("1,2"), words("2,1", x=145)],
            "outra cor": [words("Aa "), words("B", x=100 + 28, style="1 0 0 rg")],
            "outro tamanho": [words("Aa ", y=300), words("Aa", y=279, size=17)],
            "linhas afastadas": [words("Aa"), words("Aa", y=260)],
            "outro alinhamento": [words("Aa"), words("Aa", x=104, y=279)],
            "desenho pelo meio": [words("Aa"), HATCH, words("Aa", y=279)],
        }
        for name, content in cases.items():
            with self.subTest(name):
                self.assertEqual(len(texts(*content)), 2)

    def test_uneven_lines_start_another_text(self):
        found = texts(words("A", y=300), words("B", y=279), words("C", y=252))
        self.assertEqual([t["text"] for t in found], ["A\nB", "C"])

    def test_measures_never_leave_the_module(self):
        for merge in (True, False):
            self.assertFalse([k for t in texts(label("Sala"), merge=merge) for k in t if k.startswith("_")])

    def test_unmeasurable_letters_are_not_joined(self):
        base = texts(words("Aa "))[0]
        items = [{**base, "_advance": 0.0, "_space": 1.0}, {**base, "x": base["x"] + 1, "_advance": 1.0, "_space": 1.0}]
        self.assertEqual(len(merge_texts(items)), 2)

    def test_project_from_before_keeps_the_first_word_id(self):
        content = [words("Aa ", "Bb ", "C")]
        old = {f"id{i}": {**t, "z": i} for i, t in enumerate(texts(*content, merge=False))}
        match = match_objects(old, texts(*content))
        self.assertEqual((match.pairs, match.new, match.ambiguous_new), ({0: "id0"}, [], []))
        self.assertEqual(sorted(match.removed), ["id1", "id2"])

    def test_second_word_as_wide_as_the_line_is_not_a_rival(self):
        content = words("1 ", "Aabbaabbaa")
        old = {f"id{i}": {**t, "z": i} for i, t in enumerate(texts(content, merge=False))}
        match = match_objects(old, texts(content))
        self.assertEqual((match.pairs, match.removed), ({0: "id0"}, ["id1"]))

    def test_label_drawn_twice_can_change(self):
        before, after = 2 * texts(words("Aa")), 2 * texts(words("Ab"))
        old = {f"id{i}": {**t, "z": i} for i, t in enumerate(before)}
        self.assertEqual(match_objects(old, after).pairs, {0: "id0", 1: "id1"})


if __name__ == "__main__":
    unittest.main()
