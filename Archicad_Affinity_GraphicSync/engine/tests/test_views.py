import unittest

from graphicsync.validation import validate
from graphicsync.views import arrange, assign, clean
from tests import samples
from tests.test_sync import LAYOUT, SyncCase


def view(name, *box):
    return {"guid": name.lower(), "name": name, "bounds_mm": list(box)}


def box(x, y, size=5):
    return [x, y, x + size, y + size]


class AssignTests(unittest.TestCase):
    def test_sheet_objects_stay_out_of_the_views(self):
        views = clean([view("A", 0, 0, 100, 100), view("B", 120, 0, 200, 100)])
        boxes = [[0, 0, 297, 210], *[box(i, 10) for i in range(8)], *[box(130 + i, 10) for i in range(8)], box(250, 190)]
        self.assertEqual(assign(boxes, views), [None, *["a"] * 8, *["b"] * 8, None])

    def test_view_over_another_gets_its_own_objects(self):
        views = clean([view("Planta", 0, 0, 200, 200), view("Detalhe", 100, 100, 150, 150)])
        boxes = [box(10 * i, 20) for i in range(15)] + [box(110, 110)] + [box(10 * i, 160) for i in range(15)] \
            + [box(105 + i, 120) for i in range(10)]
        self.assertEqual(assign(boxes, views), ["planta"] * 31 + ["detalhe"] * 10)

    def test_a_view_is_always_one_run(self):
        views = clean([view("A", 0, 0, 100, 100), view("B", 120, 0, 200, 100)])
        boxes = [box(10, 10)] * 10 + [box(130, 10)] * 10 + [box(20, 20)] * 6
        self.assertEqual(assign(boxes, views), ["a"] * 10 + ["b"] * 10 + [None] * 6)

    def test_order_of_the_list_does_not_matter(self):
        views = clean([view("B", 120, 0, 200, 100), view("A", 0, 0, 100, 100)])
        self.assertEqual(assign([box(10, 10)] * 9 + [box(130, 10)] * 9, views), ["a"] * 9 + ["b"] * 9)
        self.assertEqual(assign([box(210, 150)], views), [None])

    def test_bad_drawings_are_ignored(self):
        self.assertEqual(clean([None, {}, view("A", 5, 5, 5, 9), {**view("B", 0, 0, 1, 1), "bounds_mm": ["x"] * 4}]), [])
        self.assertEqual(clean("nada"), [])
        same = [v["name"] for v in clean([view("Corte", 0, 0, 1, 1), {**view("Corte", 0, 0, 2, 2), "guid": "outro"}])]
        self.assertEqual(same, ["Corte", "Corte (2)"])


def text(content, *bounds):
    return {"bounds": list(bounds), "text": content}


class TitleTests(unittest.TestCase):
    VIEWS = clean([view("Corte", 0, 0, 100, 100), {**view("Corte", 120, 0, 220, 100), "guid": "b"}])

    def setUp(self):
        self.drawn = [{"bounds": box(10, 10)}] * 3 + [{"bounds": box(130, 10)}] * 3
        self.first = [{"bounds": [0, 113, 100, 113.2]}, text("1.", 1, 109, 4, 112), text("Corte", 45, 109, 55, 112)]
        self.second = [{"bounds": [120, 113, 220, 113.2]}, text("Corte", 165, 109, 175, 112), text("1:100", 208, 109, 219, 112)]
        self.stamp = [text("Corte", 230, 180, 240, 184), text("Notas", 20, 180, 60, 184)]

    def test_titles_join_their_view(self):
        order, owners = arrange(self.drawn + self.first + self.second + self.stamp, self.VIEWS)
        self.assertEqual(order, [0, 1, 2, 6, 7, 8, 3, 4, 5, 9, 10, 11, 12, 13])
        self.assertEqual(owners, ["corte"] * 3 + ["b"] * 3 + ["corte"] * 3 + ["b"] * 3 + [None] * 2)

    def test_repeating_changes_nothing(self):
        items = self.drawn + self.first + self.second + self.stamp
        order, owners = arrange(items, self.VIEWS)
        again, same = arrange([items[i] for i in order], self.VIEWS)
        self.assertEqual((again, same), (list(range(len(items))), [owners[i] for i in order]))

    def test_covered_title_stays_where_it_was(self):
        note = [{"bounds": [40, 105, 60, 120]}, {"bounds": [250, 190, 260, 200]}]
        order, owners = arrange(self.drawn + note + self.first, self.VIEWS)
        self.assertEqual((order, owners[-3:]), (list(range(11)), [None] * 3))

    def test_exact_name_wins(self):
        views = clean([view("1. Piso", 0, 0, 100, 100)])
        _, owners = arrange(self.drawn[:3] + [text("11. Piso", 40, 103, 60, 106), self.stamp[1], text("1. Piso", 40, 109, 60, 112)], views)
        self.assertEqual(owners[3:], [None, None, "1. piso"])

    def test_far_text_with_the_same_name_is_not_a_title(self):
        _, owners = arrange(self.drawn + self.stamp + [text("Corte", 20, 160, 40, 164)], self.VIEWS)
        self.assertEqual(owners[-3:], [None] * 3)


class ViewPlanTests(SyncCase):
    ALL = [view("Tudo", 0, 0, 297, 210)]

    def test_plan_carries_the_views(self):
        self.publish(samples.plan(), drawings=self.ALL)
        entry = self.make(place=[LAYOUT])["instances"][0]
        self.assertEqual([(v["id"], v["name"]) for v in entry["views"]], [("tudo", "Tudo")])
        self.assertEqual(entry["views"][0]["objects"], [o["object_id"] for o in entry["operations"]])
        self.assertEqual(validate(self.project.manifest), [])

    def test_same_pdf_with_views_for_the_first_time_changes_nothing_in_the_document(self):
        self.publish(samples.plan())
        self.assertEqual(self.sync(place=[LAYOUT])["instances"][0]["views"], [])
        self.assertEqual(self.publish(samples.plan(), drawings=self.ALL)["unchanged_layouts"], [LAYOUT])
        self.assertEqual(self.project.layout(LAYOUT)["views"][0]["name"], "Tudo")
        self.assertEqual(self.make()["instances"], [])

    def test_old_addon_keeps_known_views(self):
        self.publish(samples.plan(), drawings=self.ALL)
        self.publish(samples.plan("Sala"))
        self.assertEqual(len(self.project.layout(LAYOUT)["views"]), 1)


if __name__ == "__main__":
    unittest.main()
