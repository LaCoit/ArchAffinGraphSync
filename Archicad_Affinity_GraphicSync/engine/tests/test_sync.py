"""Regressão do ciclo completo: job → manifesto → plano → documento → confirmação."""
import contextlib
import copy
import io
import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from graphicsync import GraphicSyncError
from graphicsync import plan as planning
from graphicsync.cli import main
from graphicsync.exchange import answer_request, import_pdf, pending_jobs, run_job
from graphicsync.jobs import accept_ambiguous, process_job
from graphicsync.store import KEEP_BACKUPS, Project, backup_path, write_json
from tests import samples

LAYOUT = "11111111-1111-1111-1111-111111111111"
OTHER = "22222222-2222-2222-2222-222222222222"
NOTE = samples.label("Nota", x=400, y=400)


class FakeDocument:
    """O que o Adapter faz, em memória: aplica planos e descreve o documento."""

    def __init__(self):
        self.instances = {}
        self.path = "C:\\Obra\\prancha.af"

    def state(self):
        return {
            "state_version": "1", "affinity_version": "3.3.4",
            "document": {"persistent_uuid": "doc-uuid", "title": "Prancha", "path": self.path},
            "instances": [copy.deepcopy(i) for i in self.instances.values()],
        }

    def apply(self, plan):
        for entry in plan["instances"]:
            instance = self.instances.setdefault(entry["destination_instance_id"], {
                "destination_instance_id": entry["destination_instance_id"],
                "source_layout_guid": entry["source_layout_guid"], "name": entry["name"],
                "created_from_instance_id": None, "last_sync_id": None, "objects": []})
            objects = instance["objects"]
            assert [o["source_object_id"] for o in objects] == entry["base_object_ids"]
            if entry["order"]:
                rank = {k: i for i, k in enumerate(entry["order"])}
                managed = iter(sorted((o for o in objects if o["source_object_id"] in rank),
                                      key=lambda o: rank[o["source_object_id"]]))
                objects[:] = [next(managed) if o["source_object_id"] in rank else o for o in objects]
            for op in entry["operations"]:
                ids = [o["source_object_id"] for o in objects]
                if op["op"] == "create":
                    at = ids.index(op["after"]) + 1 if op["after"] else 0
                    objects.insert(at, {"source_object_id": op["object_id"], "applied_hash": op["hash"], "changed": {}})
                elif op["op"] == "delete":
                    del objects[ids.index(op["object_id"])]
                else:
                    item = objects[ids.index(op["object_id"])]
                    item["applied_hash"] = op["hash"]
                    for name in op.get("reset", []):
                        item["changed"].pop(name, None)
            instance["last_sync_id"] = plan["sync_id"]

    def object(self, instance_id, object_id):
        return next(o for o in self.instances[instance_id]["objects"] if o["source_object_id"] == object_id)

    def ids(self, instance_id):
        return [o["source_object_id"] for o in self.instances[instance_id]["objects"]]


class SyncCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()) / "GraphicSync"
        self.root.mkdir()
        self.addCleanup(shutil.rmtree, self.root.parent)
        self.document = FakeDocument()
        self.jobs = 0

    # --- ajudas ----------------------------------------------------------------

    def job(self, pdfs, job_id=None, project_id="projeto", drawings=None, **changes):
        self.jobs += 1
        job_id = job_id or f"job-{self.jobs}"
        staging = self.root / ".staging" / job_id
        staging.mkdir(parents=True, exist_ok=True)
        layouts = []
        for guid, data in pdfs.items():
            if data is not None:
                (staging / f"{guid}.pdf").write_bytes(data)
            layouts.append({"source_layout_guid": guid, "source_layout_name": "Planta", "source_layout_id": "A.01",
                            "output_file": f"{guid}.pdf", "page_width_mm": 297, "page_height_mm": 210,
                            **({} if drawings is None else {"drawings": drawings})})
        job = {"protocol_version": "0.4", "command": "process_published_layouts", "job_id": job_id,
               "project_id": project_id, "archicad_version": "30", "project_directory": str(self.root),
               "staging_directory": str(staging), "published_layouts": layouts, **changes}
        path = staging / "job.json"
        path.write_text(json.dumps(job), encoding="utf-8")
        return path

    def publish(self, data, guid=LAYOUT, drawings=None):
        response = process_job(self.job({guid: data}, drawings=drawings))
        self.assertEqual(response["status"], "success", response)
        return response

    @property
    def project(self):
        return Project(self.root).load()

    def make(self, **kwargs):
        return planning.make_plan(self.project, self.document.state(), **kwargs)

    def sync(self, **kwargs):
        plan = self.make(**kwargs)
        self.document.apply(plan)
        planning.confirm_plan(self.project, self.document.state())
        return plan

    def place(self, data=None):
        self.publish(data or samples.plan())
        self.sync(place=[LAYOUT])
        return next(iter(self.document.instances))

    def find(self, kind):
        return next(o["source_object_id"] for o in self.project.objects(LAYOUT) if o["object_type"] == kind)

    def assertCode(self, code, call, *args, **kwargs):
        with self.assertRaises(GraphicSyncError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)


