import unittest

from graphicsync.validation import validate
from graphicsync.views import assign, clean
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
