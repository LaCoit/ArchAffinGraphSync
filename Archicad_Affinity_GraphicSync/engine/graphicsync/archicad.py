"""Fechar e reabrir o Archicad 30 para lhe trocar o Add-On. Nunca é fechado à força: pede-se, e é ele que pergunta se quer guardar.

O Add-On deixa em `<hub>/.archicad/<pid>.json` onde está cada Archicad aberto, o próprio Add-On e o projeto.
"""
import contextlib
import os
import re
import subprocess
import time
from pathlib import Path

from .store import discard, read_json

STATE = ".archicad"
WAIT = 15 * 60


def states(hub):
    """{pid: {program, addon, project}} do que o Add-On deixou escrito. Pode incluir Archicads que já fecharam."""
    found = {}
    for path in sorted((Path(hub) / STATE).glob("*.json"), key=lambda p: p.name):
        with contextlib.suppress(Exception):
            row = read_json(path, "o estado do Archicad")
            if path.stem.isdigit() and all(isinstance(row.get(k), str) for k in ("program", "addon", "project")):
                found[int(path.stem)] = row
    return found


def forget_closed(hub, alive):
    """Só interessa o mais recente dos que já fecharam: diz onde está o Add-On."""
    files = [p for p in (Path(hub) / STATE).glob("*.json") if not (p.stem.isdigit() and int(p.stem) in alive)]
    with contextlib.suppress(OSError):
        for path in sorted(files, key=lambda p: p.stat().st_mtime)[:-1]:
            discard(path)


def is_archicad_30(program):
    return re.search(r"[\\/]a[^\\/]*30[^\\/]*[\\/]archicad\.exe$", str(program), re.IGNORECASE) is not None


def _plain(path):
    return str(path).replace("\\", "/").rstrip("/").casefold()


def belongs(folder, pln):
    """A pasta é a deste .pln? O Add-On deixou lá escrito de qual é (projetos antigos: só o nome do ficheiro)."""
    try:
        lines = (Path(folder) / "addon-project-id.txt").read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError):
        return False
    if len(lines) < 3 or not lines[2].strip():
        return False
    owner, pln = _plain(lines[2].strip()), _plain(pln)
    beside = pln.rsplit("/", 1)
    return owner == pln or "/" not in owner and owner == beside[-1] and _plain(folder) == f"{beside[0]}/graphicsync"


def running(hub):
    """[{pid, program, project}] dos Archicad 30 abertos."""
    known, alive = states(hub), {}
    for pid, program in processes("archicad.exe").items():
        if is_archicad_30(program):
            row = known.get(pid)
            same = row and os.path.normcase(os.path.normpath(row["program"])) == os.path.normcase(os.path.normpath(program))
            alive[pid] = {"pid": pid, "program": program, "project": row["project"] if same else ""}
    forget_closed(hub, alive)
    return list(alive.values())


def close(apps, cancelled=lambda: False, wait=WAIT, step=0.5):
    """Pede a cada um que feche e espera. Verdadeiro se fecharam todos; falso se o utilizador desistiu ou passou o tempo."""
    asked, limit = set(), time.monotonic() + wait
    while time.monotonic() < limit and not cancelled():
        left = [a for a in apps if processes("archicad.exe").get(a["pid"]) == a["program"]]
        if not left:
            return True
        for app in left:  # com uma janela aberta por cima (ou a publicar) não aceita o pedido: espera-se que acabe
            if app["pid"] not in asked and ask_to_close(app["pid"]):
                asked.add(app["pid"])
        time.sleep(step)
    return False


def reopen(apps):
    """Abre os que fecharam, cada um com o projeto que tinha. Devolve os que não abriram."""
    failed, alive = [], processes("archicad.exe")
    for app in apps:
        if alive.get(app["pid"]) == app["program"]:
            continue
        project = str(Path(app["project"])) if app["project"] and Path(app["project"]).is_file() else ""  # o Add-On escreve com /
        try:
            launch(app["program"], *([project] if project else []))
        except OSError:
            failed.append(app)
    return failed


def launch(program, *arguments):
    """Sem o que o PyInstaller põe no ambiente deste programa, que os filhos herdariam."""
    environment = {k: v for k, v in os.environ.items() if not k.startswith(("_PYI", "_MEI", "TCL_", "TK_"))}
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    subprocess.Popen([program, *arguments], cwd=str(Path(program).parent), env=environment, close_fds=True)


# --- Windows -------------------------------------------------------------------------------------------------------


def processes(name):
    """{pid: caminho} dos programas abertos com este nome."""
    if os.name != "nt":
        return {}
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                    ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                    ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
                    ("name", wintypes.WCHAR * 260)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = wintypes.DWORD, wintypes.BOOL, wintypes.DWORD
    kernel.Process32FirstW.argtypes = kernel.Process32NextW.argtypes = wintypes.HANDLE, ctypes.POINTER(Entry)
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                  ctypes.POINTER(wintypes.DWORD))
    found, entry = {}, Entry(size=ctypes.sizeof(Entry))
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    try:
        more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            if entry.name.lower() == name:
                process = kernel.OpenProcess(0x1000, False, entry.pid)  # só para saber o caminho
                if process:
                    text, size = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
                    if kernel.QueryFullProcessImageNameW(process, 0, text, ctypes.byref(size)):
                        found[entry.pid] = text.value
                    kernel.CloseHandle(process)
            more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    return found


def ask_to_close(pid):
    """O mesmo que carregar no X da janela principal. Falso se ela ainda não o puder receber."""
    import ctypes
    from ctypes import wintypes
    user, windows = ctypes.WinDLL("user32", use_last_error=True), []
    visit = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows.argtypes = visit, wintypes.LPARAM
    user.GetWindow.argtypes, user.GetWindow.restype = (wintypes.HWND, wintypes.UINT), wintypes.HWND
    user.GetWindowThreadProcessId.argtypes = wintypes.HWND, ctypes.POINTER(wintypes.DWORD)
    user.PostMessageW.argtypes = wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    for function in (user.IsWindowVisible, user.IsWindowEnabled, user.GetWindowTextLengthW):
        function.argtypes = (wintypes.HWND,)

    def look(window, _):
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(window, ctypes.byref(owner))
        if owner.value == pid and user.IsWindowVisible(window) and not user.GetWindow(window, 4) and user.GetWindowTextLengthW(window):
            windows.append(window)
        return True

    user.EnumWindows(visit(look), 0)
    if not windows or not all(user.IsWindowEnabled(w) for w in windows):
        return False
    return all([user.PostMessageW(w, 0x0010, 0, 0) for w in windows])
