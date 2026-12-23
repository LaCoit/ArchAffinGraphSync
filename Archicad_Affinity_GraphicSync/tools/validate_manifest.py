#!/usr/bin/env python3
"""Uso: python3 tools/validate_manifest.py [manifesto.json]. Sem dependências."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))

from graphicsync.validation import validate  # noqa: E402


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "specs" / "manifest.example.json"
    try:
        errors = validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        print(f"ERRO: não foi possível ler {path}: {exc}")
        return 2
    for error in errors:
        print(f"ERRO {error}")
    print(f"{path}: {'inválido' if errors else 'válido'}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
