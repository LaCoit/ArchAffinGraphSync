"""O serviço da janela: PDFs vigiados, uma pasta de trabalho e estado em palavras."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from graphicsync.jobs import PROTOCOL
from graphicsync import GraphicSyncError, archicad
from graphicsync.service import Pulse, Service
from graphicsync.exchange import import_pdf
from graphicsync.sources import Sources
from graphicsync.store import Project, write_json
from tests import samples
from tests.test_sync import FakeDocument


class ServiceCase(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.home)
        patcher = mock.patch("graphicsync.sources.SETTLE_SECONDS", 0.01)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.obra = self.home / "Obra Nova"
        self.obra.mkdir()
        self.pdf = self.obra / "Planta.pdf"
        self.messages, self.document, self.count = [], FakeDocument(), 0
        self.service = self.start()

    def start(self):
        return Service(self.home / "GraphicSync", self.messages.append)

    def export(self, text, pdf=None):
        (pdf or self.pdf).write_bytes(samples.plan(text))

    def catalogue(self):
        return json.loads((self.home / "GraphicSync" / "folhas.json").read_text(encoding="utf-8"))["projects"]

    @property
    def root(self):
        return Path(self.catalogue()[0]["folder"])

    def ask(self, **values):
        """O que o script do Affinity faz: um pedido e a resposta."""
        self.count += 1
        write_json(self.root / "affinity" / "request.json",
                   {"request_id": str(self.count), "state": self.document.state(), **values})
        self.service.step()
        return json.loads((self.root / "affinity" / "reply.json").read_text(encoding="utf-8"))

    def synchronise(self, **values):
        plan = self.ask(action="plan", **values)["plan"]
        self.document.apply(plan)
        self.ask(action="confirm")
        return plan

    def place(self, text="Cozinha"):
        self.export(text)
        self.service.add_pdf(self.pdf)
        self.synchronise(place=[self.catalogue()[0]["layouts"][0]["guid"]])
        self.first = self.document.state()["instances"]

    def state(self):
        return [row["state"] for row in self.service.sheets()]


class TroubleTests(ServiceCase):
    """Um ficheiro estragado ou ocupado num projeto não pode parar os outros nem perder nada."""

    def second(self):
        folder = self.home / "Outra"
        folder.mkdir()
        self.export("Quarto", folder / "Corte.pdf")
        self.service.add_pdf(folder / "Corte.pdf")
        return next(Path(p["folder"]) for p in self.catalogue() if Path(p["folder"]) != self.root)

    def test_broken_manifest_is_shown_and_can_be_repaired(self):
        self.place("Cozinha")
        other = self.second()
        (self.root / "graphicsync.manifest.json").write_text("{", encoding="utf-8")
        self.service = self.start()
        self.service.step()
        rows = {r["root"]: r for r in self.service.sheets()}
        self.assertEqual(rows[self.root]["state"], "Erro ao ler o projeto")
        self.assertEqual(rows[other]["state"], "Pronta a colocar no Affinity")
        self.assertEqual(len(self.catalogue()[0]["layouts"]), 1)  # a lista do script mantém-se
        self.service.resolve(rows[self.root]["conflicts"][0], "source")
        self.assertNotIn("Erro ao ler o projeto", self.state())

    def test_broken_list_is_rebuilt(self):
        self.place("Cozinha")
        for text in ("", "{}", '{"projects": [1]}'):
            (self.home / "GraphicSync" / "folhas.json").write_text(text, encoding="utf-8")
            self.service = self.start()
            self.assertEqual(self.state(), ["Em dia"])

    def test_unexpected_error_does_not_stop_the_others(self):
        self.place("Cozinha")
        other = self.second()
        write_json(other / ".graphicsync" / "sources.json", {"sources": [1]})
        self.service.roots.reverse()
        for _ in range(3):
            self.assertIn("plan", self.ask(action="plan"))
        self.assertEqual(sum("Erro inesperado" in m for m in self.messages if "pasta PDF" not in m), 3 - 1)

    def test_busy_accepted_pdf_is_tried_again(self):
        from graphicsync import jobs
        self.place("Cozinha")
        self.export("Sala")
        real, busy = jobs.write_atomic, [True]

        def write(path, data):
            if busy[0] and path.suffix == ".pdf":
                raise PermissionError("ocupado")
            real(path, data)
        with mock.patch("graphicsync.jobs.write_atomic", write), mock.patch("graphicsync.service.RETRY_SECONDS", 0):
            reply = self.ask(action="plan")
            self.assertTrue(any("ocupado" in w for w in reply["plan"]["warnings"]), reply)
            self.assertNotIn("  Sem alterações.", self.messages)
            busy[0] = False
            self.service.step()
            self.service.step()
        self.assertEqual(self.state(), ["Há alterações: atualizar no Affinity"])

    def test_busy_job_stays_pending(self):
        self.place("Cozinha")
        staging = self.root / ".staging" / "j"
        staging.mkdir(parents=True)
        (staging / "job.json").write_text("{}", encoding="utf-8")
        with mock.patch("graphicsync.exchange.process_job", side_effect=GraphicSyncError("file_unreadable", "ocupado")):
            self.service.step()
        self.assertFalse((staging / "job.failed.json").exists())

    def test_waiting_publication_is_told_once_and_read_later(self):
        self.place("Cozinha")
        manifest = self.root / "graphicsync.manifest.json"
        good = manifest.read_bytes()
        root = self.root
        staging = root / ".staging" / "j"
        staging.mkdir(parents=True)
        (staging / "layout.pdf").write_bytes(samples.plan("Sala"))
        layout = json.loads(good)["layouts"][0]
        write_json(staging / "job.json", {
            "protocol_version": PROTOCOL, "command": "process_published_layouts", "job_id": "j",
            "project_id": json.loads(good)["project_id"], "archicad_version": "30", "project_directory": str(root),
            "staging_directory": str(staging), "published_layouts": [{
                **{k: layout[k] for k in ("source_layout_guid", "source_layout_name", "source_layout_id", "page_width_mm", "page_height_mm")},
                "output_file": "layout.pdf"}]})
        manifest.write_text("{", encoding="utf-8")
        with mock.patch("graphicsync.service.RETRY_SECONDS", 0):
            for _ in range(4):
                self.service.step()
            self.assertEqual(sum("fica à espera" in m for m in self.messages), 1, self.messages)
            self.assertFalse((staging / "job.failed.json").exists())
            manifest.write_bytes(good)
            self.service.step()
        self.assertFalse(staging.exists())
        self.assertEqual(self.state(), ["Há alterações: atualizar no Affinity"])

    def test_broken_pdf_list_is_rebuilt(self):
        self.place("Cozinha")
        (self.root / ".graphicsync" / "sources.json").write_text("{", encoding="utf-8")
        self.service = self.start()
        self.assertEqual(self.state(), ["Em dia"])
        self.assertEqual(sum("estragada" in m for m in self.messages), 1)

    def test_busy_pdf_is_told_once(self):
        self.place("Cozinha")
        self.export("Sala")
        with mock.patch("graphicsync.service.RETRY_SECONDS", 0):
            with mock.patch("graphicsync.exchange.process_job", side_effect=GraphicSyncError("file_error", "disco cheio")):
                for _ in range(6):
                    self.service.step()
            self.assertEqual(sum("disco cheio" in m for m in self.messages), 1, self.messages)
            self.assertEqual(sum("a ler..." in m for m in self.messages), 1)
            self.service.step()
        self.assertEqual(self.state(), ["Há alterações: atualizar no Affinity"])

    def test_missing_objects_go_back_to_a_complete_copy(self):
        self.place("Cozinha")
        self.export("Sala")
        self.synchronise()
        folder = self.root / ".graphicsync" / "layouts"
        newest = json.loads((self.root / "graphicsync.manifest.json").read_text(encoding="utf-8"))["layouts"][0]["objects_file"]
        (folder / newest).write_text("{", encoding="utf-8")
        self.export("Quarto")
        self.ask(action="plan")
        self.assertEqual(self.state(), ["Erro ao ler o projeto"])
        self.service.resolve(self.service.sheets()[0]["conflicts"][0], "source")
        self.assertNotIn("Erro ao ler o projeto", self.state())
        self.synchronise()
        self.assertEqual(self.state(), ["Em dia"])

    def test_conflict_in_an_unsaved_document_is_shown(self):
        self.place("Cozinha")
        self.document = FakeDocument()
        self.document.path = None
        guid = self.catalogue()[0]["layouts"][0]["guid"]
        plain = self.document.state
        self.document.state = lambda: {**plain(), "document": {**plain()["document"], "persistent_uuid": "novo"}}
        self.synchronise(place=[guid])
        (instance, row), = self.document.instances.items()
        text = next(o for o in row["objects"] if o["source_object_id"] == self.text_id())
        text["changed"]["text.content"] = "O meu"
        self.export("Sala")
        self.ask(action="plan")
        self.assertTrue(self.service.sheets()[0]["conflicts"])

    def text_id(self):
        from graphicsync.store import Project
        project = Project(self.root).load()
        guid = project.manifest["layouts"][0]["source_layout_guid"]
        return next(o["source_object_id"] for o in project.objects(guid) if o["object_type"] == "text")

    def test_forgotten_test_document_does_not_count(self):
        self.place("Cozinha")
        self.document = FakeDocument()
        self.document.path = None
        state = self.document.state()
        state["document"]["persistent_uuid"] = "teste"
        self.document.state = lambda: state
        guid = self.catalogue()[0]["layouts"][0]["guid"]
        plan = self.ask(action="plan", place=[guid])["plan"]
        FakeDocument.apply(self.document, plan)
        state["instances"] = list(self.document.instances.values())
        self.ask(action="confirm")
        self.document = FakeDocument()
        self.document.instances = {i["destination_instance_id"]: i for i in self.first}
        self.export("Sala")
        self.synchronise()
        self.assertEqual(self.state(), ["Em dia"])

    def test_names_windows_refuses(self):
        self.assertEqual(self.service.new_project("CON").name, "Projeto CON")

    def test_pdf_folder_behind_a_link(self):
        link = self.home / "atalho"
        link.symlink_to(self.home / "GraphicSync", target_is_directory=True)
        service = Service(link, self.messages.append)
        root = service.new_project("Casa")
        self.export("Cozinha", root / "PDF" / "Planta.pdf")
        for _ in range(4):
            service.step()
        self.assertEqual(service.roots, [root])
        self.assertEqual([r["name"] for r in service.sheets()], ["Planta"])


class NamesTests(ServiceCase):
    def test_add_on_sheet_survives_the_pdf_with_the_same_name(self):
        from tests.test_sync import SyncCase
        self.place("Cozinha")
        helper = SyncCase()
        helper.root, helper.jobs = self.root, 0
        helper.job({"F0000000-0000-0000-0000-000000000001": samples.plan("Do Archicad")},
                   project_id=Project(self.root).load().manifest["project_id"])
        self.service.step()
        self.assertEqual(len(self.state()), 2)
        self.service.forget(self.root, "Planta")
        self.assertEqual([r["pdf"] for r in self.service.sheets()], ["publicado pelo Add-On"])
        self.assertEqual(len(self.catalogue()[0]["layouts"]), 1)


class ServiceTests(ServiceCase):
    def test_export_again_and_synchronise_is_enough(self):
        """O caminho que falhava: exportar por cima e sincronizar, sem voltar a entregar o PDF."""
        self.place("Cozinha")
        self.assertEqual(self.state(), ["Em dia"])
        self.export("Sala de jantar")
        (operation,) = self.synchronise()["instances"][0]["operations"]
        self.assertEqual(operation["set"], {"text.content": "Sala de jantar"})
        self.assertEqual(self.state(), ["Em dia"])

    def test_new_export_is_read_in_the_background(self):
        self.place("Cozinha")
        self.export("Sala de jantar")
        self.service.step()
        self.assertEqual(self.state(), ["Em dia"], "à primeira volta ainda pode estar a ser escrito")
        self.service.step()
        self.assertEqual(self.state(), ["Há alterações: atualizar no Affinity"])

    def test_catalogue_has_what_the_script_needs(self):
        self.export("Cozinha")
        self.service.add_pdf(self.pdf)
        (layout,) = self.catalogue()[0]["layouts"]
        self.assertEqual((layout["name"], layout["width_mm"], layout["height_mm"]), ("Planta", 297.0, 210.0))
        self.assertEqual(self.root.parent, self.home / "GraphicSync")
        self.assertEqual(self.state(), ["Pronta a colocar no Affinity"])
        other = self.obra / "Corte.pdf"
        self.export("Corte", other)
        self.service.add_pdf(other)
        self.assertEqual([len(p["layouts"]) for p in self.catalogue()], [2], "a mesma pasta é o mesmo projeto")

    def test_half_written_pdf_is_retried_when_it_is_complete(self):
        self.place("Cozinha")
        self.pdf.write_bytes(samples.plan("Sala")[:300])
        plan = self.ask(action="plan")["plan"]
        self.assertEqual(plan["instances"], [])
        self.assertIn("foi usada a versão anterior", plan["warnings"][0])
        self.assertIn("Erro no PDF", self.state()[0])
        self.assertIn("foi usada a versão anterior", self.ask(action="plan")["plan"]["warnings"][0])
        self.export("Sala")
        self.assertEqual(len(self.synchronise()["instances"]), 1)
        self.assertEqual(self.state(), ["Em dia"])

    def test_missing_pdf_and_replacement(self):
        self.place("Cozinha")
        self.pdf.unlink()
        self.assertEqual(self.state(), ["PDF não encontrado"])
        self.assertIn("já não está", self.ask(action="plan")["plan"]["warnings"][0])
        other = self.obra / "Planta rev B.pdf"
        self.export("Sala", other)
        self.service.replace_pdf(self.root, "Planta", other)
        self.assertEqual(len(self.synchronise()["instances"][0]["operations"]), 1)
        self.assertEqual(len(self.catalogue()[0]["layouts"]), 1, "continua a ser a mesma folha")

    def decide(self, keep):
        self.place("Cozinha")
        text = next(o["source_object_id"] for o in Project(self.root).load().objects(self.catalogue()[0]["layouts"][0]["guid"])
                    if o["object_type"] == "text")
        self.document.object(next(iter(self.document.instances)), text)["changed"]["text.content"] = "Meu"
        self.export("Sala")
        self.assertEqual(len(self.ask(action="plan")["plan"]["conflicts"]), 1)
        self.assertEqual(self.state(), ["1 decisão(ões) por tomar"])
        (conflict,) = self.service.sheets()[0]["conflicts"]
        self.assertEqual((conflict["name"], conflict["what"]), ('Texto "Sala"', ["o texto"]))
        self.service.resolve(conflict, keep)
        plan = self.synchronise()
        self.assertEqual((plan["conflicts"], self.state()), ([], ["Em dia"]))
        return plan["instances"][0]["operations"][0]["set"]

    def test_conflict_keeps_the_local_version(self):
        self.assertEqual(self.decide("local"), {})

    def test_conflict_takes_the_archicad_version(self):
        self.assertEqual(self.decide("source"), {"text.content": "Sala"})

    def test_similar_objects_are_decided_in_the_window(self):
        self.place()
        project = Project(self.root).load()
        project.objects(project.manifest["layouts"][0]["source_layout_guid"])[0]["status"] = "unresolved"
        project.save()
        (choice,) = self.service.sheets()[0]["conflicts"]
        self.assertIn("1 objetos muito parecidos", choice["name"])
        self.service.resolve(choice, "source")
        self.assertEqual(self.service.sheets()[0]["conflicts"], [])
        self.assertEqual(self.synchronise()["conflicts"], [])

    def test_forgotten_sheet_stays_out_after_restart(self):
        self.place()
        self.service.forget(self.root, "Planta")
        self.service = self.start()
        self.assertEqual((self.state(), self.catalogue()[0]["layouts"]), ([], []))
        self.service.add_pdf(self.pdf)
        self.assertEqual(self.state(), ["Em dia"])

    def test_project_made_with_the_old_version_is_watched(self):
        self.export("Cozinha")
        old = self.obra / "GraphicSync"
        import_pdf(old, self.pdf)
        (old / ".graphicsync" / "sources.json").unlink()
        self.service.add_pdf(self.pdf)
        self.assertEqual(self.root, old, "o documento já colocado continua ligado")
        (old / ".graphicsync" / "sources.json").unlink()
        self.service = self.start()
        self.assertEqual([r["path"] for r in Sources(old).watched()], [str(self.pdf)])

    def test_new_project_collects_what_is_exported_to_its_pdf_folder(self):
        root = self.service.new_project("Casa: do Zé?")
        self.assertEqual((root.name, {p.name for p in root.iterdir()}), ("Casa do Zé", {"PDF", "Ficheiros Affinity"}))
        self.export("Cozinha", root / "PDF" / "Planta.pdf")
        (root / "PDF" / "Estragado.pdf").write_bytes(b"nada")
        for _ in range(4):
            self.service.step()
        self.assertEqual(self.state(), ["Pronta a colocar no Affinity"])
        self.assertEqual(sum("Estragado" in m for m in self.messages), 1 + sum("A ler Estragado" in m for m in self.messages))
        self.service.forget(root, "Planta")
        self.service.step()
        self.service.step()
        self.assertEqual(self.state(), [])
        self.assertEqual(self.service.new_project("Casa do Zé").name, "Casa do Zé (2)")

    def test_projects_have_readable_folders_and_do_not_mix(self):
        self.export("Cozinha")
        self.service.add_pdf(self.pdf)
        other = self.home / "Porto" / "Obra Nova" / "Planta.pdf"
        other.parent.mkdir(parents=True)
        self.export("Sala", other)
        self.service.add_pdf(other)
        self.service.add_pdf(self.pdf)
        self.assertEqual([Path(p["folder"]).name for p in self.catalogue()], ["Obra Nova", "Obra Nova (2)"])

    def test_project_folder_of_the_addon(self):
        folder = self.home / "Outra" / "GraphicSync"
        (folder / ".staging").mkdir(parents=True)
        self.service.add(folder)
        self.assertEqual((self.root, self.state()), (folder, []))
        with self.assertRaises(GraphicSyncError):
            self.service.add(self.obra)

    def test_wrong_files_are_explained(self):
        with self.assertRaises(GraphicSyncError):
            self.service.add_pdf(self.obra / "Planta.dwg")
        self.pdf.write_bytes(b"lixo")
        with self.assertRaises(GraphicSyncError):
            self.service.add_pdf(self.pdf)
        self.assertEqual(self.catalogue(), [])

    def test_pulse_says_the_engine_is_alive(self):
        self.place()
        beat = self.root / "affinity" / "motor.json"
        with Pulse(self.service.present):
            self.assertGreater(json.loads(beat.read_text())["time_ms"], 1_700_000_000_000)
        self.assertFalse(beat.exists())



class OpenProjectTests(ServiceCase):
    """Só o projeto aberto no Archicad, e retomar noutro dia."""

    def project(self, name, pln):
        root = self.service.new_project(name)
        (root / "addon-project-id.txt").write_text(f"graphicsync-project 1\nID\n{pln}\n", encoding="utf-8")
        return root

    def opened(self, *plns):
        apps = [{"pid": i, "program": "x", "project": p} for i, p in enumerate(plns)]
        with mock.patch("graphicsync.archicad.running", return_value=apps):
            self.service.looked = 0.0
            self.service.step()
        data = json.loads((self.home / "GraphicSync" / "folhas.json").read_text(encoding="utf-8"))
        return [p["name"] for p in data["projects"] if p["current"]], data["filtered"], data["waiting"]

    def test_only_the_open_project_is_offered_and_remembered(self):
        casa = self.project("Casa", "C:\\Obras\\Casa.pln")
        escola = self.project("Escola", "C:\\Obras\\Escola.pln")
        self.assertEqual(self.opened(), ([], False, []), "sem Archicad nem histórico, veem-se todos")
        self.assertEqual(self.opened("c:/obras/CASA.pln"), (["Casa"], True, []))
        self.assertEqual((self.service.shown(casa), self.service.shown(escola)), (True, False))
        self.assertEqual(self.opened(), (["Casa"], True, []), "com o Archicad fechado, fica o último")
        self.service = self.start()  # no dia seguinte
        self.assertEqual(self.service.current, [casa])
        self.assertEqual(self.opened("C:/Obras/Casa.pln", "C:/Obras/Escola.pln"), (["Casa", "Escola"], True, []))
        self.assertEqual(self.opened("C:/Obras/Nova.pln"), ([], True, ["Nova"]), "um projeto sem folhas não mostra as dos outros")
        self.assertFalse(self.service.shown(casa))

    def test_old_projects_beside_the_pln(self):
        root = self.home / "Obra Antiga" / "GraphicSync"
        root.mkdir(parents=True)
        (root / "addon-project-id.txt").write_text("graphicsync-project 1\nID\nMoradia.pln\n", encoding="utf-8")
        self.assertTrue(archicad.belongs(root, self.home / "Obra Antiga" / "Moradia.pln"))
        self.assertFalse(archicad.belongs(root, self.home / "Outra" / "Moradia.pln"))
        self.assertFalse(archicad.belongs(self.home, self.home / "Obra Antiga" / "Moradia.pln"))

    def test_everything_is_still_there_another_day(self):
        self.export("Cozinha")
        self.service.add(self.pdf)
        place = self.catalogue()[0]["layouts"][0]["guid"]
        self.assertEqual(self.service.summary()[0], "Obra Nova: 1 folha(s); 1 por colocar.")
        self.ask(action="plan", place=[place], state=self.document.state())
        self.service.step()
        reply = json.loads((self.root / "affinity" / "reply.json").read_text(encoding="utf-8"))
        self.document.apply(reply["plan"])
        self.ask(action="confirm", state=self.document.state())
        self.service.step()
        self.export("Sala de jantar")  # exportado com o programa fechado
        self.service = self.start()
        for _ in range(3):
            self.service.step()
        (line,) = self.service.summary()
        self.assertIn("1 por atualizar no Affinity", line)
        self.assertIn("Último passo", line)


class DeleteProjectTests(ServiceCase):
    def bin(self, folder):
        folder.rename(self.home / f"reciclagem {folder.name}")

    def test_only_that_project_goes_and_the_archicad_pdf_stays(self):
        self.export("Cozinha")
        self.service.add(self.pdf)
        root, other = self.root, self.service.new_project("Outra")
        (root / "Ficheiros Affinity" / "Pranchas.af").write_bytes(b"trabalho")
        self.assertEqual([(p["name"], p["sheets"], p["documents"]) for p in self.service.projects()],
                         [("Obra Nova", 1, ["Pranchas.af"]), ("Outra", 0, [])])
        with mock.patch("graphicsync.service.recycle", self.bin):
            self.service.delete_project(root)
        self.assertEqual([p["folder"] for p in self.catalogue()], [str(other)])
        self.assertTrue(self.pdf.exists())
        self.assertEqual((self.home / "reciclagem Obra Nova" / "Ficheiros Affinity" / "Pranchas.af").read_bytes(), b"trabalho")
        with Pulse(lambda: list(self.service.roots)):
            self.service.step()
        self.assertFalse(root.exists(), "nem o sinal de vida nem uma volta do motor o trazem de volta")
        self.service.add(self.pdf)  # começar de novo com o mesmo PDF
        self.assertEqual(self.service.sheets()[0]["state"], "Pronta a colocar no Affinity")

    def test_what_cannot_be_deleted_stays_in_the_list(self):
        root = self.service.new_project("Obra")
        with mock.patch("graphicsync.service.recycle", side_effect=GraphicSyncError("recycle", "aberto")), \
                self.assertRaises(GraphicSyncError):
            self.service.delete_project(root)
        self.assertEqual((self.service.roots, root.is_dir()), ([root], True))

    def test_folders_we_did_not_create_are_never_deleted(self):
        mine = self.home / "Documentos do cliente"
        (mine / ".staging").mkdir(parents=True)
        self.service.add(mine)
        with mock.patch("graphicsync.service.recycle") as recycled:
            self.service.delete_project(mine)
            for wrong in (self.service.hub, self.home, self.obra):
                self.service.roots.append(wrong) if wrong != self.obra else None
                with self.assertRaises(GraphicSyncError):
                    self.service.delete_project(wrong)
        recycled.assert_not_called()
        self.assertTrue(mine.is_dir())
        self.assertIn("continua em", self.messages[-1])

    def test_missing_folder_only_leaves_the_list(self):
        root = self.service.new_project("Obra")
        shutil.rmtree(root)
        self.service.delete_project(root)
        self.assertEqual(self.catalogue(), [])

    @unittest.skipUnless(os.name == "nt", "a Reciclagem do Windows")
    def test_real_recycle_bin(self):
        root = self.service.new_project("Casa São João")
        name = f"Pranchas {os.getpid()}.af"
        document = root / "Ficheiros Affinity" / name
        document.write_bytes(b"trabalho")
        (root / "PDF" / "a.pdf").write_bytes(b"x")
        with open(document, "rb"), self.assertRaises(GraphicSyncError):  # aberto no Affinity: fica tudo como estava
            self.service.delete_project(root)
        self.assertTrue(document.exists() and (root / "PDF" / "a.pdf").exists())
        self.service.delete_project(root)
        self.assertFalse(root.exists())
        found = [p for p in Path(root.anchor, "$Recycle.Bin").glob(f"*/*/Ficheiros Affinity/{name}")]
        self.assertEqual([p.read_bytes() for p in found], [b"trabalho"])

if __name__ == "__main__":
    unittest.main()
