import tempfile
import unittest
from pathlib import Path
from unittest import mock

from graphicsync import GraphicSyncError, bundle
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
            (folder,) = bundle.install_addon(bundle.archicad_folders(self.home))
            self.assertEqual((folder / bundle.ADDON).read_bytes(), b"apx")
            self.assertIn("Archicad 30", str(folder))
            with self.assertRaises(GraphicSyncError):
                bundle.install_addon([])


if __name__ == "__main__":
    unittest.main()
