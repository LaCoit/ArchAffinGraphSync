"""Estado do projeto em disco: manifesto, revisões de objetos, backups e trinco.

    graphicsync.manifest.json     estado aceite, sem os objetos
    .graphicsync/layouts/         os objetos de cada Layout; o manifesto diz qual é o ficheiro que vale
    exports/<layout>.pdf          PDF aceite, em caminho estável (pode ser ligado no Affinity)
    exports/images/<layout>/      imagens do Layout, que o script põe no documento
    .graphicsync/objects/         conteúdo de cada objeto por hash, para saber o que mudou
    .graphicsync/plans/ jobs/ backups/
"""
import contextlib
import hashlib
import json
import os
import re
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import GraphicSyncError
from .raster import png
from .validation import validate

SCHEMA_VERSION = "0.6"
STAMP_LENGTH = len("20261224T010203000004Z")
KEEP_BACKUPS = 15
MAX_BACKUP_BYTES = 200 * 1024 * 1024
REFERENCES = ".refs"  # ao lado de cada plano: as versões de objetos que ele põe no documento


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def replace(source, target):
    """No Windows a troca falha enquanto o outro lado tiver o ficheiro aberto; é sempre por instantes."""
    for attempt in range(40):
        try:
            return os.replace(source, target)
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.05)


def discard(path):
    """Apaga um ficheiro que já não serve. Se o Affinity o tiver aberto, fica para a próxima vez."""
    with contextlib.suppress(OSError):
        path.unlink()


def backup_path(folder, prefix, suffix):
    """Nome livre e posterior a todos os existentes: o relógio do Windows repete-se durante ~15 ms."""
    moment, form = datetime.now(timezone.utc), "%Y%m%dT%H%M%S%fZ"
    if existing := stamped(folder, prefix):
        last = datetime.strptime(existing[-1].name[len(prefix) + 1:][:STAMP_LENGTH], form).replace(tzinfo=timezone.utc)
        moment = max(moment, last + timedelta(microseconds=1))
    return folder / f"{prefix}-{moment.strftime(form)}{suffix}"


def stamped(folder, prefix):
    """Cópias deste prefixo, da mais antiga para a mais recente."""
    return sorted(p for p in folder.glob(f"{prefix}-*") if re.match(r"\d{8}T\d{12}Z", p.name[len(prefix) + 1:]))


