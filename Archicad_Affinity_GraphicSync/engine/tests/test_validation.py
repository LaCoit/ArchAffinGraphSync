import copy
import json
import unittest
from pathlib import Path

from graphicsync.validation import SCHEMA_PATH, validate

SPECS = Path(__file__).resolve().parents[2] / "specs"

EXAMPLE = json.loads((SPECS / "manifest.example.json").read_text(encoding="utf-8"))


class ManifestTest(unittest.TestCase):
    def check(self, expected, change):
        m = copy.deepcopy(EXAMPLE)
        change(m)
        errors = validate(m)
        self.assertTrue(any(expected in e for e in errors), errors)

    def test_example_is_valid(self):
        self.assertEqual(validate(EXAMPLE), [])

    def test_packaged_schema_matches_specs(self):
        self.assertEqual(SCHEMA_PATH.read_text(encoding="utf-8"),
                         (SPECS / "manifest.schema.json").read_text(encoding="utf-8"))

    def test_unsafe_paths(self):
        for bad in ("../x.pdf", "a/../../x.pdf", "a\\..\\x.pdf", "/x.pdf", "\\\\srv\\x", "C:/x.pdf", "a/.."):
            with self.subTest(bad):
                self.check("formato inválido", lambda m: m["layouts"][0].update(output_path=bad))

    def test_safe_paths(self):
        for good in ("a/b.pdf", "planta..v2.pdf", "exports/A 101.pdf"):
            with self.subTest(good):
                m = copy.deepcopy(EXAMPLE)
                m["layouts"][0]["output_path"] = good
                self.assertEqual(validate(m), [])

    def test_schema_rules(self):
        self.check("campo desconhecido", lambda m: m["instances"][0].update(detached=True))
        self.check("0.3' não permitido", lambda m: m.update(schema_version="0.3"))
        self.check("formato inválido", lambda m: m["instances"][0].update(last_applied_source_hash=""))
        self.check("falta 'page_width_mm'", lambda m: m["layouts"][0].pop("page_width_mm"))
        self.check("data/hora", lambda m: m.update(last_sync_utc="ontem"))
        self.check("não permitido", lambda m: m["overrides"][0].update(override_type="deletion"))

    def test_reference_rules(self):
        self.check("chave repetida", lambda m: m["instances"][1].update(destination_instance_id="INST-TECH"))
        self.check("Layout inexistente", lambda m: m["instances"][0].update(source_layout_guid="X"))
        self.check("documento inexistente", lambda m: m["instances"][0].update(destination_document_id="X"))
        self.check("instância inexistente", lambda m: m["overrides"][0].update(destination_instance_id="X"))
        self.check("objeto inexistente", lambda m: m["overrides"][0].update(source_object_id="X"))
        self.check("si própria", lambda m: m["instances"][1].update(created_from_instance_id="INST-HUM"))


if __name__ == "__main__":
    unittest.main()
