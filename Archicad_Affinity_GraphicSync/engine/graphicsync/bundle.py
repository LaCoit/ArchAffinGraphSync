"""O que vai dentro do programa: o script do Affinity, o Add-On do Archicad e o guia."""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import GraphicSyncError
from .store import discard, replace

ADDON, SCRIPT, CODE, GUIDE = "GraphicSync.apx", "GraphicSync.afscript", "graphicsync.js", "COMECAR-AQUI.html"
INSTALL = "--instalar-addon"


def asset(name):
    """Ficheiro incluído no .exe, ou o do código-fonte. None se não existir (o Add-On só é compilado no GitHub)."""
    packed = getattr(sys, "_MEIPASS", None)
    source = Path(__file__).resolve().parents[2]
    places = [Path(packed) / "extra"] if packed else [source / "affinity", source / "tools" / "windows"]
    return next((p / name for p in places if (p / name).is_file()), None)


def deliver(name, folder):
    """Copia para `folder` se lá não estiver igual. Troca de uma vez: o Affinity nunca lê meio ficheiro."""
    source = asset(name)
    if source is None:
        return None
    target = Path(folder) / name
    data = source.read_bytes()
    if not target.is_file() or target.read_bytes() != data:
        temporary = target.with_name(name + ".tmp")
        try:
            temporary.write_bytes(data)
            replace(temporary, target)
        finally:
            discard(temporary)
    return target


def archicad_folders(programs=None):
    """Pastas Add-Ons/Local dos Archicad 30 instalados."""
    programs = Path(programs or os.environ.get("ProgramFiles", r"C:\Program Files"))
    return sorted(p / "Local" for p in programs.glob("G*/A*30*/Add-Ons") if p.is_dir())


def install_addon(folders=None):
    """Corre com permissão de administrador. Devolve onde ficou."""
    source = asset(ADDON)
    folders = archicad_folders() if folders is None else folders
    if source is None or not folders:
        raise GraphicSyncError("addon", "Não encontrei o Archicad 30 na pasta habitual. Guarde o Add-On e adicione-o no "
                               "Gestor de Add-Ons do Archicad." if source else "Esta cópia do programa não traz o Add-On.")
    try:
        for folder in folders:
            folder.mkdir(exist_ok=True)
            shutil.copyfile(source, folder / ADDON)
    except OSError as exc:
        raise GraphicSyncError("addon", "Não consegui copiar o Add-On. Feche o Archicad e tente de novo.") from exc
    return folders


def install_addon_as_administrator():
    """Pede a permissão ao Windows e espera. Verdadeiro se o Add-On ficou igual ao do programa."""
    program = re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", sys.executable)  # o PowerShell trata-as todas como plicas
    target = f"Start-Process -FilePath '{program}' -ArgumentList '{INSTALL}' -Verb RunAs -Wait"
    subprocess.run(["powershell", "-NoProfile", "-Command", target], check=False,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    data = asset(ADDON).read_bytes()
    folders = archicad_folders()
    return bool(folders) and all((f / ADDON).is_file() and (f / ADDON).read_bytes() == data for f in folders)


def outdated_addon():
    """Verdadeiro se o Archicad tiver um Add-On diferente do que vem neste programa."""
    source = asset(ADDON)
    return source is not None and any((f / ADDON).is_file() and (f / ADDON).read_bytes() != source.read_bytes()
                                      for f in archicad_folders())
