"""Falhas a meio, ficheiros ocupados (comuns no Windows) e PDFs estranhos: nada fica a meias nem parado."""
import contextlib
import io
from pathlib import Path
from unittest import mock

from graphicsync import changes, exchange, jobs, patterns, store
from graphicsync import plan as planning
from graphicsync.cli import main, work_once
from graphicsync.store import write_json
from tests import samples
from tests.test_sync import LAYOUT, SyncCase

OTHER = "2" + LAYOUT[1:]


class RobustnessTests(SyncCase):
    def ask(self, request_id, **request):
        write_json(self.root / "affinity" / "request.json",
                   {"request_id": request_id, "state": self.document.state(), **request})
        return exchange.answer_request(self.root)

    def test_failed_layout_leaves_nothing_behind(self):
        original = store.Project.save_images

        def broken(project, guid, images):
            if guid == LAYOUT:
                raise PermissionError("ficheiro ocupado")
            return original(project, guid, images)

        with mock.patch.object(store.Project, "save_images", broken):
            response = jobs.process_job(self.job({LAYOUT: samples.plan(), OTHER: samples.plan()}))
        self.assertEqual(response["status"], "partial")
        self.assertEqual([row["source_layout_guid"] for row in self.project.manifest["layouts"]], [OTHER])
        self.assertEqual(self.publish(samples.plan())["changed_layouts"], [LAYOUT])

    def test_unexpected_error_does_not_stop_the_engine(self):
        path = self.job({LAYOUT: samples.plan()})
        with mock.patch.object(jobs, "read_scene", side_effect=RuntimeError("estranho")), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(work_once(self.root))
        self.assertTrue((path.parent / exchange.FAILED).exists())

    def test_request_always_gets_an_answer(self):
        self.place()
        for problem in (PermissionError("ocupado"), RuntimeError("estranho")):
            with mock.patch.object(exchange, "make_plan", side_effect=problem):
                self.assertIn("error", self.ask(type(problem).__name__, action="plan"))

    def test_locked_document_only_loses_the_backup(self):
        self.place(samples.plan("Cozinha"))
        self.publish(samples.plan("Sala"))
        document = self.root.parent / "doc.af"
        document.write_bytes(b"af")
        self.document.path = str(document)
        for row in (project := self.project).manifest["destination_documents"]:
            row["document_path"] = str(document)
        project.save()
        with mock.patch.object(exchange.shutil, "copy2", side_effect=PermissionError("ocupado")):
            reply = self.ask("a", action="plan")
        self.assertIn("cópia de segurança", " ".join(reply["plan"]["warnings"]))

    def test_preview_while_the_previous_image_is_open(self):
        self.place(samples.plan("Cozinha"))
        self.publish(samples.plan("Sala"))
        first = self.ask("a", action="preview")["previews"][0]["file"]
        with mock.patch.object(Path, "unlink", side_effect=PermissionError("aberto no Affinity")):
            second = self.ask("b", action="preview")["previews"][0]["file"]
        self.assertNotEqual(first, second)

    def test_pdf_only_objects_are_not_announced(self):
        self.place(samples.plan("Cozinha"))
        project = self.project
        row = dict(project.objects(LAYOUT)[0], source_object_id="so-no-pdf", source_hash="f" * 64)
        row["source_properties"] = {**row["source_properties"], "unsupported": ["blend_or_mask"]}
        project.manifest["objects"].append(row)
        self.assertEqual(changes.for_instance(project, project.manifest["instances"][0])["new"], [])

    def test_object_with_two_conflicts_is_one_object(self):
        instance_id = self.place(samples.plan("Cozinha"))
        project, text = self.project, self.find("text")
        entry = {"destination_instance_id": instance_id, "source_layout_guid": LAYOUT, "operations": []}
        clash = {"destination_instance_id": instance_id, "object_id": text}
        plan = {"conflicts": [{**clash, "property": "fill"}, {**clash, "property": "font"}]}
        self.assertEqual(len(changes.for_plan(project, plan, entry)["conflict"]), 1)

    def test_changed_object_removed_from_the_source_can_be_dropped(self):
        instance_id = self.place(samples.plan("Cozinha"))
        text = self.find("text")
        self.document.object(instance_id, text)["changed"]["fill"] = [1, 2, 3, 255]
        self.publish(samples.sheet("\n".join([samples.HATCH, samples.WALL, samples.DOOR])))
        plan = self.make()
        self.assertEqual([c["property"] for c in plan["conflicts"]], ["removed"])
        project = self.project
        self.assertEqual(changes.counts(changes.for_instance(project, project.manifest["instances"][0])),
                         {"new": 0, "changed": 0, "removed": 0, "conflict": 1})
        planning.resolve_conflict(self.project, instance_id, text, "source")
        plan = self.sync()
        self.assertEqual([o["op"] for o in plan["instances"][0]["operations"]], ["delete"])
        self.assertEqual(self.make()["conflicts"], [])

    def test_run_asks_for_the_folder(self):
        self.publish(samples.plan())
        for typed, code in ((f'"{self.root}" ', 0), ('""', 2), ("", 2)):
            with mock.patch("builtins.input", return_value=typed), contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["run", "", "--once"]), code)

    def test_strange_pdf_content_is_left_alone(self):
        data = samples.plan()
        with mock.patch.object(patterns, "uses_blending", side_effect=RuntimeError("estranho")):
            self.assertEqual(patterns.prepare(data), (data, True))
