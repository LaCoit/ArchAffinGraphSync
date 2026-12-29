"""Atualizar o GraphicSync.exe a partir das Releases do GitHub. Só descarrega e troca quando o utilizador aceita.

A única coisa que se envia é o pedido da última versão. O ficheiro só é usado se o SHA-256 for o que o GitHub publica.
"""
import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
from http.client import HTTPException
from pathlib import Path

from . import GraphicSyncError, __version__
from .store import discard, replace

REPOSITORY = "LaCoit/ArchAffinGraphSync"
# NOW troca o programa sem perguntar (testes); SEARCH é o que o Add-On pede; ALL continua com o Add-On depois da troca.
AFTER, NOW, SEARCH, ALL = "--depois", "--atualizar", "--procurar", "--tudo"


def _number(version):
    found = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", version or "")
    return tuple(map(int, found.groups())) if found else None


def _open(url):
    request = urllib.request.Request(url, headers={"User-Agent": "GraphicSync", "Accept": "*/*"})
    return urllib.request.urlopen(request, timeout=20)


def check(current=__version__, quiet=True):
    """{version, url, sha256, notes} se houver versão mais recente; None se não houver ou, com `quiet`, se não se conseguir saber."""
    test = os.environ.get("GRAPHICSYNC_RELEASES")  # só para os testes automáticos
    try:
        with _open(test or f"https://api.github.com/repos/{REPOSITORY}/releases/latest") as reply:
            release = json.load(reply)
        asset = next(a for a in release["assets"] if a["name"] == "GraphicSync.exe")
        digest = re.fullmatch(r"sha256:([0-9a-f]{64})", asset.get("digest") or "")
        url = asset["browser_download_url"]
        newer = _number(release["tag_name"]) > _number(current)
    except (OSError, HTTPException, ValueError, KeyError, StopIteration, TypeError) as exc:
        if quiet:
            return None
        raise GraphicSyncError("update", "Não foi possível perguntar ao GitHub se há versão nova. Veja a ligação à internet.") from exc
    if not newer or not digest or not (test or url.startswith(f"https://github.com/{REPOSITORY}/releases/download/")):
        return None
    return {"version": release["tag_name"].lstrip("v"), "url": url, "sha256": digest[1],
            "notes": (release.get("body") or "").strip()}


def download(found, program):
    """Descarrega para o lado do programa e confere. Devolve o ficheiro novo."""
    new = Path(program).with_suffix(".novo")
    digest = hashlib.sha256()
    try:
        with _open(found["url"]) as reply, open(new, "wb") as out:
            while block := reply.read(1 << 18):
                digest.update(block)
                out.write(block)
    except (OSError, HTTPException) as exc:
        discard(new)
        raise GraphicSyncError("update", f"Não foi possível descarregar a versão nova ({exc}). A atual continua a funcionar.") from exc
    if digest.hexdigest() != found["sha256"]:
        discard(new)
        raise GraphicSyncError("update", "O ficheiro descarregado não é o publicado. Nada foi alterado.")
    return new


def swap(new, program):
    """O Windows não deixa apagar um programa aberto, mas deixa mudar-lhe o nome."""
    program = Path(program)
    old = program.with_suffix(".antigo")
    try:
        discard(old)
        replace(program, old)  # insiste: o antivírus pode estar a ler o que se acabou de descarregar
        try:
            replace(new, program)
        except OSError:
            replace(old, program)
            raise
    except OSError as exc:
        discard(new)
        raise GraphicSyncError("update", f"Não foi possível trocar o programa ({exc}). A versão atual continua a funcionar.") from exc


def restart(program, *arguments):
    environment = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    subprocess.Popen([str(program), AFTER, *arguments], env=environment, close_fds=True)


def clean(program=None):
    with contextlib.suppress(OSError):  # a versão antiga pode ainda estar a fechar
        discard(Path(program or sys.executable).with_suffix(".antigo"))
