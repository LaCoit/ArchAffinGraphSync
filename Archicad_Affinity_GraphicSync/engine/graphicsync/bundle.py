"""O que vai dentro do programa: o script do Affinity, o Add-On do Archicad e o guia."""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import GraphicSyncError, archicad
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


def stamp(data):
    """O código de que o Add-On foi compilado. Compilar outra vez o mesmo dá um ficheiro diferente com a mesma marca."""
    found = re.search(rb"GraphicSync-AddOn-([0-9a-f]{40})", data)
    return found and found[1]


def is_current(path):
    data, own = Path(path).read_bytes(), asset(ADDON).read_bytes()
    return data == own or stamp(own) is not None and stamp(data) == stamp(own)


def installed_addons(hub=None, folders=None):
    """Onde há um Add-On: nas pastas do Archicad e onde ele disse que estava, se foi posto à mão no Gestor de Add-Ons."""
    places = [f / ADDON for f in (archicad_folders() if folders is None else folders)]
    places += [Path(row["addon"]) for row in archicad.states(hub).values()] if hub else []
    return [p for p in dict.fromkeys(places) if is_addon(p)]


def is_addon(path):
    return path.is_absolute() and path.name.lower() == ADDON.lower() and path.is_file()


def outdated_addons(hub=None):
    """Os Add-Ons instalados que são de outra versão."""
    return [p for p in installed_addons(hub) if not is_current(p)] if asset(ADDON) else []


def install_addon(targets=()):
    """Troca os que estão em `targets` ou, sem eles, instala nas pastas do Archicad 30. Devolve onde ficou."""
    source = asset(ADDON)
    if source is None:
        raise GraphicSyncError("addon", "Esta cópia do programa não traz o Add-On.")
    if any(not is_addon(Path(t)) for t in targets):  # pode correr como administrador: não escreve mais nada
        raise GraphicSyncError("addon", "O Add-On instalado já não está onde estava.")
    places = [Path(t) for t in targets] or [f / ADDON for f in archicad_folders()]
    if not places:
        raise GraphicSyncError("addon", "Não encontrei o Archicad 30 na pasta habitual. Guarde o Add-On e adicione-o no "
                               "Gestor de Add-Ons do Archicad.")
    try:
        for place in places:
            place.parent.mkdir(exist_ok=True)
            temporary = place.with_name(ADDON + ".tmp")
            try:
                shutil.copyfile(source, temporary)
                replace(temporary, place)
            finally:
                discard(temporary)
    except OSError as exc:
        raise GraphicSyncError("addon", "Não consegui copiar o Add-On. Feche o Archicad e tente de novo.") from exc
    return places


def install_addon_asking(targets=()):
    """Como install_addon, mas pede a permissão ao Windows se for precisa. Verdadeiro se o Add-On ficou atual."""
    try:
        install_addon(targets)
    except GraphicSyncError as exc:
        if os.name != "nt" or not isinstance(exc.__cause__, OSError):
            raise
        quote = lambda text: re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", str(text))  # o PowerShell trata-as todas como plicas
        listed = " ".join(f'"{t}"' for t in [INSTALL, *targets])
        subprocess.run(["powershell", "-NoProfile", "-Command", f"Start-Process -FilePath '{quote(sys.executable)}' "
                        f"-ArgumentList '{quote(listed)}' -Verb RunAs -Wait"], check=False,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    places = [Path(t) for t in targets] or [f / ADDON for f in archicad_folders()]
    return bool(places) and all(p.is_file() and is_current(p) for p in places)