class JobTests(SyncCase):
    def test_first_job_creates_a_valid_project(self):
        response = self.publish(samples.plan())
        self.assertEqual(response["changed_layouts"], [LAYOUT])
        layout = self.project.layout(LAYOUT)
        self.assertEqual(layout["status"], "new")
        self.assertTrue((self.root / layout["output_path"]).is_file())

    def test_only_metadata_changed_is_unchanged(self):
        self.publish(samples.plan())
        response = self.publish(samples.plan(date="20270101", file_id="ff"))
        self.assertEqual((response["changed_layouts"], response["unchanged_layouts"]), ([], [LAYOUT]))

    def test_repeated_job_has_no_effect(self):
        path = self.job({LAYOUT: samples.plan()})
        first = process_job(path)
        before = (self.root / "graphicsync.manifest.json").read_bytes()
        self.assertEqual(process_job(path), first)
        self.assertEqual((self.root / "graphicsync.manifest.json").read_bytes(), before)

    def test_text_edit_keeps_every_id(self):
        self.publish(samples.plan())
        before = {o["source_object_id"]: o["source_hash"] for o in self.project.objects(LAYOUT)}
        self.publish(samples.plan("Sala"))
        after = {o["source_object_id"]: o["source_hash"] for o in self.project.objects(LAYOUT)}
        self.assertEqual(set(before), set(after))
        self.assertEqual([k for k in before if before[k] != after[k]], [self.find("text")])

    def test_bad_pdf_does_not_damage_the_accepted_one(self):
        self.publish(samples.plan())
        accepted = (self.root / self.project.layout(LAYOUT)["output_path"]).read_bytes()
        response = process_job(self.job({LAYOUT: b"%PDF-1.7 lixo", OTHER: samples.plan("Outra")}))
        self.assertEqual((response["status"], response["failed_layouts"], response["changed_layouts"]),
                         ("partial", [LAYOUT], [OTHER]))
        self.assertEqual((self.root / self.project.layout(LAYOUT)["output_path"]).read_bytes(), accepted)

    def test_failed_job_can_be_retried(self):
        path = self.job({LAYOUT: None})
        response = process_job(path)
        self.assertEqual((response["status"], response["errors"][0]["code"]), ("failed", "pdf_missing"))
        (path.parent / f"{LAYOUT}.pdf").write_bytes(samples.plan())
        self.assertEqual(process_job(path)["status"], "success")

    def test_paths_outside_staging_are_refused(self):
        (self.root / "fora.pdf").write_bytes(samples.plan())
        for name in ("../../fora.pdf", "..\\..\\fora.pdf", "/etc/passwd", "C:\\fora.pdf", "C:fora.pdf", "\\\\pc\\a.pdf"):
            path = self.job({LAYOUT: samples.plan()})
            job = json.loads(path.read_text())
            job["published_layouts"][0]["output_file"] = name
            path.write_text(json.dumps(job))
            with self.subTest(name):
                self.assertEqual(process_job(path)["errors"][0]["code"], "path_unsafe")

    @unittest.skipIf(os.name == "nt", "criar links exige privilégios no Windows")
    def test_symlinks_are_refused(self):
        outside = self.root / "fora.pdf"
        outside.write_bytes(samples.plan())
        path = self.job({LAYOUT: None})
        (path.parent / f"{LAYOUT}.pdf").symlink_to(outside)
        self.assertEqual(process_job(path)["errors"][0]["code"], "path_unsafe")

    def test_invalid_jobs_are_refused(self):
        self.publish(samples.plan())
        data = {LAYOUT: samples.plan()}
        self.assertCode("protocol_unsupported", process_job, self.job(data, protocol_version="9"))
        self.assertCode("project_mismatch", process_job, self.job(data, project_id="outro"))
        self.assertCode("job_invalid", process_job, self.job({}))
        self.assertCode("path_unsafe", process_job, self.job(data, staging_directory=str(self.root.parent)))

    def test_busy_project(self):
        self.publish(samples.plan())
        path = self.job({LAYOUT: samples.plan("Sala")})
        with Project(self.root).lock():
            self.assertCode("project_busy", process_job, path)

    def test_backups_are_limited_and_restorable(self):
        self.publish(samples.plan("Antes"))
        old = self.project.layout(LAYOUT)["source_hash"]
        self.publish(samples.plan("Depois"))
        project = self.project
        project.restore_backup()
        self.assertEqual(self.project.layout(LAYOUT)["source_hash"], old)
        for count in range(KEEP_BACKUPS + 3):
            project.manifest["affinity_version"] = str(count)
            project.save()
        self.assertEqual(len(project.backups()), KEEP_BACKUPS)
        project.save()  # nada mudou: nem cópia nem escrita
        self.assertEqual(json.loads(project.backups()[-1].read_text(encoding="utf-8"))["affinity_version"], str(KEEP_BACKUPS + 1))
        with mock.patch("graphicsync.store.MAX_BACKUP_BYTES", 1):
            project.manifest["affinity_version"] = "fim"
            project.save()
        self.assertEqual(len(project.backups()), 3)

    def test_project_of_an_older_version(self):
        """Até à 0.14.0 os objetos estavam dentro do manifesto."""
        instance = self.place()
        project = self.project
        old = {**project.manifest, "schema_version": "0.5", "objects": project.objects(LAYOUT)}
        for row in old["layouts"]:
            del row["objects_file"], row["unresolved_objects"]
        write_json(project.manifest_path, old)
        shutil.rmtree(project.internal / "layouts")
        self.assertEqual(self.project.manifest["layouts"][0]["unresolved_objects"], 0)
        self.assertEqual(self.make()["instances"], [])
        self.assertEqual(json.loads(project.manifest_path.read_text(encoding="utf-8"))["objects"], [])
        self.publish(samples.plan("Sala"))
        self.assertEqual([o["op"] for o in self.sync()["instances"][0]["operations"]], ["update"])
        for _ in range(3):  # também se consegue voltar atrás, até antes da mudança
            project.restore_backup()
        self.assertTrue(self.project.objects(LAYOUT))
        self.assertIn(instance, self.document.instances)

    def test_only_the_changed_sheet_is_written(self):
        self.publish(samples.plan())
        self.publish(samples.plan("Outra"), guid=OTHER)
        folder = self.root / ".graphicsync" / "layouts"
        before = {p.name for p in folder.iterdir()}
        project = self.project
        self.assertEqual(project.rows, {})
        self.publish(samples.plan("Sala"))
        self.assertEqual(len({p.name for p in folder.iterdir()} - before), 1)
        for path in folder.iterdir():  # já fora do alcance das cópias de segurança
            os.utime(path, (1, 1))
        self.publish(samples.plan("Quarto"))
        self.publish(samples.plan("Sótão"))
        project = self.project
        project.check_files()
        self.assertEqual(len(list(folder.iterdir())), 2 + 2)
        project.restore_backup()
        self.assertEqual(next(o for o in self.project.objects(LAYOUT) if o["object_type"] == "text")["source_properties"]["text"], "Quarto")

    def test_invalid_manifest_is_never_written(self):
        self.publish(samples.plan())
        project = self.project
        before = project.manifest_path.read_bytes()
        project.manifest["layouts"][0]["status"] = "inventado"
        self.assertCode("manifest_invalid", project.save)
        self.assertEqual(project.manifest_path.read_bytes(), before)


