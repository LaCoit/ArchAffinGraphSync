"""PDFs vigiados: de onde veio cada Layout e se o ficheiro mudou desde a última leitura.

Fica em .graphicsync/sources.json, fora do manifesto, porque os caminhos só valem neste computador.
"""
import hashlib
import time
import uuid
from pathlib import Path

from . import GraphicSyncError
from .store import Project, read_json, replace, write_json

SETTLE_SECONDS = 0.6
DAMAGED = "sources.estragado.json"
SETTLE_LIMIT = 60


def layout_guid(project_id, name):
    """Sem Add-On não há GUID do Archicad: a identidade é o nome, dentro do projeto."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"graphicsync:{project_id}:{name}")).upper()


def signature(path):
    """[tamanho, data] do ficheiro, ou None se não existir."""
    try:
        stat = Path(path).stat()
    except OSError:
        return None
    return [stat.st_size, stat.st_mtime_ns]


def settle(path):
    """Espera que quem está a exportar acabe de escrever."""
    before, limit = signature(path), time.monotonic() + SETTLE_LIMIT
    while before and time.monotonic() < limit:
        time.sleep(SETTLE_SECONDS)
        after = signature(path)
        if after == before:
            return after
        before = after
    return before


class Sources:
    def __init__(self, root):
        self.root = Path(root)
        self.path = self.root / ".graphicsync" / "sources.json"
        self.rows = []
        if self.path.exists():
            try:
                self.rows = read_json(self.path, "a lista de PDFs")["sources"]
            except (GraphicSyncError, KeyError) as exc:
                if getattr(exc, "code", None) == "file_unreadable":
                    raise
                # Só diz de onde vieram os PDFs: refaz-se. O estragado fica ao lado, e a janela avisa.
                replace(self.path, self.path.with_name(DAMAGED))

    def save(self):
        write_json(self.path, {"sources": self.rows})

    def find(self, name):
        return next((r for r in self.rows if r["name"] == name), None)

    def watched(self):
        return [r for r in self.rows if r["path"]]

    def folders(self):
        """Pastas de onde vieram PDFs deste projeto."""
        return {Path(r["path"]).parent if r["path"] else Path(r.get("folder") or "") for r in self.rows}

    def record(self, name, path, seen, data=None, error=None):
        """Regista o que se leu. Com erro, só se volta a tentar quando o ficheiro mudar."""
        row = self.find(name)
        if row is None:
            row = {"name": name, "path": None, "seen": None, "sha256": None, "error": None}
            self.rows.append(row)
        row.update(path=str(path), seen=seen, error=error)
        if data is not None:
            row["sha256"] = hashlib.sha256(data).hexdigest()
        self.save()

    def forget(self, name):
        """Deixa de vigiar. A linha fica, para `adopt` não a trazer de volta."""
        row = self.find(name)
        if row:
            # A pasta fica: se o PDF voltar a ser adicionado, é o mesmo projeto.
            row.update(folder=str(Path(row["path"]).parent) if row["path"] else row.get("folder"), path=None, seen=None, error=None)
            self.save()

    def adopt(self):
        """Projetos feitos antes de haver vigia: o PDF está ao lado da pasta GraphicSync, com o nome do Layout."""
        project = Project(self.root)
        if not project.manifest_path.exists():
            return
        manifest = project.load().manifest
        for layout in manifest["layouts"]:
            name = layout["source_layout_name"]
            pdf = self.root.parent / f"{name}.pdf"
            if (self.find(name) is None and pdf.is_file()
                    and layout["source_layout_guid"] == layout_guid(manifest["project_id"], name)):
                self.record(name, pdf, None)


def refresh(root, importer, rows=None):
    """Lê os PDFs que mudaram. Devolve (respostas dos jobs, avisos para quem está a sincronizar)."""
    responses, warnings = [], []
    sources = Sources(root)
    for row in sources.watched() if rows is None else rows:
        name, path = row["name"], Path(row["path"])
        if signature(path) is None:
            warnings.append(f"{name}: o PDF já não está em {path}; foi usada a última versão lida.")
            continue
        if signature(path) == row["seen"]:
            if row["error"]:
                warnings.append(f"{name}: o PDF atual não pôde ser lido ({row['error']}); foi usada a versão anterior.")
            continue
        seen = settle(path)
        try:
            if row["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest():
                sources.record(name, path, seen)  # exportado de novo, sem diferenças
                continue
            response = importer(root, path, name)
            responses.append(response)
            warnings += [f"{name}: {e['message']} Foi usada a versão anterior." for e in response["errors"]]
        except OSError as exc:  # ainda aberto pelo Archicad: tenta-se outra vez
            warnings.append(f"{name}: não foi possível abrir o PDF ({exc}); foi usada a versão anterior.")
        except GraphicSyncError as exc:
            if exc.code in ("project_busy", "file_unreadable"):
                warnings.append(f"{name}: {exc.message}")
                continue
            warnings.append(f"{name}: o PDF atual não pôde ser lido ({exc.message}); foi usada a versão anterior.")
        sources = Sources(root)  # o importador também escreve nesta lista
    return responses, warnings