def write_atomic(path, data):
    """Escreve ao lado e troca: o ficheiro antigo ou o novo, nunca metade."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def as_json(value):
    return (json.dumps(value, indent=1, ensure_ascii=False) + "\n").encode("utf-8")


def write_json(path, value):
    write_atomic(path, as_json(value))


def read_json(path, what):
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise GraphicSyncError("file_unreadable", f"Não foi possível ler {what}: {exc}") from exc
    except ValueError as exc:
        raise GraphicSyncError("json_invalid", f"{what} não é JSON válido: {exc}") from exc
    if not isinstance(value, dict):
        raise GraphicSyncError("json_invalid", f"{what} tem de ser um objeto JSON.")
    return value


def safe_name(identifier):
    """Nome de ficheiro estável para um ID, sem confiar no seu conteúdo."""
    readable = re.sub(r"[^A-Za-z0-9-]", "", identifier)[:40]
    return f"{readable or 'id'}-{hashlib.sha256(identifier.encode()).hexdigest()[:8]}"


class Project:
    def __init__(self, directory):
        self.root = Path(directory).resolve()
        self.manifest_path = self.root / "graphicsync.manifest.json"
        self.internal = self.root / ".graphicsync"
        self.manifest = None
        self.rows = {}  # objetos por Layout, lidos só quando fazem falta: 22 folhas reais são 290 MB

    # --- manifesto -------------------------------------------------------------

    def create(self, project_id, archicad_version="30"):
        if self.manifest_path.exists():
            raise GraphicSyncError("project_exists", "Já existe um projeto Graphic Sync nesta pasta.")
        self.root.mkdir(parents=True, exist_ok=True)
        self.manifest = {
            "schema_version": SCHEMA_VERSION, "project_id": project_id, "archicad_version": archicad_version,
            "affinity_version": None, "last_sync_utc": None, "destination_documents": [],
            "layouts": [], "objects": [], "instances": [], "overrides": [],
        }
        self.rows = {}
        self.save()

    def load(self):
        self.manifest = read_json(self.manifest_path, "o manifesto do projeto")
        self.check(self.manifest.get("objects"))
        self._unpack()
        return self

    def _unpack(self):
        """Até à 0.14.0 os objetos estavam todos no manifesto; passam para ficheiros na próxima gravação."""
        self.rows = {}
        for item in self.manifest["objects"]:
            self.rows.setdefault(item["source_layout_guid"], []).append(item)
        for layout in self.manifest["layouts"]:
            if layout["source_layout_guid"] in self.rows:
                layout["unresolved_objects"] = sum(o["status"] == "unresolved" for o in self.rows[layout["source_layout_guid"]])
        self.manifest.update(objects=[], schema_version=SCHEMA_VERSION)

    def check(self, objects=()):
        """`objects`: os que vão mudar. Os dos outros Layouts já foram validados quando se gravaram."""
        errors = validate({**self.manifest, "objects": objects})
        if errors:
            raise GraphicSyncError("manifest_invalid", "Manifesto inválido: " + "; ".join(errors[:5]))

    def save(self):
        """Valida, guarda a versão anterior em backup e só depois troca."""
        changed = {}
        for guid, rows in self.rows.items():
            data = json.dumps({"objects": rows}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            layout = self.find("layouts", source_layout_guid=guid) or {}
            name = f"{safe_name(guid)}-{hashlib.sha256(data).hexdigest()[:16]}.json"
            if layout.get("objects_file") != name:
                changed[guid] = layout, name, data
        self.check([row for guid in changed for row in self.rows[guid]])
        for guid, (layout, name, data) in changed.items():
            write_atomic(self.internal / "layouts" / name, data)
            layout.update(objects_file=name, unresolved_objects=sum(o["status"] == "unresolved" for o in self.rows[guid]))
        self._save_manifest()

    def _save_manifest(self):
        data, previous = as_json(self.manifest), None
        if self.manifest_path.exists():
            previous = self.manifest_path.read_bytes()
            if previous == data:
                return
            write_atomic(backup_path(self.internal / "backups", "manifest", ".json"), previous)
            keep = max(3, min(KEEP_BACKUPS, MAX_BACKUP_BYTES // len(previous)))
            for old in self.backups()[:-keep]:
                discard(old)
        write_atomic(self.manifest_path, data)
        if previous:
            self._retire(previous)

    def _retire(self, previous):
        """Os objetos de versões anteriores ficam enquanto houver uma cópia de segurança que precise deles."""
        folder, used = self.internal / "layouts", {row.get("objects_file") for row in self.manifest["layouts"]}
        for name in {row.get("objects_file") for row in json.loads(previous)["layouts"]} - used - {None}:
            with contextlib.suppress(OSError):
                os.utime(folder / name)  # é a partir de agora que deixa de fazer falta
        oldest = min(b.stat().st_mtime for b in self.backups())  # o relógio pode ter andado para trás
        for path in folder.glob("*.json"):
            with contextlib.suppress(OSError):
                if path.name not in used and path.stat().st_mtime < oldest - 1:
                    path.unlink()

    def check_files(self, contents=False):
        """contents: lê também cada ficheiro; o nome dele traz o hash do que lá deve estar."""
        for layout in self.manifest["layouts"]:
            if layout.get("objects_file"):
                path = self._objects_path(layout)
                if not path.is_file() or contents and hashlib.sha256(path.read_bytes()).hexdigest()[:16] not in path.name:
                    raise GraphicSyncError("objects_missing", f"Falta um ficheiro do projeto, ou está estragado: {path}")

    def _objects_path(self, layout):
        return self.internal / "layouts" / layout["objects_file"]

    def backups(self):
        return stamped(self.internal / "backups", "manifest")

    def restore_backup(self):
        backups = self.backups()
        if not backups:
            raise GraphicSyncError("no_backup", "Não há nenhum backup do manifesto.")
        problem = None
        for backup in reversed(backups):  # a mais recente a que não falte nada
            try:
                self.manifest = read_json(backup, "o backup")
                self.check(self.manifest.get("objects"))
                self._unpack()
                self.check_files(contents=True)
            except (GraphicSyncError, OSError) as exc:
                problem = problem or exc
                continue
            write_atomic(self.manifest_path, backup.read_bytes())
            backup.unlink()
            return
        raise GraphicSyncError("no_backup", f"Nenhuma cópia de segurança deste projeto está completa. {problem}")

    @contextlib.contextmanager
    def lock(self):
        """Um processo de cada vez; o sistema liberta o trinco se o processo morrer."""
        self.internal.mkdir(parents=True, exist_ok=True)
        with open(self.internal / "lock", "a+b") as file:
            try:
                if os.name == "nt":
                    import msvcrt
                    file.seek(0)
                    msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise GraphicSyncError("project_busy", "Outro processo está a usar este projeto.") from exc
            try:
                yield self
            finally:
                if os.name == "nt":
                    file.seek(0)
                    msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)

    # --- acesso ----------------------------------------------------------------

    def find(self, section, **keys):
        rows = self.objects(keys["source_layout_guid"]) if section == "objects" else self.manifest[section]
        for row in rows:
            if all(row.get(k) == v for k, v in keys.items()):
                return row
        return None

    def layout(self, guid):
        row = self.find("layouts", source_layout_guid=guid)
        if row is None:
            raise GraphicSyncError("layout_unknown", f"Layout desconhecido: {guid}")
        return row

    def instance(self, instance_id):
        row = self.find("instances", destination_instance_id=instance_id)
        if row is None:
            raise GraphicSyncError("instance_unknown", f"Instância desconhecida: {instance_id}")
        return row

    def objects(self, guid):
        if guid not in self.rows:
            layout = self.find("layouts", source_layout_guid=guid)
            if not layout or not layout.get("objects_file"):
                return []
            path = self._objects_path(layout)
            try:
                self.rows[guid] = read_json(path, "os objetos do Layout")["objects"]
            except GraphicSyncError as exc:
                if exc.code != "json_invalid":
                    raise
                replace(path, path.with_suffix(".estragado"))  # passa a faltar, e a janela oferece a reparação
                raise GraphicSyncError("objects_missing", f"Um ficheiro do projeto está estragado: {path}") from exc
        return sorted(self.rows[guid], key=lambda o: o["source_properties"]["z"])

    def overrides(self, instance_id):
        return [o for o in self.manifest["overrides"] if o["destination_instance_id"] == instance_id]

    # --- revisões de objetos -----------------------------------------------------

    def _revisions_path(self, guid):
        return self.internal / "objects" / f"{safe_name(guid)}.json"

    def revisions(self, guid):
        path = self._revisions_path(guid)
        return read_json(path, "as revisões do Layout") if path.exists() else {}

    def save_revisions(self, guid, items):
        """Junta as revisões novas e esquece as que já nada referencia."""
        needed = {o["source_hash"] for o in self.objects(guid)} | set(items)
        for instance in self.manifest["instances"]:
            if instance["source_layout_guid"] == guid:
                needed |= {a["source_hash"] for a in instance.get("applied_objects", [])}
        for path in (self.internal / "plans").glob(f"*{REFERENCES}"):
            needed |= set(read_json(path, "as versões do plano").get(guid, []))
        merged = {k: v for k, v in {**self.revisions(guid), **items}.items() if k in needed}
        write_json(self._revisions_path(guid), merged)
        used = {(v.get("fill") or {}).get("image") for v in merged.values()}
        for path in (self.root / self.images_directory(guid)).glob("*.png"):
            if path.name not in used:
                discard(path)

    # --- imagens -----------------------------------------------------------------

    def images_directory(self, guid):
        return f"exports/images/{safe_name(guid)}"

    def save_images(self, guid, images):
        """O nome vem do conteúdo: uma imagem que já existe não precisa de ser escrita."""
        for name, pixels in images.items():
            path = self.root / self.images_directory(guid) / name
            if not path.exists():
                write_atomic(path, png(*pixels))