class PlanTests(SyncCase):
    def test_place_then_nothing_to_do(self):
        instance = self.place()
        self.assertEqual(self.document.ids(instance), [o["source_object_id"] for o in self.project.objects(LAYOUT)])
        self.assertEqual(self.make()["instances"], [])

    def test_document_created_by_the_script_is_saved_later(self):
        self.document.path = None
        self.place()
        self.assertEqual(self.make()["instances"], [])
        self.document.path = "C:\\Obra\\nova.af"
        self.assertEqual(self.make()["instances"], [])
        (row,) = self.project.manifest["destination_documents"]
        self.assertEqual(row["document_path"], "C:\\Obra\\nova.af")
        self.document.path = None  # o mesmo documento não pode voltar a não ter ficheiro
        self.assertCode("document_unsaved", planning.make_plan, self.project, self.document.state())

    def test_update_touches_only_what_changed(self):
        self.place()
        self.publish(samples.plan("Sala"))
        (entry,) = self.sync()["instances"]
        (operation,) = entry["operations"]
        self.assertEqual((operation["op"], operation["object_id"], operation["set"]),
                         ("update", self.find("text"), {"text.content": "Sala"}))
        self.assertEqual(self.make()["instances"], [])

    def test_plan_without_apply_is_not_confirmed(self):
        self.place()
        self.publish(samples.plan("Sala"))
        self.make()
        self.assertEqual(planning.confirm_plan(self.project, self.document.state()), [])
        self.assertEqual(len(self.make()["instances"]), 1)

    def test_local_change_survives_other_source_changes(self):
        instance, text = self.place(), self.find("text")
        self.document.object(instance, text)["changed"] = {"fill": "#ff0000"}
        self.publish(samples.plan("Sala"))
        plan = self.sync()
        self.assertEqual(plan["conflicts"], [])
        self.assertEqual(plan["instances"][0]["operations"][0]["set"], {"text.content": "Sala"})
        self.assertEqual(self.document.object(instance, text)["changed"], {"fill": "#ff0000"})

    def conflicting(self):
        instance, text = self.place(), self.find("text")
        self.document.object(instance, text)["changed"] = {"text.content": "Kitchen"}
        self.publish(samples.plan("Sala"))
        plan = self.make()
        self.assertEqual(plan["instances"], [])
        self.assertEqual([(c["object_id"], c["property"], c["source_value"], c["local_value"])
                          for c in plan["conflicts"]], [(text, "text.content", "Sala", "Kitchen")])
        return instance, text

    def test_conflict_keep_local(self):
        instance, text = self.conflicting()
        planning.resolve_conflict(self.project, instance, text, "local")
        plan = self.sync()
        self.assertEqual((plan["conflicts"], plan["instances"][0]["operations"][0]["set"]), ([], {}))
        self.assertEqual(self.document.object(instance, text)["changed"], {"text.content": "Kitchen"})
        self.publish(samples.plan("Quarto"))
        self.assertEqual(len(self.make()["conflicts"]), 1)

    def test_conflict_accept_source(self):
        instance, text = self.conflicting()
        planning.resolve_conflict(self.project, instance, text, "source")
        operation = self.sync()["instances"][0]["operations"][0]
        self.assertEqual((operation["set"], operation["reset"]), ({"text.content": "Sala"}, ["text.content"]))
        self.assertEqual(self.project.manifest["overrides"], [])
        self.assertEqual(self.make()["instances"], [])

    def test_reset_override_without_source_change(self):
        instance, text = self.place(), self.find("text")
        self.document.object(instance, text)["changed"] = {"text.content": "Kitchen"}
        self.assertEqual(self.make()["instances"], [])
        planning.reset_override(self.project, instance, text)
        self.assertEqual(self.sync()["instances"][0]["operations"][0]["set"], {"text.content": "Cozinha"})

    def test_images_are_stored_once_and_forgotten_when_unused(self):
        picture = "q 100 0 0 50 200 200 cm /Img Do Q"
        first = samples.graphics(f"{samples.WALL} {picture}")
        self.place(first)
        folder = self.root / self.project.images_directory(LAYOUT)
        (stored,) = folder.glob("*.png")
        self.assertEqual(stored.read_bytes()[:4], b"\x89PNG")
        self.assertEqual(self.project.layout(LAYOUT)["representation"], "editable_vector")
        picture_id = self.find("image")

        self.publish(first.replace(b"\xff\x00\x00\x00\xff\x00", b"\x00\x00\xff\xff\xff\x00"))
        self.assertEqual(len(list(folder.glob("*.png"))), 2)  # a aplicada ainda faz falta
        plan = self.sync()
        (entry,) = plan["instances"]
        (operation,) = entry["operations"]
        self.assertEqual((operation["op"], operation["object_id"]), ("update", picture_id))
        self.assertTrue((self.root / entry["images"] / operation["set"]["fill"]["image"]).is_file())

        self.publish(samples.graphics(samples.WALL))
        self.sync()
        for old in (self.root / ".graphicsync" / "plans").iterdir():
            old.unlink()  # os planos antigos ainda permitem anular no Affinity; saem ao fim de 50
        self.publish(samples.graphics(samples.DOOR))
        self.assertEqual(list(folder.glob("*.png")), [])

    def test_local_delete_is_kept_until_restored(self):
        instance, text = self.place(), self.find("text")
        objects = self.document.instances[instance]["objects"]
        objects.remove(self.document.object(instance, text))
        self.publish(samples.plan("Sala"))
        self.sync()
        self.assertNotIn(text, self.document.ids(instance))
        self.assertEqual(self.project.instance(instance)["deleted_object_ids"], [text])
        planning.restore_deleted(self.project, instance, text)
        self.sync()
        self.assertIn(text, self.document.ids(instance))

    def test_undone_sync_is_not_a_delete(self):
        instance = self.place()
        before = copy.deepcopy(self.document.instances)
        self.publish(samples.sheet("\n".join([samples.HATCH, samples.WALL, samples.DOOR,
                                              samples.label("Cozinha"), NOTE])))
        self.sync()
        added = self.document.ids(instance)[-1]
        self.document.instances = before
        plan = self.sync()
        self.assertEqual(self.project.instance(instance)["deleted_object_ids"], [])
        self.assertIn(added, self.document.ids(instance))
        self.assertTrue(any("anulada" in w for w in plan["warnings"]))

    def test_new_object_goes_to_its_place(self):
        instance = self.place(samples.sheet("\n".join([samples.HATCH, samples.label("Cozinha")])))
        self.publish(samples.sheet("\n".join([samples.HATCH, samples.WALL, samples.label("Cozinha")])))
        self.sync()
        self.assertEqual(self.document.ids(instance), [o["source_object_id"] for o in self.project.objects(LAYOUT)])

    def test_source_reorder(self):
        self.place(samples.sheet("\n".join([samples.HATCH, samples.WALL, samples.label("Cozinha")])))
        self.publish(samples.sheet("\n".join([samples.WALL, samples.HATCH, samples.label("Cozinha")])))
        plan = self.sync()
        instance = next(iter(self.document.instances))
        wanted = [o["source_object_id"] for o in self.project.objects(LAYOUT)]
        self.assertEqual(plan["instances"][0]["order"], wanted)
        self.assertEqual(self.document.ids(instance), wanted)
        self.assertEqual(self.make()["instances"], [])

    def test_removed_in_source(self):
        instance, text = self.place(), self.find("text")
        self.publish(samples.sheet("\n".join([samples.HATCH, samples.WALL, samples.DOOR])))
        self.sync()
        self.assertNotIn(text, self.document.ids(instance))
        self.assertIsNone(self.project.find("objects", source_layout_guid=LAYOUT, source_object_id=text))

    def test_removed_in_source_but_edited_locally_is_a_conflict(self):
        instance, text = self.place(), self.find("text")
        self.document.object(instance, text)["changed"] = {"fill": "#ff0000"}
        self.publish(samples.sheet("\n".join([samples.HATCH, samples.WALL, samples.DOOR])))
        plan = self.sync()
        self.assertEqual([c["property"] for c in plan["conflicts"]], ["removed"])
        self.assertIn(text, self.document.ids(instance))

    def test_unregistered_copy_blocks_both(self):
        instance = self.place()
        state = self.document.state()
        state["instances"].append(copy.deepcopy(state["instances"][0]))
        self.publish(samples.plan("Sala"))
        plan = planning.make_plan(self.project, state)
        self.assertEqual(plan["instances"], [])
        self.assertIn("Registar cópia", plan["warnings"][0])
        self.assertEqual(self.project.instance(instance)["instance_state"], "linked")

    def test_registered_copy_is_independent(self):
        instance, text = self.place(), self.find("text")
        twin = copy.deepcopy(self.document.instances[instance])
        twin.update(destination_instance_id="inst-copia", created_from_instance_id=instance)
        self.document.instances["inst-copia"] = twin
        self.document.object("inst-copia", text)["changed"] = {"text.content": "Kitchen"}
        self.publish(samples.plan("Sala"))
        plan = self.sync()
        self.assertEqual([e["destination_instance_id"] for e in plan["instances"]], [instance])
        self.assertEqual([c["destination_instance_id"] for c in plan["conflicts"]], ["inst-copia"])

    def test_missing_instance_is_never_deleted(self):
        instance = self.place()
        self.document.instances.clear()
        plan = self.make()
        self.assertEqual(self.project.instance(instance)["instance_state"], "needs_relink")
        self.assertEqual(plan["instances"], [])

    def test_detached_instance_is_left_alone(self):
        instance = self.place()
        planning.detach(self.project, instance)
        self.publish(samples.plan("Sala"))
        self.assertEqual(self.make()["instances"], [])

    def test_duplicated_object_is_blocked(self):
        instance, text = self.place(), self.find("text")
        self.document.instances[instance]["objects"].append(copy.deepcopy(self.document.object(instance, text)))
        self.publish(samples.plan("Sala"))
        plan = self.make()
        operations = [o for e in plan["instances"] for o in e["operations"]]
        self.assertEqual(operations, [])
        self.assertIn("duplicados", plan["warnings"][0])

    def test_local_move_adds_up_with_source_geometry(self):
        instance, text = self.place(), self.find("text")
        for item in self.document.instances[instance]["objects"]:
            item["changed"] = {"transform": [1, 0, 50, 0, 1, 0]}
        self.publish(samples.sheet("\n".join([samples.HATCH, samples.WALL, samples.DOOR,
                                              samples.label("Cozinha", x=160)])))
        plan = self.sync()
        (operation,) = plan["instances"][0]["operations"]
        self.assertEqual((plan["conflicts"], operation["object_id"], list(operation["set"])), ([], text, ["geometry"]))
        self.assertNotEqual(operation["previous_geometry"], operation["set"]["geometry"])
        planning.reset_override(self.project, instance, text, "transform")
        (operation,) = self.make()["instances"][0]["operations"]
        self.assertEqual((operation["reset"], operation["set"]), (["transform"], {}))
        self.assertIn("x", operation["current_geometry"])

    def test_moved_document(self):
        self.place()
        self.document.path = "c:/obra/PRANCHA.af"
        self.assertEqual(self.make()["instances"], [])
        self.document.path = "C:\\Obra\\novo nome.af"
        self.assertCode("document_path_changed", self.make)
        self.assertEqual(self.make(change="moved")["instances"], [])
        self.assertEqual(self.make()["instances"], [])

    def test_copied_document_is_independent(self):
        instance, text = self.place(), self.find("text")
        original = copy.deepcopy(self.document)
        self.document.path = "C:\\Obra\\copia.af"
        self.assertCode("copy_not_registered", self.make, change="copied")
        twin = self.document.instances.pop(instance)
        twin.update(destination_instance_id="inst-copia", created_from_instance_id=instance)
        self.document.instances["inst-copia"] = twin
        self.assertEqual(self.make(change="copied")["instances"], [])
        self.publish(samples.plan("Sala"))
        self.assertEqual([e["destination_instance_id"] for e in self.sync()["instances"]], ["inst-copia"])
        self.document = original
        plan = self.sync()
        self.assertEqual([e["destination_instance_id"] for e in plan["instances"]], [instance])
        self.assertEqual({i["instance_state"] for i in self.project.manifest["instances"]}, {"linked"})
        self.assertNotIn(text, self.project.instance(instance)["deleted_object_ids"])

    def test_late_confirmation_keeps_user_deletes(self):
        self.publish(samples.plan())
        self.document.apply(self.make(place=[LAYOUT]))
        (instance,) = self.document.instances
        removed = self.document.instances[instance]["objects"].pop()["source_object_id"]
        planning.confirm_plan(self.project, self.document.state(), late=True)
        self.assertEqual(self.make()["instances"], [])
        self.assertEqual(self.project.instance(instance)["deleted_object_ids"], [removed])

    def test_late_confirmation_keeps_older_deletes(self):
        """O programa fechou antes de confirmar e o utilizador apagou um objeto que já lá estava."""
        instance = self.place()
        text = self.find("text")
        self.publish(samples.sheet("\n".join([samples.HATCH, samples.WALL.replace("300 250 l 100 250", "300 270 l 100 270"),
                                              samples.label("Cozinha")])))
        self.document.apply(self.make())
        objects = self.document.instances[instance]["objects"]
        objects[:] = [o for o in objects if o["source_object_id"] != text]
        planning.confirm_plan(self.project, self.document.state(), late=True)
        self.assertEqual([o for i in self.make()["instances"] for o in i["operations"]], [])
        self.assertEqual(self.project.instance(instance)["deleted_object_ids"], [text])

    def test_order_survives_an_undone_sync(self):
        instance = self.place(samples.sheet("\n".join([samples.HATCH, samples.WALL, samples.label("Cozinha")])))
        before = copy.deepcopy(self.document.instances)
        self.publish(samples.sheet("\n".join([samples.label("Cozinha"), samples.HATCH, samples.WALL])))
        self.assertIsNotNone(self.sync()["instances"][0]["order"])
        wanted = self.document.ids(instance)
        self.document.instances = before  # anulado, ou fechado sem guardar
        planning.confirm_plan(self.project, self.document.state(), late=True)
        self.sync()
        self.assertEqual(self.document.ids(instance), wanted)

    def test_undone_delete_is_done_again(self):
        instance = self.place()
        before = copy.deepcopy(self.document.instances)
        self.publish(samples.sheet("\n".join([samples.HATCH, samples.WALL])))
        self.sync()
        wanted = self.document.ids(instance)
        self.assertLess(len(wanted), len(before[instance]["objects"]))
        self.document.instances = before  # Ctrl+Z traz de volta o que saiu no Archicad
        planning.confirm_plan(self.project, self.document.state(), late=True)
        self.assertEqual(self.sync()["warnings"], [])
        self.assertEqual(self.document.ids(instance), wanted)

    def test_object_from_another_sheet_is_left_alone(self):
        instance = self.place()
        self.document.instances[instance]["objects"].insert(1, {
            "source_object_id": "obj-de-outra-folha", "applied_hash": "x", "changed": {"fill": "x"}})
        self.publish(samples.plan("Sala"))
        plan = self.sync()
        self.assertEqual({o["op"] for o in plan["instances"][0]["operations"]}, {"update"})
        self.assertTrue(any("outra folha" in w for w in plan["warnings"]))
        self.assertEqual(self.make()["instances"], [])
        self.assertIn("obj-de-outra-folha", self.document.ids(instance))

    def test_layer_switched_off_and_on_keeps_local_work(self):
        for synchronise in (False, True):
            with self.subTest(synchronise=synchronise):
                self.setUp()
                instance = self.place()
                text = self.find("text")
                objects = self.document.instances[instance]["objects"]
                objects[:] = [o for o in objects if o["source_object_id"] != text]
                self.sync()
                self.publish(samples.sheet("\n".join([samples.HATCH, samples.WALL])))
                if synchronise:
                    self.sync()
                self.publish(samples.plan())
                self.sync()
                self.assertNotIn(text, self.document.ids(instance))
                self.assertEqual(self.find("text"), text)

    def test_conflict_disappears_when_the_source_goes_back(self):
        instance = self.place()
        text = self.find("text")
        self.document.object(instance, text)["changed"]["text.content"] = "O meu"
        self.sync()
        self.publish(samples.plan("Outro"))
        self.assertTrue(self.make()["conflicts"])
        self.publish(samples.plan())
        self.assertFalse(self.make()["conflicts"])
        self.assertEqual([o["override_status"] for o in self.project.overrides(instance)], ["active"])

    def test_sheet_pasted_from_another_document_needs_its_own_id(self):
        instance = self.place()
        state = self.document.state()
        state["document"].update(persistent_uuid="outro", path="C:\\Obra\\outro.af")
        with self.assertRaises(GraphicSyncError) as caught:
            planning.make_plan(self.project, state)
        self.assertEqual((caught.exception.code, caught.exception.details), ("instance_elsewhere", {"instances": [instance]}))

    def test_every_sheet_of_another_document_is_asked_at_once(self):
        first = self.place()
        plan = self.sync(place=[LAYOUT])
        state = self.document.state()
        state["document"].update(persistent_uuid="outro", path="C:\\Obra\\outro.af")
        with self.assertRaises(GraphicSyncError) as caught:
            planning.make_plan(self.project, state)
        self.assertEqual(set(caught.exception.details["instances"]), {first, plan["instances"][-1]["destination_instance_id"]})

    def test_confirmation_after_going_back_to_an_older_copy(self):
        self.publish(samples.plan())
        before = self.project.manifest_path.read_bytes()
        self.document.apply(self.make(place=[LAYOUT]))
        self.project.manifest_path.write_bytes(before)  # ainda sem o documento
        self.assertEqual(len(planning.confirm_plan(self.project, self.document.state())), 1)
        self.assertEqual(self.make()["instances"], [])

    def test_clock_going_back_keeps_what_the_copies_need(self):
        self.publish(samples.plan("Um"))
        for path in (self.root / ".graphicsync" / "backups").glob("manifest-*"):
            os.utime(path, (4e9, 4e9))
        self.publish(samples.plan("Dois"))
        self.publish(samples.plan("Três"))
        self.project.restore_backup()
        self.assertTrue(self.project.objects(LAYOUT))

    def test_sheet_removed_on_purpose_is_told_once(self):
        self.place()
        self.document.instances.clear()
        self.assertTrue(any("já não está no documento" in w for w in self.make()["warnings"]))
        self.assertEqual(self.make()["warnings"], [])

    def test_plan_has_the_size_of_the_sheet(self):
        self.place()
        self.publish(samples.plan("Sala"))
        page = self.make()["instances"][0]["page"]
        self.assertAlmostEqual(page["width_mm"], 297, delta=0.5)

    def test_job_of_another_folder_is_refused(self):
        other = self.root.parent / "Outro"
        (other / ".staging" / "x").mkdir(parents=True)
        path = self.job({LAYOUT: samples.plan()}, project_directory=str(other), staging_directory=str(other / ".staging" / "x"))
        self.assertCode("path_unsafe", process_job, path)

    def test_ambiguous_objects_before_the_first_placement(self):
        def labels(*places):
            return samples.sheet("\n".join(samples.label("P1", x, y) for x, y in places))
        self.publish(labels((100, 100), (300, 300)))
        self.publish(labels((200, 200)))
        self.assertEqual([o["status"] for o in self.project.objects(LAYOUT) if o["status"] != "removed"], ["new"])

    def test_incomplete_apply_is_refused(self):
        self.publish(samples.plan())
        plan = self.make(place=[LAYOUT])
        self.document.apply(plan)
        next(iter(self.document.instances.values()))["objects"].pop()
        self.assertCode("apply_incomplete", planning.confirm_plan, self.project, self.document.state())
        self.assertEqual(self.project.manifest["instances"], [])

    def test_bad_state_is_refused(self):
        self.publish(samples.plan())
        for state in ({}, {"state_version": "1"}, {"state_version": "1", "document": {"persistent_uuid": "x"},
                                                   "instances": [{"objects": []}]}):
            self.assertCode("state_invalid", planning.make_plan, self.project, state)

    def test_ambiguous_objects_wait_for_the_user(self):
        def labels(*places):
            return samples.sheet("\n".join(samples.label("P1", x, y) for x, y in places))
        self.place(labels((100, 100), (300, 300)))
        self.publish(labels((200, 200)))
        pending = [o for o in self.project.objects(LAYOUT) if o["status"] == "unresolved"]
        self.assertEqual(len(pending), 2)
        before = set(self.document.ids(next(iter(self.document.instances))))
        self.sync()
        self.assertTrue({o["source_object_id"] for o in pending} <= before)
        accept_ambiguous(self.project, LAYOUT)
        self.sync()
        self.assertEqual([o for o in self.project.objects(LAYOUT) if o["status"] == "unresolved"], [])


