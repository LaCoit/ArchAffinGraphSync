import os
import functools
import hashlib
import http.server
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from graphicsync import GraphicSyncError, update


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


class UpdateTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=self.home))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        environment = mock.patch.dict("os.environ", {"GRAPHICSYNC_RELEASES": f"{self.url}/latest.json"})
        environment.start()
        self.addCleanup(environment.stop)
        self.program = self.home / "programa" / "GraphicSync.exe"
        self.program.parent.mkdir()
        self.program.write_bytes(b"versao atual")
        (self.home / "novo.exe").write_bytes(b"versao nova")
        self.publish("v2.0.0", hashlib.sha256(b"versao nova").hexdigest())

    def publish(self, tag, digest):
        (self.home / "latest.json").write_text(json.dumps({"tag_name": tag, "body": "Notas", "assets": [
            {"name": "GraphicSync.exe", "browser_download_url": f"{self.url}/novo.exe", "digest": f"sha256:{digest}"}]}))

    def test_newer_version_replaces_the_program(self):
        found = update.check("1.9.0")
        self.assertEqual((found["version"], found["notes"]), ("2.0.0", "Notas"))
        update.swap(update.download(found, self.program), self.program)
        self.assertEqual(self.program.read_bytes(), b"versao nova")
        update.clean(self.program)
        self.assertEqual([p.name for p in self.program.parent.iterdir()], ["GraphicSync.exe"])

    def test_swap_waits_for_the_antivirus(self):
        new = update.download(update.check("1.9.0"), self.program)
        real, busy = os.replace, [3]

        def locked(source, target):
            if busy[0] and Path(source) == new:
                busy[0] -= 1
                raise PermissionError("ocupado")
            return real(source, target)
        with mock.patch("os.replace", locked):
            update.swap(new, self.program)
        self.assertEqual(self.program.read_bytes(), b"versao nova")

    def test_same_or_older_version_is_ignored(self):
        self.assertIsNone(update.check("2.0.0"))
        self.assertIsNone(update.check("2.0.10"))

    def test_download_must_match_the_published_hash(self):
        self.publish("v2.0.0", "0" * 64)
        with self.assertRaises(GraphicSyncError):
            update.download(update.check("1.0.0"), self.program)
        self.assertEqual(self.program.read_bytes(), b"versao atual")
        self.assertEqual(len(list(self.program.parent.iterdir())), 1)

    def test_only_this_repository_is_accepted(self):
        with mock.patch.dict("os.environ", {"GRAPHICSYNC_RELEASES": ""}), \
                mock.patch.object(update, "_open", lambda _: open(self.home / "latest.json", "rb")):
            self.assertIsNone(update.check("1.0.0"))

    def test_asked_by_the_user_no_network_is_told(self):
        self.server.shutdown()
        with mock.patch.dict("os.environ", {"GRAPHICSYNC_RELEASES": "http://127.0.0.1:9/nada"}), self.assertRaises(GraphicSyncError):
            update.check("1.0.0", quiet=False)

    def test_no_network_is_not_an_error(self):
        (self.home / "latest.json").unlink()
        self.assertIsNone(update.check("1.0.0"))


if __name__ == "__main__":
    unittest.main()
