import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from graphicsync import GraphicSyncError, archicad, bundle
from graphicsync.service import Service


class BundleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)

    def test_opening_the_program_updates_the_affinity_code(self):
        (self.home / "graphicsync.js").write_text("versão antiga", encoding="utf-8")
        Service(self.home, lambda _: None)
        self.assertEqual((self.home / "graphicsync.js").read_bytes(), bundle.asset(bundle.CODE).read_bytes())
        self.assertFalse((self.home / "graphicsync.js.tmp").exists())

    def test_addon_goes_to_archicad_30_only(self):
        for version in ("29", "30"):
            (self.home / "Graphisoft" / f"Archicad {version}" / "Add-Ons").mkdir(parents=True)
        apx = self.home / "GraphicSync.apx"
        apx.write_bytes(b"apx")
        with mock.patch.object(bundle, "asset", return_value=apx):
            with mock.patch.dict("os.environ", {"ProgramFiles": str(self.home)}):
                (place,) = bundle.install_addon()
            self.assertEqual(place.read_bytes(), b"apx")
            self.assertIn("Archicad 30", str(place))
            with mock.patch.dict("os.environ", {"ProgramFiles": str(self.home / "nada")}), self.assertRaises(GraphicSyncError):
                bundle.install_addon()

    def test_addon_is_updated_where_it_is(self):
        """Posto à mão no Gestor de Add-Ons, noutra pasta: é esse que se troca."""
        apx, mine = self.home / "GraphicSync.apx", self.home / "Transferências" / "GraphicSync.apx"
        mine.parent.mkdir()
        apx.write_bytes(b"novo GraphicSync-AddOn-" + b"b" * 40)
        mine.write_bytes(b"velho GraphicSync-AddOn-" + b"a" * 40)
        states = self.home / archicad.STATE
        states.mkdir()
        (states / "42.json").write_text(json.dumps({"program": "x", "addon": str(mine), "project": ""}), encoding="utf-8")
        with mock.patch.object(bundle, "asset", return_value=apx), mock.patch.dict("os.environ", {"ProgramFiles": str(self.home)}):
            self.assertEqual(bundle.outdated_addons(self.home), [mine])
            self.assertTrue(bundle.install_addon_asking([mine]))
            self.assertEqual(bundle.outdated_addons(self.home), [])
            self.assertEqual([p.name for p in mine.parent.iterdir()], ["GraphicSync.apx"])
            mine.write_bytes(b"outra compilacao GraphicSync-AddOn-" + b"b" * 40)
            self.assertEqual(bundle.outdated_addons(self.home), [], "o mesmo código não obriga a fechar o Archicad")
            other = self.home / "outro.dll"
            other.write_bytes(b"x")
            for wrong in (other, self.home / "nao-existe" / "GraphicSync.apx", "GraphicSync.apx"):
                with self.assertRaises(GraphicSyncError):
                    bundle.install_addon([wrong])
            self.assertEqual(other.read_bytes(), b"x")


class ArchicadTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home, self.program = Path(folder.name), r"C:\Program Files\Graphisoft\Archicad 30\Archicad.exe"
        self.open, self.asked, self.launched = {7: self.program}, [], []
        for name, fake in (("processes", lambda _: dict(self.open)), ("ask_to_close", self.ask),
                           ("launch", lambda *a: self.launched.append(a))):
            patch = mock.patch.object(archicad, name, fake)
            patch.start()
            self.addCleanup(patch.stop)

    def ask(self, pid):
        self.asked.append(pid)
        del self.open[pid]
        return True

    def state(self, pid, project, program=None):
        (self.home / archicad.STATE).mkdir(exist_ok=True)
        (self.home / archicad.STATE / f"{pid}.json").write_text(
            json.dumps({"program": program or self.program, "addon": "", "project": str(project)}), encoding="utf-8")

    def test_closes_and_reopens_the_same_project(self):
        project = self.home / "Casa.pln"
        project.write_text("x")
        self.state(3, "antigo.pln")
        self.state(5, "antigo.pln")
        self.state(7, project)
        apps = archicad.running(self.home)
        self.assertEqual(apps, [{"pid": 7, "program": self.program, "project": str(project)}])
        self.assertEqual(len(archicad.states(self.home)), 2, "dos fechados só fica o último")
        self.assertTrue(archicad.close(apps, step=0))
        self.assertEqual((archicad.reopen(apps), self.launched), ([], [(self.program, str(project))]))

    def test_other_versions_and_reused_numbers(self):
        self.open[8] = r"C:\Program Files\Graphisoft\Archicad 29\Archicad.exe"
        self.state(7, "x.pln", program=r"C:\outra coisa.exe")
        self.assertEqual([(a["pid"], a["project"]) for a in archicad.running(self.home)], [(7, "")])

    def test_cancelled_reopens_only_what_closed(self):
        self.open[9] = self.program
        apps = archicad.running(self.home)
        with mock.patch.object(archicad, "ask_to_close", lambda pid: pid == 7 and self.ask(7)):
            self.assertFalse(archicad.close(apps, wait=0.05, step=0.01))
        archicad.reopen(apps)
        self.assertEqual(self.launched, [(self.program,)])
        self.assertFalse(archicad.close([], cancelled=lambda: True))


if __name__ == "__main__":
    unittest.main()
