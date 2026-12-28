"""Estado do projeto em disco: manifesto, revisões de objetos, backups e trinco.

    graphicsync.manifest.json     estado aceite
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

SCHEMA_VERSION = "0.5"
STAMP_LENGTH = len("20261224T010203000004Z")
KEEP_BACKUPS = 30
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


def write_json(path, value):
    write_atomic(path, (json.dumps(value, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))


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
        self.save()

    def load(self):
        self.manifest = read_json(self.manifest_path, "o manifesto do projeto")
        self.check()
        return self

    def check(self):
        errors = validate(self.manifest)
        if errors:
            raise GraphicSyncError("manifest_invalid", "Manifesto inválido: " + "; ".join(errors[:5]))

    def save(self):
        """Valida, guarda a versão anterior em backup e só depois troca."""
        self.check()
        if self.manifest_path.exists():
            previous = self.manifest_path.read_bytes()
            write_atomic(backup_path(self.internal / "backups", "manifest", ".json"), previous)
            for old in self.backups()[:-KEEP_BACKUPS]:
                discard(old)
        write_json(self.manifest_path, self.manifest)

    def backups(self):
        return stamped(self.internal / "backups", "manifest")

    def restore_backup(self):
        backups = self.backups()
        if not backups:
            raise GraphicSyncError("no_backup", "Não há nenhum backup do manifesto.")
        self.manifest = read_json(backups[-1], "o backup")
        self.check()
        write_atomic(self.manifest_path, backups[-1].read_bytes())
        backups[-1].unlink()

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
        for row in self.manifest[section]:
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
        rows = [o for o in self.manifest["objects"] if o["source_layout_guid"] == guid]
        return sorted(rows, key=lambda o: o["source_properties"]["z"])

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
