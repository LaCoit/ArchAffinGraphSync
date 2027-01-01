"""Conversa com o Add-On e com o script do Affinity, por ficheiros na pasta do projeto.

    .staging/<job>/job.json      Add-On -> motor
    affinity/layouts.json        motor -> script: o que se pode colocar
    affinity/request.json        script -> motor: pedir um plano ou confirmar que foi aplicado
    affinity/reply.json          motor -> script, com o mesmo request_id
"""
import re
import shutil
import traceback
import uuid
from pathlib import Path

from . import GraphicSyncError, changes
from .jobs import PROTOCOL, process_job
from .pdf_scene import page_size
from .plan import confirm_plan, make_plan
from .sources import Sources, layout_guid, refresh, signature
from .store import Project, backup_path, discard, read_json, safe_name, stamped, write_atomic, write_json

KEEP_DOCUMENT_BACKUPS = 10
FAILED = "job.failed.json"
# Um ficheiro ocupado, ou um projeto por reparar: a culpa não é do que chegou, tenta-se outra vez.
PASSING = ("project_busy", "file_unreadable", "file_error", "project_broken")


def ordered(cards):
    """Pela ordem dos IDs do Archicad (A.2 antes de A.10); os PDFs sem ID, pelo nome."""
    def key(card):
        text = f"{card['id'] or ''}\0{card['name']}".casefold()
        return [(0, int(part)) if part.isdigit() else (1, part) for part in re.split(r"(\d+)", text)]
    return sorted(cards, key=key)


def write_layouts(project):
    write_json(project.root / "affinity" / "layouts.json", {"layouts": ordered(
        layout_card(layout) for layout in project.manifest["layouts"] if layout["status"] not in ("removed", "orphaned"))})


def layout_card(layout):
    """O que o script precisa de saber para propor um Layout e criar o documento com o tamanho dele."""
    return {"guid": layout["source_layout_guid"], "id": layout["source_layout_id"], "name": layout["source_layout_name"],
            "width_mm": layout["page_width_mm"], "height_mm": layout["page_height_mm"]}


def pending_jobs(root):
    jobs = [p for p in (Path(root) / ".staging").glob("*/job.json") if not (p.parent / FAILED).exists()]
    return sorted(jobs, key=lambda p: p.stat().st_mtime)


def broken_project(root):
    """Porque é que o projeto não se consegue ler, ou None."""
    if (root / "graphicsync.manifest.json").exists():
        try:
            Project(root).load().check_files()
        except GraphicSyncError as exc:
            return GraphicSyncError("project_broken", exc.message)
    return None


def run_job(path, progress=None):
    """Processa um job e arruma o staging. Um job falhado fica lá, marcado, para se poder ver porquê."""
    path = Path(path)
    staging = path.parent
    root = staging.parent.parent
    try:
        response = process_job(path, progress)
        errors = response["errors"]
        if response["status"] == "failed":
            if all(e["code"] in PASSING for e in errors):
                raise GraphicSyncError(errors[0]["code"], errors[0]["message"])
            if broken := broken_project(root):
                raise broken
    except GraphicSyncError as exc:
        if exc.code not in PASSING:
            if broken := broken_project(root):
                raise broken from exc
            write_json(staging / FAILED, {"code": exc.code, "message": exc.message})
        raise
    if response["status"] != "success":
        write_json(staging / FAILED, response)
    # Só se apaga o que tem a forma de um staging do próprio projeto.
    elif staging.parent.name == ".staging" and not staging.is_symlink():
        shutil.rmtree(staging, ignore_errors=True)
    if (root / "graphicsync.manifest.json").exists():
        write_layouts(Project(root).load())
    return response


def import_pdf(root, pdf, name=None, layout_id=""):
    """Publicação manual: o utilizador diz que este PDF é a versão atual do Layout `name`.

    Sem Add-On não há GUID do Archicad. A identidade é o nome, escolhido pelo utilizador, e só dentro
    deste projeto; mudar o nome cria outro Layout.
    """
    root, pdf = Path(root).resolve(), Path(pdf).resolve()
    name, seen = name or pdf.stem, signature(pdf)
    try:
        data = pdf.read_bytes()
    except OSError as exc:
        raise GraphicSyncError("file_unreadable", f"Não foi possível ler {pdf}: {exc}") from exc
    try:
        response = import_data(root, data, name, layout_id)
    except GraphicSyncError as exc:
        if exc.code not in PASSING:
            exc = broken_project(root) or exc
        if Project(root).manifest_path.exists():
            busy = exc.code in PASSING  # por ler: tenta-se outra vez
            Sources(root).record(name, pdf, None if busy else seen, error=None if busy else exc.message)
        raise exc
    error = "; ".join(e["message"] for e in response["errors"]) or None
    if Project(root).manifest_path.exists():
        busy = any(e["code"] in PASSING for e in response["errors"])
        Sources(root).record(name, pdf, None if busy else seen, None if error else data, None if busy else error)
    return response