class ExchangeTests(SyncCase):
    def request(self, request_id="r1", **values):
        write_json(self.root / "affinity" / "request.json",
                   {"request_id": request_id, "state": self.document.state(), **values})
        return answer_request(self.root)

    def test_whole_cycle_through_files(self):
        path = self.job({LAYOUT: samples.plan()})
        self.assertEqual(pending_jobs(self.root), [path])
        run_job(path)
        self.assertFalse(path.parent.exists())
        layouts = json.loads((self.root / "affinity" / "layouts.json").read_text(encoding="utf-8"))["layouts"]
        self.assertEqual(layouts, [{"guid": LAYOUT, "id": "A.01", "name": "Planta",
                                    "width_mm": 297.0, "height_mm": 210.0}])
        plan = self.request(action="plan", place=[LAYOUT])["plan"]
        self.document.apply(plan)
        reply = self.request("r2", action="confirm")
        self.assertEqual(reply["confirmed"], list(self.document.instances))
        self.assertIsNone(answer_request(self.root), "o mesmo pedido não se responde duas vezes")
        self.assertEqual(self.request("r3", action="plan")["plan"]["instances"], [])

    def test_preview_shows_the_plan_without_changing_anything(self):
        instance_id = self.place(samples.plan("Cozinha"))
        self.assertEqual(self.request("p0", action="preview"), {"request_id": "p0", "previews": [], "warnings": []})
        self.publish(samples.plan("Sala"))
        before = self.document.state()
        reply = self.request("p1", action="preview")
        (preview,) = reply["previews"]
        self.assertEqual(preview["summary"], "1 alterados")
        self.assertEqual((self.root / preview["file"]).read_bytes()[:4], b"\x89PNG")
        self.assertEqual(self.document.state(), before)
        self.assertEqual(len(self.request("p2", action="plan")["plan"]["instances"][0]["operations"]), 1)

        # O comando `run` tem de saber descrever qualquer resposta.
        for number, action in enumerate(("preview", "plan", "confirm", "outra")):
            write_json(self.root / "affinity" / "request.json",
                       {"request_id": f"run{number}", "action": action, "state": self.document.state()})
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["run", str(self.root), "--once"]), int(action == "outra"))
            self.assertIn("Affinity: ", out.getvalue())

        # Um conflito também se vê, mesmo sem nada para aplicar.
        self.document.object(instance_id, self.find("text"))["changed"]["text.content"] = "Living"
        (preview,) = self.request("p3", action="preview")["previews"]
        self.assertEqual(preview["summary"], "1 conflitos")

    def test_lost_confirmation_is_recovered(self):
        self.publish(samples.plan())
        self.document.apply(self.request(action="plan", place=[LAYOUT])["plan"])
        self.assertEqual(self.request("r2", action="plan")["plan"]["instances"], [])
        self.assertEqual(len(self.project.manifest["instances"]), 1)

    def test_document_is_backed_up_before_changes(self):
        self.publish(samples.plan())
        document = self.root.parent / "prancha.af"
        document.write_bytes(b"conteudo")
        self.document.path = str(document)
        self.assertEqual(self.request(action="plan", place=[LAYOUT])["plan"]["warnings"], [])
        (copy_,) = (self.root / ".graphicsync" / "backups" / "affinity").iterdir()
        self.assertEqual(copy_.read_bytes(), b"conteudo")

    def test_bad_requests_get_an_answer(self):
        self.publish(samples.plan())
        self.assertEqual(self.request("a", action="apagar")["error"]["code"], "request_invalid")
        self.assertEqual(self.request("b", action="plan", place="x")["error"]["code"], "request_invalid")
        self.assertEqual(self.request("c", action="plan", place=["nada"])["error"]["code"], "layout_unknown")

    def test_lost_confirmation_does_not_block_later_updates(self):
        """Até à 0.8.0 estes objetos ficavam para sempre sem atualizar."""
        self.publish(samples.plan("Cozinha"))
        self.document.apply(self.request(action="plan", place=[LAYOUT])["plan"])  # confirmação perdida
        self.publish(samples.plan("Sala"))
        plans = self.root / ".graphicsync" / "plans"
        revisions = next((self.root / ".graphicsync" / "objects").glob("*.json"))
        for case in ("0.9", "projeto feito na 0.8.0"):
            with self.subTest(case):
                plan = self.request(case, action="plan")["plan"]
                (operation,) = plan["instances"][0]["operations"]
                self.assertEqual((operation["op"], operation["set"]), ("update", {"text.content": "Sala"}))
            for path in plans.glob("*.refs"):
                path.unlink()
            current = {o["source_hash"] for o in self.project.objects(LAYOUT)}
            kept = {k: v for k, v in json.loads(revisions.read_text(encoding="utf-8")).items() if k in current}
            write_json(revisions, kept)

    def test_backup_names_never_repeat(self):
        folder = self.root / "copias"
        folder.mkdir(parents=True)
        frozen = datetime(2026, 12, 24, 1, 2, 3, 4, tzinfo=timezone.utc)
        with mock.patch("graphicsync.store.datetime", wraps=datetime) as clock:
            clock.now.return_value = frozen
            for i in range(20):
                backup_path(folder, "manifest", ".json").write_text(str(i))
            clock.now.return_value = frozen - timedelta(hours=1)  # acerto do relógio para trás
            backup_path(folder, "manifest", ".json").write_text("20")
        self.assertEqual([int(p.read_text()) for p in sorted(folder.iterdir())], list(range(21)))

    def test_busy_file_is_retried(self):
        real, calls = os.replace, []

        def busy(source, target):
            calls.append(target)
            if len(calls) < 3:
                raise PermissionError(13, "ocupado")
            real(source, target)
        with mock.patch("graphicsync.store.os.replace", busy), mock.patch("graphicsync.store.time.sleep"):
            write_json(self.root / "x.json", {"a": 1})
        self.assertEqual((len(calls), json.loads((self.root / "x.json").read_text())), (3, {"a": 1}))

    def test_failed_job_is_kept_and_not_repeated(self):
        path = self.job({LAYOUT: b"lixo"})
        self.assertEqual(run_job(path)["status"], "failed")
        self.assertTrue(path.exists())
        self.assertEqual(pending_jobs(self.root), [])

    def test_import_without_addon(self):
        pdf = self.root.parent / "Planta piso 1.pdf"
        pdf.write_bytes(samples.plan())
        self.assertEqual(len(import_pdf(self.root, pdf)["changed_layouts"]), 1)
        pdf.write_bytes(samples.plan("Sala"))
        self.assertEqual(len(import_pdf(self.root, pdf)["changed_layouts"]), 1)
        self.assertEqual(len(self.project.manifest["layouts"]), 1)
        import_pdf(self.root, pdf, "Outra")
        self.assertEqual(len(self.project.manifest["layouts"]), 2)

    def test_command_line(self):
        pdf = self.root.parent / "Planta.pdf"
        pdf.write_bytes(samples.plan())
        root = str(self.root)
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(main(["import", root, str(pdf)]), 0)
            self.assertEqual(main(["run", root, "--once"]), 0)
            self.assertEqual(main(["status", root]), 0)
            self.assertEqual(main(["validate", str(self.root / "graphicsync.manifest.json")]), 0)
            self.assertEqual(main(["compare", str(pdf), str(pdf)]), 0)
            self.assertEqual(main(["detach", root, "nada"]), 2)
            self.assertEqual(main(["rollback", str(self.root.parent)]), 2)
    def test_json_answers(self):
        def ask(*arguments):
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                code = main([*map(str, arguments), "--json"])
            return code, json.loads(out.getvalue())

        old, new = self.root.parent / "a.pdf", self.root.parent / "b.pdf"
        old.write_bytes(samples.plan("Cozinha"))
        new.write_bytes(samples.plan("Sala"))
        image = self.root.parent / "diferenças.png"
        code, answer = ask("compare", old, new, "--image", image)
        self.assertEqual((code, answer["counts"]["changed"]), (0, 1))
        self.assertEqual((answer["objects"][0]["previous_text"], answer["objects"][0]["text"]), ("Cozinha", "Sala"))
        self.assertEqual(image.read_bytes()[:4], b"\x89PNG")
        self.assertEqual(ask("compare", old, new, "--image", "x.jpg")[1]["error"]["code"], "image_format")

        instance_id = self.place(samples.plan("Cozinha"))
        self.publish(samples.plan("Sala"))
        code, answer = ask("changes", self.root, "--images", self.root.parent / "imagens")
        (row,) = answer["instances"]
        self.assertEqual((row["id"], row["counts"]["changed"], row["objects"][0]["properties"]), (instance_id, 1, ["text"]))
        self.assertTrue(Path(row["image"]).is_file())
        code, answer = ask("status", self.root)
        self.assertFalse(answer["layouts"][0]["instances"][0]["up_to_date"])
        self.assertEqual(ask("detach", self.root, "nada"), (2, {"error": {
            "code": "instance_unknown", "message": "Instância desconhecida: nada"}}))

    def test_command_line_text(self):
        pdf = self.root.parent / "Planta.pdf"
        pdf.write_bytes(samples.plan())
        root = str(self.root)
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            main(["import", root, str(pdf)])
            main(["status", root])
            main(["changes", root])
            main(["detach", root, "nada"])
        self.assertIn("Ainda não há Layouts colocados", out.getvalue())
        self.assertIn("4 objetos", out.getvalue())
        self.assertIn("Instância desconhecida", err.getvalue())


if __name__ == "__main__":
    unittest.main()
