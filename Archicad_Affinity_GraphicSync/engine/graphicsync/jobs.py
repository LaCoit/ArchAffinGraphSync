"""Processa jobs do Add-On (specs/job-contract.md)."""
import hashlib
import os
import traceback
from pathlib import Path, PurePosixPath, PureWindowsPath

from . import GraphicSyncError, views
from .matching import match_objects
from .pdf_scene import object_hash, read_scene, scene_hash
from .store import REFERENCES, Project, read_json, safe_name, write_atomic, write_json

PROTOCOL = "0.4"
MAX_PDF_BYTES = 512 * 1024 * 1024
PAGE_TOLERANCE_MM = 1.0
JOB_FIELDS = {
    "job_id": str, "project_id": str, "archicad_version": str,
    "project_directory": str, "staging_directory": str, "published_layouts": list,
}
LAYOUT_FIELDS = {
    "source_layout_guid": str, "source_layout_name": str, "output_file": str,
    "page_width_mm": (int, float), "page_height_mm": (int, float),
}


def check_fields(value, fields, what):
    if not isinstance(value, dict):
        raise GraphicSyncError("job_invalid", f"{what} tem de ser um objeto.")
    for name, kind in fields.items():
        if not isinstance(value.get(name), kind) or isinstance(value.get(name), bool) or value[name] == "":
            raise GraphicSyncError("job_invalid", f"{what}: campo '{name}' em falta ou inválido.")


def staged_file(staging, name):
    """Resolve um ficheiro do job sem deixar sair da pasta de staging."""
    for flavour in (PurePosixPath(name), PureWindowsPath(name)):
        if flavour.is_absolute() or flavour.drive or ".." in flavour.parts:
            raise GraphicSyncError("path_unsafe", f"Caminho não permitido: {name}")
    path = staging
    for part in PureWindowsPath(name).parts:
        path = path / part
        if path.is_symlink():
            raise GraphicSyncError("path_unsafe", f"Links simbólicos não são permitidos: {name}")
    if not path.is_file():
        raise GraphicSyncError("pdf_missing", f"O PDF não foi publicado: {name}")
    if not path.resolve().is_relative_to(staging.resolve()):
        raise GraphicSyncError("path_unsafe", f"Caminho fora do staging: {name}")
    return path


def process_job(job_path, progress=None):
    """Valida, compara e aceita os PDFs de um job. Repetir o mesmo job não tem efeito."""
    job = read_json(job_path, "o job")
    if job.get("protocol_version") != PROTOCOL:
        raise GraphicSyncError("protocol_unsupported", f"Versão de protocolo não suportada: {job.get('protocol_version')}")
    if job.get("command") != "process_published_layouts":
        raise GraphicSyncError("job_invalid", "Comando desconhecido.")
    check_fields(job, JOB_FIELDS, "Job")
    for layout in job["published_layouts"]:
        if isinstance(layout, dict) and layout.get("source_layout_name") == "":
            layout["source_layout_name"] = str(layout.get("source_layout_id") or "") or "Sem nome"
        check_fields(layout, LAYOUT_FIELDS, "Layout")
    guids = [layout["source_layout_guid"] for layout in job["published_layouts"]]
    if not guids or len(set(guids)) < len(guids):
        raise GraphicSyncError("job_invalid", "O job não tem Layouts ou repete algum.")

    root, staging = Path(job["project_directory"]), Path(job["staging_directory"])
    if not root.is_dir() or not staging.is_dir():
        raise GraphicSyncError("path_missing", "A pasta do projeto ou de staging não existe.")
    if staging.is_symlink() or not staging.resolve().is_relative_to(root.resolve()):
        raise GraphicSyncError("path_unsafe", "O staging tem de estar dentro da pasta do projeto.")

    if not (os.path.samefile(staging, Path(job_path).parent) and os.path.samefile(root, staging.parent.parent)):
        raise GraphicSyncError("path_unsafe", "O job aponta para outra pasta.")

    project = Project(root)
    with project.lock():
        response_path = project.internal / "jobs" / f"{safe_name(job['job_id'])}.json"
        if response_path.exists():
            return read_json(response_path, "a resposta do job")
        if not project.manifest_path.exists():
            project.create(job["project_id"], job["archicad_version"])
        project.load()
        if project.manifest["project_id"] != job["project_id"]:
            raise GraphicSyncError("project_mismatch", "O job é de outro projeto Archicad.")

        response = {
            "protocol_version": PROTOCOL, "job_id": job["job_id"], "status": "success",
            "changed_layouts": [], "unchanged_layouts": [], "failed_layouts": [], "warnings": [], "errors": [],
        }
        for number, layout in enumerate(job["published_layouts"], 1):
            guid = layout["source_layout_guid"]
            if progress:
                progress(number, len(job["published_layouts"]), str(layout.get("source_layout_name") or ""))
            try:
                data = staged_file(staging, layout["output_file"])
                if data.stat().st_size > MAX_PDF_BYTES:
                    raise GraphicSyncError("pdf_too_large", "O PDF é demasiado grande.")
                changed, warnings = accept_layout(project, layout, data.read_bytes())
            except GraphicSyncError as exc:
                error = exc
            except OSError as exc:
                error = GraphicSyncError("file_error", f"Erro de ficheiro: {exc}")
            except Exception as exc:  # um PDF inesperado não pode parar o motor nem os outros Layouts
                traceback.print_exc()
                error = GraphicSyncError("unexpected", f"Erro inesperado ({type(exc).__name__}): {exc}")
            else:
                response["changed_layouts" if changed else "unchanged_layouts"].append(guid)
                response["warnings"] += [f"{layout['source_layout_name']}: {w}" for w in warnings]
                continue
            project.load()  # esquece o que tenha ficado a meio deste Layout
            response["failed_layouts"].append(guid)
            response["errors"].append({"code": error.code, "source_layout_guid": guid, "message": error.message})
        if response["failed_layouts"]:
            accepted = response["changed_layouts"] or response["unchanged_layouts"]
            response["status"] = "partial" if accepted else "failed"
        # Um job que falhou pode ser repetido com o mesmo ID; um que aplicou algo, não.
        if response["status"] != "failed":
            write_json(response_path, response)
        return response