def import_data(root, data, name, layout_id):
    width, height = page_size(data)
    project = Project(root)
    if project.manifest_path.exists():
        project_id = project.load().manifest["project_id"]
    else:
        project_id = str(uuid.uuid4())
    job_id = str(uuid.uuid4())
    staging = root / ".staging" / job_id
    staging.mkdir(parents=True)
    try:
        (staging / "layout.pdf").write_bytes(data)
        write_json(staging / "job.json", {
            "protocol_version": PROTOCOL, "command": "process_published_layouts", "job_id": job_id,
            "project_id": project_id, "archicad_version": "30", "project_directory": str(root),
            "staging_directory": str(staging), "published_layouts": [{
                "source_layout_guid": layout_guid(project_id, name), "source_layout_name": name,
                "source_layout_id": layout_id, "output_file": "layout.pdf",
                "page_width_mm": width, "page_height_mm": height}]})
        return run_job(staging / "job.json")
    finally:
        # O original continua onde o utilizador o pôs: repetir é ler outra vez, não há nada a guardar aqui.
        shutil.rmtree(staging, ignore_errors=True)


def backup_document(project, path):
    """Cópia do ficheiro Affinity tal como está guardado. Devolve um aviso, ou None."""
    if not path:
        return "o documento ainda não foi guardado; não há cópia de segurança"
    source = Path(path)
    if not source.is_file():
        return "não foi possível fazer cópia de segurança do documento Affinity"
    folder = project.internal / "backups" / "affinity"
    folder.mkdir(parents=True, exist_ok=True)
    prefix = safe_name(str(source))
    try:
        shutil.copy2(source, backup_path(folder, prefix, source.suffix))
    except OSError as exc:
        return f"não foi possível fazer cópia de segurança do documento Affinity ({exc})"
    for old in stamped(folder, prefix)[:-KEEP_DOCUMENT_BACKUPS]:
        discard(old)
    return None


def write_previews(project, plan):
    """Uma imagem por instância já colocada, com o que o plano vai mudar. Substitui as anteriores."""
    folder = project.root / "affinity" / "preview"
    for old in folder.glob("inst-*.png"):
        discard(old)
    entries = [e for e in plan["instances"] if e["action"] == "update"]
    done = {e["destination_instance_id"] for e in entries}
    for item in plan["conflicts"]:  # uma instância só com conflitos não tem entrada no plano
        if item["destination_instance_id"] not in done:
            done.add(item["destination_instance_id"])
            row = project.instance(item["destination_instance_id"])
            entries.append({"destination_instance_id": row["destination_instance_id"], "name": row["instance_name"],
                            "source_layout_guid": row["source_layout_guid"], "operations": []})
    previews = []
    for entry in entries:
        found = changes.for_plan(project, plan, entry)
        if not any(found.values()):
            continue
        # Nome novo de cada vez: a imagem anterior pode continuar aberta no Affinity.
        path = folder / f"{safe_name(entry['destination_instance_id'])}-{plan['sync_id'][-8:]}.png"
        write_atomic(path, changes.preview(changes.layout_pdf(project, entry["source_layout_guid"]), found))
        previews.append({"name": entry["name"], "file": path.relative_to(project.root).as_posix(),
                         "summary": changes.summary(found)})
    return previews


def handle_request(root, request):
    project = Project(root)
    with project.lock():
        project.load()
        state = request.get("state")
        if not isinstance(state, dict):
            raise GraphicSyncError("request_invalid", "Pedido sem estado do documento.")
        if request.get("action") == "confirm":
            return {"confirmed": confirm_plan(project, state)}
        if request.get("action") not in ("plan", "preview"):
            raise GraphicSyncError("request_invalid", "Pedido desconhecido.")
        place = request.get("place") or []
        if not isinstance(place, list) or not all(isinstance(guid, str) for guid in place):
            raise GraphicSyncError("request_invalid", "Lista de Layouts a colocar inválida.")
        # O que o documento mostra como aplicado conta, mesmo que a confirmação anterior se tenha perdido.
        confirm_plan(project, state, late=True)
        plan = make_plan(project, state, place=place, change=request.get("document_change"))
        if request["action"] == "preview":
            return {"previews": write_previews(project, plan), "warnings": plan["warnings"]}
        path, updates = state["document"].get("path"), any(e["action"] == "update" for e in plan["instances"])
        if plan["instances"] and (path or updates):  # um documento acabado de criar ainda não tem o que copiar
            problem = backup_document(project, path)
            if problem:
                plan["warnings"].append(problem)
        return {"plan": plan}


def answer_request(root):
    """Responde ao pedido pendente do script, se houver um novo. Devolve a resposta ou None."""
    folder = Path(root) / "affinity"
    if not (folder / "request.json").exists():
        return None
    try:
        request = read_json(folder / "request.json", "o pedido do Affinity")
    except GraphicSyncError:
        return None  # apanhado a meio da escrita: fica para a próxima volta
    request_id = request.get("request_id")
    if not isinstance(request_id, str) or not request_id:
        return None
    reply_path = folder / "reply.json"
    if reply_path.exists():
        try:
            if read_json(reply_path, "a resposta anterior").get("request_id") == request_id:
                return None
        except GraphicSyncError:
            pass
    try:
        # O PDF pode ter sido exportado há um segundo: quem sincroniza quer sempre o mais recente.
        warnings = refresh(root, import_pdf)[1] if request.get("action") in ("plan", "preview") else []
        reply = handle_request(root, request)
        reply.get("plan", reply).setdefault("warnings", []).extend(warnings)
    except GraphicSyncError as exc:
        reply = {"error": {"code": exc.code, "message": exc.message, **exc.details}}
    except Exception as exc:  # sem resposta, o script ficava parado até ao limite de tempo
        traceback.print_exc()
        reply = {"error": {"code": "unexpected", "message": f"Erro no motor ({type(exc).__name__}): {exc}"}}
    reply = {"request_id": request_id, **reply}
    write_json(reply_path, reply)
    return reply
