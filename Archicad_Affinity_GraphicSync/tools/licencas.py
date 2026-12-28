"""Junta num ficheiro as licenças do que vai dentro do GraphicSync.exe.

    python tools/licencas.py LICENCAS-DE-TERCEIROS.txt
"""
import sys
from importlib.metadata import distribution
from pathlib import Path

PACKAGES = ("pypdfium2", "pikepdf", "pillow", "lxml", "packaging", "pyinstaller")

parts = [("Graphic Sync", (Path(__file__).resolve().parents[2] / "LICENSE").read_text(encoding="utf-8"))]
for name in PACKAGES:
    package = distribution(name)
    files = [f for f in package.files if ".dist-info/" in f.as_posix() and Path(f.name).suffix in ("", ".txt", ".md", ".APACHE", ".BSD")
             and ("/licenses/" in f.as_posix() or f.name.upper().startswith(("LICEN", "COPYING")))]
    if not files:
        sys.exit(f"não encontrei a licença de {name}")
    parts += [(f"{name} {package.version}: {f.as_posix().split('.dist-info/')[1]}",
               f.locate().read_text(encoding="utf-8", errors="replace")) for f in files]
python = next((p for p in (Path(sys.base_prefix) / "LICENSE.txt", Path(sys.base_prefix) / "LICENSE") if p.is_file()), None)
if python:
    parts.append((f"Python {sys.version.split()[0]}", python.read_text(encoding="utf-8", errors="replace")))
Path(sys.argv[1]).write_text("\n\n".join(f"{'=' * 80}\n{title}\n{'=' * 80}\n\n{text.strip()}" for title, text in parts) + "\n", encoding="utf-8")
print(f"{len(parts)} licenças")