def accept_layout(project, info, data):
    """Compara um PDF com o último aceite e atualiza o manifesto. Devolve (alterado, avisos)."""
    guid = info["source_layout_guid"]
    scene = read_scene(data)
    source_hash = scene_hash(scene)
    page = scene["page"]
    warnings = list(scene["warnings"])
    if (abs(page["width_mm"] - info["page_width_mm"]) > PAGE_TOLERANCE_MM
            or abs(page["height_mm"] - info["page_height_mm"]) > PAGE_TOLERANCE_MM):
        warnings.append(
            f"a folha do PDF tem {page['width_mm']:g} x {page['height_mm']:g} mm e o Layout "
            f"{info['page_width_mm']:g} x {info['page_height_mm']:g} mm; confirme a escala da publicação")

    layout = project.find("layouts", source_layout_guid=guid)
    previous_objects = project.objects(guid)
    unresolved = sum(o["status"] == "unresolved" for o in previous_objects)
    labels = {
        "source_layout_name": info["source_layout_name"],
        "source_layout_id": str(info.get("source_layout_id") or ""),
        "publisher_item_guid": info.get("publisher_item_guid") or None,
    }
    if layout and layout["source_hash"] == source_hash:
        layout.update(labels, status="unchanged")
        for item in previous_objects:
            if item["status"] in ("new", "changed"):
                item["status"] = "unchanged"
        drawings = info.get("drawings")
        if drawings is not None and views.clean(drawings) != layout.get("views", []):
            views.update_layout(project, layout, drawings)
        if unresolved:
            warnings.append(f"{unresolved} objetos continuam por resolver")
        project.save()
        return False, warnings
    if layout and (abs(layout["page_width_mm"] - page["width_mm"]) > PAGE_TOLERANCE_MM
                   or abs(layout["page_height_mm"] - page["height_mm"]) > PAGE_TOLERANCE_MM):
        warnings.append("o tamanho da folha mudou desde a última sincronização")

    revision = f"rev-{source_hash[:12]}"
    rows, ambiguous = match_rows(guid, previous_objects, scene["objects"], revision)
    if ambiguous and not in_use(project, guid):  # nada no Affinity a proteger: ficam os do PDF atual
        for item in previous_objects:
            item["status"] = "removed"
        rows, ambiguous = match_rows(guid, previous_objects, scene["objects"], revision)
    if ambiguous:
        warnings.append(f"{ambiguous} objetos com correspondência ambígua não serão atualizados")
    unconverted = sum(bool(needs_fallback(o)) for o in scene["objects"])
    if unconverted:
        warnings.append(f"{unconverted} objetos só existem no PDF (modos de fusão)")

    if layout is None:
        layout = {"source_layout_guid": guid}
        project.manifest["layouts"].append(layout)
    output = Path("exports") / f"{safe_name(guid)}.pdf"
    layout.update(
        labels, source_revision=revision, source_hash=source_hash,
        output_file_hash=hashlib.sha256(data).hexdigest(), metadata_hash=None,
        representation="hybrid" if unconverted else "editable_vector",
        status="changed" if previous_objects else "new", output_path=output.as_posix(),
        page_width_mm=page["width_mm"], page_height_mm=page["height_mm"],
        orientation="landscape" if page["width_mm"] > page["height_mm"] else "portrait", warnings=warnings)
    project.rows[guid] = rows
    views.update_layout(project, layout, info.get("drawings"))

    # O manifesto é o último a mudar: se algo falhar antes, repetir o job corrige.
    write_atomic(project.root / output, data)
    project.save_images(guid, scene["images"])
    project.save_revisions(guid, {o["source_hash"]: o["source_properties"] for o in rows})
    project.save()
    return True, warnings


