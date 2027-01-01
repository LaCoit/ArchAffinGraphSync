"""A janela a sério, onde houver ecrã (no GitHub, o Windows). Sem ecrã ou sem Tk, salta-se."""
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from graphicsync import archicad, bundle, update
from graphicsync.app import OnlyOne, Window
from tests import samples

try:
    import tkinter
    tkinter.Tk().destroy()
    SCREEN = True
except Exception:  # sem Tk instalado ou sem ecrã
    SCREEN = False


class OnlyOneTests(unittest.TestCase):
    def test_second_copy_hands_over_its_files(self):
        hub = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, hub, ignore_errors=True)
        first, second = OnlyOne(hub), OnlyOne(hub)
        self.assertEqual((first.first, second.first), (True, False))
        second.send(["C:\\a.pdf"])
        self.assertEqual((first.receive(), first.receive()), ([["C:\\a.pdf"]], []))
        first.file.close()
        second.file.close()


@unittest.skipUnless(SCREEN, "precisa de ecrã e de Tk")
class WindowTests(unittest.TestCase):
    def test_pdf_goes_from_added_to_listed_and_updated(self):
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        pdf = home / "Planta.pdf"
        pdf.write_bytes(samples.plan("Cozinha"))
        only_one = OnlyOne(home / "hub")
        window = Window(home / "hub", [str(pdf)])
        self.addCleanup(only_one.file.close)
        window.refresh(only_one)

        def wait(condition):
            limit = time.monotonic() + 20
            while not condition() and time.monotonic() < limit:
                window.root.update()
                time.sleep(0.02)
            return condition()

        def log():
            return window.log.get("1.0", "end")
        self.assertTrue(wait(lambda: window.rows), log())
        (item,) = window.table.get_children()
        self.assertEqual((window.table.item(item)["text"], *window.table.item(item)["values"][:2]),
                         ("Planta", home.name, "Pronta a colocar no Affinity"))
        pdf.write_bytes(samples.plan("Sala de jantar"))
        self.assertTrue(wait(lambda: "Execute o Graphic Sync no Affinity" in log()), log())
        with mock.patch.object(update, "check", return_value=None), mock.patch("tkinter.messagebox.showinfo") as told:
            only_one.send([update.SEARCH])  # o que o Add-On pede
            self.assertTrue(wait(lambda: told.called), log())
        self.assertIn("Está tudo atualizado", told.call_args[0][1])
        old, steps = [home / "GraphicSync.apx"], []
        with mock.patch.multiple(archicad, running=lambda _: ["ac"], close=lambda *_: steps.append("fechar") or True,
                                 reopen=lambda _: steps.append("abrir")), \
             mock.patch.object(bundle, "outdated_addons", lambda *_: [] if "trocar" in steps else old), \
             mock.patch.object(bundle, "install_addon_asking", lambda t: steps.append("trocar") or t == old):
            only_one.send([update.ALL])  # o programa novo continua com o Add-On
            self.assertTrue(wait(lambda: "Add-On do Archicad instalado" in log()), log())
        self.assertEqual((steps, window.updating, window.old_addons), (["fechar", "trocar", "abrir"], False, []))
        service = window.worker.service
        with mock.patch.object(service, "look_at_archicad", return_value=False):
            service.waiting = ["Outro"]  # aberto no Archicad um projeto ainda sem folhas: não se mostram as dos outros
            self.assertTrue(wait(lambda: not window.rows and window.filtered.winfo_ismapped()), log())
            window.all.set(True)
            self.assertTrue(wait(lambda: window.rows), log())
            window.all.set(False)
            service.waiting = []
            self.assertTrue(wait(lambda: window.rows and not window.filtered.winfo_ismapped()), log())
        affinity = window.worker.service.roots[0] / "affinity"
        affinity.mkdir(exist_ok=True)
        (affinity / "progress.json").write_text('{"step": "apply", "sheet": 1, "total": 2, "done": 5, "of": 10}', encoding="utf-8")
        self.assertTrue(wait(lambda: window.progress_window and "folha 1 de 2" in window.progress_text.get()), log())
        self.assertAlmostEqual(window.progress_bar["value"], 25)
        (affinity / "progress.json").write_text('{"step": "done", "total": 2, "placed": 2}', encoding="utf-8")
        self.assertTrue(wait(lambda: window.progress_text.get() == "Pronto: 2 de 2 folha(s)."), window.progress_text.get())
        window.help()
        window.projects()
        with mock.patch("graphicsync.service.recycle", lambda folder: folder.rename(home / "reciclagem")):
            project = window.worker.service.projects()[0]
            with mock.patch("tkinter.messagebox.askokcancel", return_value=False):
                self.assertFalse(window.delete_project(project, window.root))
            self.assertTrue(project["root"].is_dir())
            with mock.patch("tkinter.messagebox.askokcancel", return_value=True) as asked:
                self.assertTrue(window.delete_project(project, window.root))
            self.assertIn(str(project["root"]), asked.call_args[0][1])
            self.assertTrue(wait(lambda: not window.rows and "Reciclagem" in log()), log())
        window.conflicts()
        window.root.update()
        window.close()
        self.assertFalse(window.worker.is_alive())


if __name__ == "__main__":
    unittest.main()
