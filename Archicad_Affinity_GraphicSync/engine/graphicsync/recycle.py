"""Pôr uma pasta na Reciclagem: apagar um projeto pode levar .af, e assim recupera-se."""
import os
import shutil
import subprocess

from . import GraphicSyncError


def recycle(folder):
    """A pasta inteira ou nada. Onde não há Reciclagem (disco de rede), o Windows pergunta se é para apagar de vez."""
    if os.name == "nt":
        _windows(str(folder))
    elif shutil.which("gio"):
        subprocess.run(["gio", "trash", "--", str(folder)], check=False, capture_output=True)
    if folder.exists():
        raise GraphicSyncError("recycle", f"A pasta {folder} não foi apagada. Feche os documentos desse projeto no Affinity e as "
                               "janelas abertas nessa pasta, e tente outra vez.")


def _windows(folder):
    import ctypes
    from ctypes import wintypes

    class Operation(ctypes.Structure):
        _fields_ = [("window", wintypes.HWND), ("function", wintypes.UINT), ("source", ctypes.c_void_p),
                    ("target", ctypes.c_void_p), ("flags", ctypes.c_ushort), ("aborted", wintypes.BOOL),
                    ("names", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]

    text = ctypes.create_unicode_buffer(os.path.abspath(folder) + "\0")  # a lista acaba em dois zeros
    # apagar; com Reciclagem, sem perguntas nem janelas, mas a avisar se não houver Reciclagem
    operation = Operation(function=3, source=ctypes.addressof(text), flags=0x0040 | 0x0010 | 0x0004 | 0x0400 | 0x4000)
    shell = ctypes.WinDLL("shell32")
    shell.SHFileOperationW.argtypes = (ctypes.POINTER(Operation),)
    shell.SHFileOperationW(ctypes.byref(operation))