def in_use(project, guid):
    """Verdadeiro se o Layout estiver, ou puder estar, nalgum documento: a última confirmação pode ter-se perdido."""
    return any(i["source_layout_guid"] == guid for i in project.manifest["instances"]) or any(
        guid in read_json(path, "as versões do plano") for path in (project.internal / "plans").glob(f"*{REFERENCES}"))


def needs_fallback(item):
    """Razões pelas quais o objeto não pode ser recriado como nó nativo."""
    if "unsupported" not in item and item["type"] in ("path", "text", "image"):
        return []
    return item.get("unsupported") or [item.get("reason", item["type"])]


def match_rows(guid, previous, items, revision):
    """Linhas `objects` do manifesto para a nova revisão, com IDs mantidos."""
    alive = {o["source_object_id"]: o for o in previous if o["status"] != "removed"}
    match = match_objects({k: o["source_properties"] for k, o in alive.items()}, items)
    used = {o["source_object_id"] for o in previous}
    rows, new, gone = [], set(match.new), {}
    for item in previous:
        if item["status"] == "removed":
            gone.setdefault(item["source_hash"], []).append(item["source_object_id"])

    def row(object_id, item, status):
        rows.append({
            "source_layout_guid": guid, "source_object_id": object_id, "source_parent_id": None,
            "source_hash": object_hash(item), "source_revision": revision, "status": status,
            "object_type": item["type"], "identity_method": "pdf_object_signature", "source_properties": item,
        })

    for index, item in enumerate(items):
        if index in match.pairs:
            object_id = match.pairs[index]
            same = object_hash(item) == alive[object_id]["source_hash"]
            row(object_id, item, "unchanged" if same else "changed")
        elif index in new and gone.get(object_hash(item)):  # voltou tal como era (uma camada desligada e ligada): é o mesmo
            row(gone[object_hash(item)].pop(0), item, "new")
        elif index in new:
            seed = f"{guid}|{object_hash(item)}"
            attempt = 0
            while (object_id := "obj-" + hashlib.sha256(f"{seed}|{attempt}".encode()).hexdigest()[:16]) in used:
                attempt += 1
            used.add(object_id)
            row(object_id, item, "new")
    # Por resolver: fica o conteúdo antigo, congelado, até o utilizador decidir.
    rows += [{**alive[i], "status": "unresolved"} for i in match.ambiguous_old]
    back = {o["source_object_id"] for o in rows}
    removed = [o for o in previous if o["status"] == "removed" and o["source_object_id"] not in back] + [alive[i] for i in match.removed]
    rows += [{**o, "status": "removed"} for o in removed]
    return rows, len(match.ambiguous_new)


def accept_ambiguous(project, guid):
    """Decisão do utilizador: os objetos por resolver saem e os do PDF atual entram como novos."""
    layout = project.layout(guid)
    pending = [o for o in project.objects(guid) if o["status"] == "unresolved"]
    if not pending:
        raise GraphicSyncError("nothing_to_resolve", "Este Layout não tem objetos por resolver.")
    data = (project.root / layout["output_path"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != layout["output_file_hash"]:
        raise GraphicSyncError("output_changed", "O PDF aceite foi alterado; publique de novo o Layout.")
    for item in pending:
        item["status"] = "removed"
    scene = read_scene(data)
    rows, ambiguous = match_rows(guid, project.objects(guid), scene["objects"], layout["source_revision"])
    if ambiguous:
        raise GraphicSyncError("still_ambiguous", "A resolução não foi possível.")
    project.rows[guid] = rows
    views.update_layout(project, layout, None)
    project.save_images(guid, scene["images"])
    project.save_revisions(guid, {o["source_hash"]: o["source_properties"] for o in rows})
    project.save()
    return len(pending)
