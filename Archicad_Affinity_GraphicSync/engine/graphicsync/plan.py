"""Reconcilia o manifesto com o estado lido no Affinity e produz um plano.

O Adapter entrega `state.json` (o que está no documento) e recebe `plan.json` (o que
fazer). O motor nunca toca no documento; o Adapter nunca decide nada sozinho.
Formatos em specs/affinity-exchange.md.
"""
import uuid
from collections import Counter

from . import GraphicSyncError
from .jobs import needs_fallback
from .store import REFERENCES, discard, now, read_json, write_json

EXCHANGE_VERSION = "1"
KEEP_PLANS = 50

# Propriedade que o Adapter comunica -> propriedade da origem com que entra em conflito.
# Mover, rodar ou escalar no Affinity não toca na geometria (TESTED no 3.3.4): os dois somam-se.
LOCAL_TO_SOURCE = {
    "text.content": "text.content", "fill": "fill", "stroke": "stroke", "font": "font",
    "geometry": "geometry", "transform": None, "visibility": None, "opacity": None,
}
OVERRIDE_TYPES = {
    "text.content": "text", "fill": "fill", "stroke": "stroke", "font": "text", "geometry": "geometry",
    "transform": "transform", "visibility": "visibility", "opacity": "visibility",
}


def describe_object(item):
    content = (item or {}).get("source_properties")
    if content is None:
        return "Objeto"
    if content["type"] == "text":
        return f"Texto \"{' '.join(content['text'].split())[:60]}\""
    return "Imagem" if (content.get("fill") or {}).get("image") else "Desenho"


PROPERTY_NAMES = {"text.content": "o texto", "fill": "a cor", "stroke": "o traço", "font": "a letra",
                  "geometry": "a forma"}


def source_properties(item):
    """Divide o conteúdo de um objeto nas propriedades que podem ser alteradas em separado."""
    if item["type"] in ("path", "image"):
        return {"geometry": {"commands": item["commands"]}, "fill": item["fill"], "stroke": item["stroke"]}
    if item["type"] == "text":
        return {
            "text.content": item["text"], "fill": item["fill"],
            "font": {k: item[k] for k in ("font", "family", "size_mm")},
            "geometry": {k: item[k] for k in ("x", "y", "angle", "x_scale")},
            "leading": item.get("leading_mm"),
        }
    return {}


def check_state(state):
    def require(condition, detail):
        if not condition:
            raise GraphicSyncError("state_invalid", f"Estado do Affinity inválido: {detail}")

    require(state.get("state_version") == EXCHANGE_VERSION, "versão não suportada")
    document = state.get("document")
    require(isinstance(document, dict) and isinstance(document.get("persistent_uuid"), str)
            and document["persistent_uuid"], "documento sem UUID")
    require(isinstance(state.get("instances"), list), "falta a lista de instâncias")
    for instance in state["instances"]:
        require(isinstance(instance, dict) and isinstance(instance.get("objects"), list), "instância mal formada")
        for key in ("destination_instance_id", "source_layout_guid"):
            require(isinstance(instance.get(key), str) and instance[key], f"instância sem {key}")
        for item in instance["objects"]:
            require(isinstance(item, dict) and isinstance(item.get("source_object_id"), str)
                    and isinstance(item.get("applied_hash"), str)
                    and isinstance(item.get("changed", {}), dict), "objeto mal formado")


def same_path(a, b):
    """Compara caminhos do sistema onde corre o Affinity (Windows): sem maiúsculas nem tipo de barra."""
    return a.replace("\\", "/").casefold() == b.replace("\\", "/").casefold()


def find_document(project, state, document_path=None, change=None):
    """Linha do documento. Guardar Como mantém o UUID (TESTED no 3.3.4), por isso conta também o caminho.

    change: None, "moved" (mesmo documento noutro sítio) ou "copied" (cópia, já com instâncias próprias).
    """
    persistent = state["document"]["persistent_uuid"]
    path = state["document"].get("path") or document_path or None
    rows = [d for d in project.manifest["destination_documents"] if d["affinity_persistent_uuid"] == persistent]
    for row in rows:
        if same_path(row["document_path"] or "", path or ""):
            return row
    for row in rows:
        if row["document_path"] is None:  # criado pelo script e guardado depois
            row["document_path"] = path
            return row
    if rows and not path:
        raise GraphicSyncError("document_unsaved", "Guarde primeiro o documento Affinity.")
    if rows and change == "moved":
        if len(rows) > 1:
            known = {i["destination_instance_id"]: i["destination_document_id"] for i in project.manifest["instances"]}
            owners = {known.get(i["destination_instance_id"]) for i in state["instances"]}
            rows = [d for d in rows if d["destination_document_id"] in owners]
            if len(rows) != 1:
                raise GraphicSyncError("document_ambiguous", "Não é possível saber qual das cópias foi movida.")
        rows[0]["document_path"] = path
        return rows[0]
    if rows and change != "copied":
        raise GraphicSyncError("document_path_changed", "O documento Affinity mudou de nome ou de pasta.")
    if rows and any(project.find("instances", destination_instance_id=i["destination_instance_id"])
                    for i in state["instances"]):
        raise GraphicSyncError("copy_not_registered", "A cópia do documento ainda usa os IDs do original.")
    row = {"destination_document_id": f"doc-{uuid.uuid4().hex[:16]}",
           "affinity_persistent_uuid": persistent, "document_path": path}
    project.manifest["destination_documents"].append(row)
    return row


def plan_path(project, sync_id):
    return project.internal / "plans" / f"{sync_id}.json"


def make_plan(project, state, document_path=None, place=(), change=None):
    """Atualiza o manifesto com o que foi lido e devolve o plano (ainda por aplicar)."""
    check_state(state)
    document = find_document(project, state, document_path, change)
    project.manifest["affinity_version"] = state.get("affinity_version") or project.manifest["affinity_version"]
    sync_id = f"sync-{uuid.uuid4().hex}"
    plan = {
        "plan_version": EXCHANGE_VERSION, "sync_id": sync_id, "created_utc": now(),
        "document_uuid": document["affinity_persistent_uuid"], "project_directory": str(project.root),
        "destination_document_id": document["destination_document_id"],
        "instances": [], "conflicts": [], "warnings": [],
    }
    warn = plan["warnings"].append

    seen = {}
    for scanned in state["instances"]:
        seen.setdefault(scanned["destination_instance_id"], []).append(scanned)
    check_owner(project, document, [copies[0] for copies in seen.values() if len(copies) == 1])
    for instance_id, copies in seen.items():
        if len(copies) > 1:
            names = ", ".join(f"'{c.get('name') or '?'}'" for c in copies)
            warn(f"Há {len(copies)} cópias com o mesmo ID ({names}). Selecione a cópia no Affinity e use "
                 "'Registar cópia'. Nenhuma foi atualizada.")
            continue
        instance = adopt_instance(project, document, copies[0], warn)
        if instance:
            entry = plan_instance(project, instance, copies[0], plan)
            if entry:
                plan["instances"].append(entry)

    for instance in project.manifest["instances"]:
        if (instance["destination_document_id"] == document["destination_document_id"]
                and instance["destination_instance_id"] not in seen
                and instance["instance_state"] not in ("detached", "orphaned")):
            if instance["instance_state"] != "needs_relink":  # diz-se uma vez: pode ter sido apagada de propósito
                warn(f"A folha '{instance['instance_name']}' já não está no documento. Se a apagou de propósito, não é preciso fazer nada.")
            instance["instance_state"] = "needs_relink"

    for guid in place:
        plan["instances"].append(plan_new_instance(project, guid, warn))
    project.save()
    write_json(plan_path(project, sync_id), plan)
    # Se a confirmação se perder, o documento fica com estas versões: a base delas não se pode apagar.
    write_json(plan_path(project, sync_id).with_suffix(REFERENCES), {
        entry["source_layout_guid"]: sorted({o["hash"] for o in entry["operations"] if "hash" in o})
        for entry in plan["instances"]})
    plans = sorted(plan_path(project, "x").parent.glob("sync-*.json"), key=lambda p: p.stat().st_mtime_ns)
    for old in plans[:-KEEP_PLANS]:
        discard(old)
        discard(old.with_suffix(REFERENCES))
    return plan


def check_owner(project, document, instances):
    """Coladas de outro documento, ou cópias registadas e fechadas sem guardar: partilhar o ID misturava os dois."""
    owners = {i["destination_instance_id"]: i["destination_document_id"] for i in project.manifest["instances"]}
    here = document["destination_document_id"]
    found = [i for i in instances if owners.get(i["destination_instance_id"], here) != here]
    if found:
        names = ", ".join(f"'{i.get('name') or 'sem nome'}'" for i in found[:5]) + (f" e mais {len(found) - 5}" if len(found) > 5 else "")
        raise GraphicSyncError("instance_elsewhere", (
            f"A folha {names} é uma cópia de outro documento e ainda usa o ID dele." if len(found) == 1 else
            f"As folhas {names} são cópias de outro documento e ainda usam os IDs dele."),
            instances=[i["destination_instance_id"] for i in found])


def adopt_instance(project, document, scanned, warn):
    """Linha do manifesto para uma instância lida; regista cópias marcadas pelo Adapter."""
    instance_id, name = scanned["destination_instance_id"], scanned.get("name") or "sem nome"
    row = project.find("instances", destination_instance_id=instance_id)
    if row is None:
        origin_id = scanned.get("created_from_instance_id")
        origin = origin_id and project.find("instances", destination_instance_id=origin_id)
        if not origin or origin["source_layout_guid"] != scanned["source_layout_guid"]:
            warn(f"'{name}' tem um ID que este projeto não conhece; foi ignorada.")
            return None
        # O estado do original só vale para a cópia se ela for da mesma sincronização.
        same = scanned.get("last_sync_id") == origin.get("last_sync_id")
        row = {**origin, "destination_instance_id": instance_id, "created_from_instance_id": origin_id,
               "deleted_object_ids": list(origin.get("deleted_object_ids", [])),
               "applied_objects": [dict(a) for a in origin.get("applied_objects", [])] if same else [
                   {"source_object_id": o["source_object_id"], "source_hash": o["applied_hash"]} for o in scanned["objects"]],
               "last_sync_id": scanned.get("last_sync_id"), "instance_state": "linked"}
        project.manifest["instances"].append(row)
        project.manifest["overrides"] += [
            {**o, "destination_instance_id": instance_id} for o in project.overrides(origin_id)]
    if row["source_layout_guid"] != scanned["source_layout_guid"]:
        warn(f"'{name}' aponta para um Layout diferente do registado; foi ignorada.")
        return None
    row["instance_name"] = name
    row["destination_document_id"] = document["destination_document_id"]
    if row["instance_state"] in ("detached", "orphaned"):
        return None
    row["instance_state"] = "linked"
    return row


def read_local_changes(project, instance, scanned, blocked, warn):
    """Traduz o que o utilizador fez no Affinity em overrides e tombstones."""
    instance_id, guid = instance["destination_instance_id"], instance["source_layout_guid"]
    revisions = project.revisions(guid)
    present = {o["source_object_id"]: o for o in scanned["objects"]}
    deleted = [i for i in instance["deleted_object_ids"] if i not in present]  # voltou: já não está apagado
    applied = {a["source_object_id"] for a in instance["applied_objects"]}

    if scanned.get("last_sync_id") == instance["last_sync_id"]:
        deleted += sorted(applied - set(present) - set(deleted))
    elif applied - set(present) - set(deleted):
        warn(f"'{instance['instance_name']}' não está no estado da última sincronização (foi anulada ou não "
             "guardada). Os objetos em falta serão repostos, não tratados como apagados.")
    instance["deleted_object_ids"] = deleted

    known = {(o["source_object_id"], o["property"]): o for o in project.overrides(instance_id)}
    current = {}
    for object_id, item in present.items():
        if object_id in blocked:
            continue
        base = revisions.get(item["applied_hash"])
        for name, value in item.get("changed", {}).items():
            if name not in LOCAL_TO_SOURCE:
                warn(f"Alteração local desconhecida '{name}' em {object_id}; o objeto não será atualizado.")
                blocked.add(object_id)
                continue
            row = known.get((object_id, name))
            if row is None:
                source = LOCAL_TO_SOURCE[name]
                row = {"destination_instance_id": instance_id, "source_layout_guid": guid,
                       "source_object_id": object_id, "property": name, "override_type": OVERRIDE_TYPES[name],
                       "local_value": value, "base_source_hash": item["applied_hash"], "override_status": "active",
                       "source_value_at_override": source_properties(base).get(source) if base and source else None}
            elif row["local_value"] != value:
                row["local_value"] = value
                if row["override_status"] == "reset":
                    row["override_status"] = "active"  # voltou a mexer depois de pedir a reposição
            current[object_id, name] = row
    # Overrides de objetos apagados localmente guardam-se: um Restore pode precisar deles.
    kept = [row for key, row in known.items() if key not in current and (key[0] in deleted or key[0] in blocked)]
    project.manifest["overrides"] = [
        o for o in project.manifest["overrides"] if o["destination_instance_id"] != instance_id
    ] + kept + list(current.values())


def plan_instance(project, instance, scanned, plan):
    guid, instance_id = instance["source_layout_guid"], instance["destination_instance_id"]
    name = instance["instance_name"]

    def warn(message):
        plan["warnings"].append(message)

    for key, default in (("deleted_object_ids", []), ("applied_objects", []), ("last_sync_id", None)):
        instance.setdefault(key, default)
    ids = [o["source_object_id"] for o in scanned["objects"]]
    blocked = {i for i, count in Counter(ids).items() if count > 1}
    if blocked:
        warn(f"'{name}' tem {len(blocked)} objetos duplicados à mão com o mesmo ID; não serão atualizados.")
    source = project.objects(guid)
    by_id = {o["source_object_id"]: o for o in source}
    ours = by_id.keys() | {a["source_object_id"] for a in instance["applied_objects"]}
    foreign = set(ids) - ours
    if foreign:  # arrastados ou colados de outra folha: não são desta, não se mexe neles
        warn(f"'{name}' tem {len(foreign)} objetos que não são desta versão da folha (vieram de outra folha, ou de um documento antigo); ficaram como estão. Se não os quiser, apague-os.")
        scanned = {**scanned, "objects": [o for o in scanned["objects"] if o["source_object_id"] in ours]}
    read_local_changes(project, instance, scanned, blocked, warn)

    layout = project.layout(guid)
    if layout["status"] in ("removed", "orphaned"):
        instance["instance_state"] = "orphaned"
        warn(f"O Layout de '{name}' já não existe na origem; o conteúdo foi mantido.")
        return None

    present = {o["source_object_id"]: o for o in scanned["objects"]}
    revisions = known_revisions(project, guid, {o["applied_hash"] for o in scanned["objects"]})
    deleted = set(instance["deleted_object_ids"])
    overrides = {}
    for row in project.overrides(instance_id):
        overrides.setdefault(row["source_object_id"], []).append(row)

    operations, unresolved = [], 0
    live = [o for o in source if o["status"] != "removed"]
    placed = [o["source_object_id"] for o in live if o["source_object_id"] in present]
    previous = None  # último objeto da origem que já existe no destino, para inserir na ordem certa
    for item in live:
        object_id, content = item["source_object_id"], item["source_properties"]
        if item["status"] == "unresolved":
            unresolved += 1
        elif object_id in deleted or object_id in blocked:
            pass
        elif object_id not in present:
            if not needs_fallback(content):
                operations.append({"op": "create", "object_id": object_id, "hash": item["source_hash"],
                                   "after": previous, "source": content})
                previous = object_id
        else:
            for row in overrides.get(object_id, []):  # volta a "conflict" se o choque continuar
                if row["override_status"] in ("conflict", "orphaned"):
                    row["override_status"] = "active"
            operation = plan_update(plan, instance, item, present[object_id], revisions, overrides.get(object_id, []))
            if operation:
                operations.append(operation)
        if object_id in present:
            previous = object_id

    alive = {o["source_object_id"] for o in live}
    for object_id in present:
        if object_id in alive or object_id in blocked:
            continue
        local = overrides.get(object_id, [])
        dropped = any(row["override_status"] == "reset" for row in local)  # o utilizador aceitou que saia
        if not dropped:
            for row in local:
                row["override_status"] = "orphaned"
        if local and not dropped:
            plan["conflicts"].append(conflict(instance, by_id.get(object_id, {"source_object_id": object_id}), "removed", None, None))
            instance["instance_state"] = "conflict"
        else:
            operations.append({"op": "delete", "object_id": object_id})
    if unresolved:
        warn(f"'{name}': {unresolved} objetos por resolver ficaram como estavam.")

    # Do mesmo desenho só se avisa uma vez.
    order = plan_order(instance, scanned, placed, warn if instance["last_applied_source_hash"] != layout["source_hash"] else None)
    if not operations and order is None and scanned.get("last_sync_id") == instance["last_sync_id"]:
        if instance["last_applied_source_hash"] != layout["source_hash"] and not any(
                c["destination_instance_id"] == instance_id for c in plan["conflicts"]):
            instance["last_applied_source_hash"] = layout["source_hash"]
        return None
    return {
        "action": "update", "destination_instance_id": instance_id, "source_layout_guid": guid,
        "name": name, "source_hash": layout["source_hash"], "base_sync_id": scanned.get("last_sync_id"),
        "base_object_ids": ids, "operations": operations, "order": order, "object_order": list(by_id),
        "images": project.images_directory(guid), "views": view_objects(project, guid),
        "page": {"width_mm": layout["page_width_mm"], "height_mm": layout["page_height_mm"]},
    }


def view_objects(project, guid):
    """As vistas do Archicad no Layout e os objetos de cada uma, por ordem de pintura."""
    views = [{"id": v["view_id"], "name": v["name"], "objects": []} for v in project.layout(guid).get("views", [])]
    by_id = {v["id"]: v["objects"] for v in views}
    for item in project.objects(guid):
        if item["status"] != "removed" and item.get("source_view_id") in by_id:
            by_id[item["source_view_id"]].append(item["source_object_id"])
    return [v for v in views if v["objects"]]


def known_revisions(project, guid, needed):
    """Conteúdo de cada versão que o documento mostra.

    Até à 0.8.0, perder a confirmação de uma colocação apagava-as, e esses objetos nunca mais se
    atualizavam. Os planos antigos ainda trazem o conteúdo do que foi criado.
    """
    revisions = project.revisions(guid)
    if needed <= revisions.keys():
        return revisions
    for path in (project.internal / "plans").glob("sync-*.json"):
        for entry in read_json(path, "o plano")["instances"]:
            if entry["source_layout_guid"] == guid:
                revisions.update({o["hash"]: o["source"] for o in entry["operations"]
                                  if o["op"] == "create" and o["hash"] in needed})
    return revisions


def conflict(instance, item, name, source_value, local_value):
    return {"destination_instance_id": instance["destination_instance_id"],
            "instance_name": instance["instance_name"], "object_id": item["source_object_id"],
            "object_name": describe_object(item), "property_name": PROPERTY_NAMES.get(name), "property": name, "source_value": source_value, "local_value": local_value}


def plan_update(plan, instance, item, scanned, revisions, overrides):
    """Só as propriedades que mudaram na origem; um conflito bloqueia o objeto inteiro."""
    content = source_properties(item["source_properties"])
    resets = {LOCAL_TO_SOURCE[o["property"]] or o["property"]
              for o in overrides if o["override_status"] == "reset"}
    if scanned["applied_hash"] == item["source_hash"] and not resets:
        return None
    base = revisions.get(scanned["applied_hash"])
    if base is None:
        plan["warnings"].append(f"{item['source_object_id']}: revisão de base desconhecida; não será atualizado.")
        return None
    if needs_fallback(item["source_properties"]):
        plan["warnings"].append(f"{item['source_object_id']}: a versão nova só existe no PDF; ficou a anterior.")
        return None
    base = source_properties(base)
    changes = {k: v for k, v in content.items() if base.get(k) != v}
    clashes = []
    for row in overrides:
        name = LOCAL_TO_SOURCE[row["property"]]
        if row["override_status"] == "reset" or name not in changes:
            continue
        if row["source_value_at_override"] == content[name]:
            del changes[name]  # o utilizador já decidiu manter a versão local perante este valor
            row["override_status"] = "active"
        else:
            row["override_status"] = "conflict"
            clashes.append(conflict(instance, item, row["property"],
                                    content[name], row["local_value"]))
    if clashes:
        plan["conflicts"] += clashes
        instance["instance_state"] = "conflict"
        return None
    operation = {"op": "update", "object_id": item["source_object_id"], "hash": item["source_hash"],
                 "set": changes}
    if resets:
        operation["set"] = {**changes, **{k: content[k] for k in resets if k in content}}
        operation["reset"] = sorted(o["property"] for o in overrides if o["override_status"] == "reset")
        if "transform" in operation["reset"]:
            operation["current_geometry"] = content["geometry"]
    if "geometry" in operation["set"]:
        operation["previous_geometry"] = base["geometry"]
        operation["rule"] = (content["fill"] or {}).get("rule")  # um contorno que passa a vários precisa dela
    return operation


def plan_order(instance, scanned, source_order, warn):
    """Ordem nova dos objetos já colocados, ou None se não houver nada a mudar."""
    common = set(source_order)
    applied = [a["source_object_id"] for a in instance["applied_objects"] if a["source_object_id"] in common]
    current = [o["source_object_id"] for o in scanned["objects"] if o["source_object_id"] in common]
    known = set(applied)
    wanted = [i for i in source_order if i in known]
    if applied == wanted or len(set(current)) < len(current):
        return None
    if [i for i in current if i in known] != applied:
        if warn:
            warn(f"'{instance['instance_name']}': a ordem mudou na origem e também no Affinity; ficou a local.")
        return None
    return source_order


def plan_new_instance(project, guid, warn):
    layout = project.layout(guid)
    operations, skipped, previous, unresolved = [], 0, None, 0
    for item in project.objects(guid):
        unresolved += item["status"] == "unresolved"
        if item["status"] in ("removed", "unresolved"):
            continue
        if needs_fallback(item["source_properties"]):
            skipped += 1
            continue
        operations.append({"op": "create", "object_id": item["source_object_id"], "hash": item["source_hash"],
                           "after": previous, "source": item["source_properties"]})
        previous = item["source_object_id"]
    if unresolved:
        warn(f"'{layout['source_layout_name']}': faltam {unresolved} objetos por resolver. Use Decidir... na janela Graphic Sync.")
    if skipped:
        warn(f"'{layout['source_layout_name']}': {skipped} objetos só existem no PDF. "
             f"Pode ligar {layout['output_path']} por baixo.")
    return {
        "action": "create", "destination_instance_id": f"inst-{uuid.uuid4().hex[:16]}", "source_layout_guid": guid,
        "name": layout["source_layout_name"], "source_hash": layout["source_hash"], "base_sync_id": None,
        "base_object_ids": [], "operations": operations, "order": None,
        "object_order": [o["source_object_id"] for o in project.objects(guid)],
        "images": project.images_directory(guid), "views": view_objects(project, guid),
        "page": {"width_mm": layout["page_width_mm"], "height_mm": layout["page_height_mm"]},
    }


def confirm_plan(project, state, late=False):
    """Regista no manifesto os planos que o documento mostra terem sido aplicados.

    late: a confirmação chega depois de o utilizador ter podido editar; o que falta foi apagado por ele.
    """
    check_state(state)
    scanned = {i["destination_instance_id"]: i for i in state["instances"]}
    confirmed = []
    for sync_id in sorted({i.get("last_sync_id") for i in state["instances"]} - {None}):
        # O ID vem do documento: só serve para procurar entre os planos que existem.
        path = next((p for p in (project.internal / "plans").glob("sync-*.json") if p.stem == sync_id), None)
        if path is None:
            continue
        plan = read_json(path, "o plano")
        if plan["document_uuid"] != state["document"]["persistent_uuid"]:
            continue
        for entry in plan["instances"]:
            instance = scanned.get(entry["destination_instance_id"])
            if not project.find("layouts", source_layout_guid=entry["source_layout_guid"]):
                continue  # o projeto voltou a uma cópia de segurança anterior a esta folha
            if instance and instance.get("last_sync_id") == sync_id:
                row = project.find("instances", destination_instance_id=entry["destination_instance_id"])
                if row is None or row.get("last_sync_id") != sync_id:
                    plan["destination_document_id"] = planned_document(project, plan, state)
                    confirm_instance(project, plan, entry, instance, row, sync_id, late)
                    confirmed.append(entry["destination_instance_id"])
    if confirmed:
        prune_removed(project, {i["source_layout_guid"] for i in project.manifest["instances"]
                                if i["destination_instance_id"] in confirmed})
        project.manifest["last_sync_utc"] = now()
        project.save()
    return confirmed


def planned_document(project, plan, state):
    """ID do documento do plano. Falta no manifesto se este voltou a uma cópia de segurança anterior."""
    rows, path = project.manifest["destination_documents"], state["document"].get("path") or None
    if not project.find("destination_documents", destination_document_id=plan["destination_document_id"]):
        same = next((d for d in rows if d["affinity_persistent_uuid"] == plan["document_uuid"]
                     and same_path(d["document_path"] or "", path or "")), None)
        if same:
            return same["destination_document_id"]
        rows.append({"destination_document_id": plan["destination_document_id"],
                     "affinity_persistent_uuid": plan["document_uuid"], "document_path": path})
    return plan["destination_document_id"]


def confirm_instance(project, plan, entry, scanned, row, sync_id, late):
    instance_id, guid = entry["destination_instance_id"], entry["source_layout_guid"]
    if row is None:
        row = {"destination_instance_id": instance_id, "source_layout_guid": guid,
               "destination_document_id": plan["destination_document_id"], "instance_name": entry["name"],
               "instance_state": "linked", "created_from_instance_id": None, "placement_transform": None,
               "deleted_object_ids": []}
        project.manifest["instances"].append(row)
    present = {o["source_object_id"]: o["applied_hash"] for o in scanned["objects"]}
    expected = {o["object_id"]: o["hash"] for o in entry["operations"] if o["op"] != "delete"}
    missing = {k: v for k, v in expected.items() if k not in present}
    applied = {a["source_object_id"]: a["source_hash"] for a in row.get("applied_objects", [])}
    if late:
        # Também o que já lá estava antes deste plano: se falta agora, foi o utilizador que o apagou.
        dropped = {o["object_id"] for o in entry["operations"] if o["op"] == "delete"}
        missing.update({i: applied[i] for i in entry["base_object_ids"]
                        if i in applied and i not in present and i not in dropped})
        present.update(missing)
    elif missing:
        raise GraphicSyncError("apply_incomplete", f"'{entry['name']}': faltam {len(missing)} objetos do plano. "
                               "Anule a sincronização no Affinity e tente de novo.")
    # A ordem é a do plano: o PDF pode ter mudado entretanto, e a ordem nova ainda não está no documento.
    source = [o["source_object_id"] for o in project.objects(guid)]
    rank = {i: n for n, i in enumerate(entry.get("object_order") or source)}
    ours = rank.keys() | applied.keys() | expected.keys() | set(source)
    row["applied_objects"] = [{"source_object_id": i, "source_hash": h}
                              for i, h in sorted(present.items(), key=lambda kv: rank.get(kv[0], -1)) if i in ours]
    row["last_sync_id"] = sync_id
    if not any(c["destination_instance_id"] == instance_id for c in plan["conflicts"]):
        row["last_applied_source_hash"] = entry["source_hash"]
    done = {(o["object_id"], name) for o in entry["operations"] for name in o.get("reset", [])}
    project.manifest["overrides"] = [
        o for o in project.manifest["overrides"]
        if not (o["destination_instance_id"] == instance_id and (o["source_object_id"], o["property"]) in done)]


def prune_removed(project, guids):
    """Esquece objetos removidos na origem que nenhuma instância ainda mostra."""
    used = {(i["source_layout_guid"], a["source_object_id"])
            for i in project.manifest["instances"] for a in i.get("applied_objects", [])}
    used |= {(o["source_layout_guid"], o["source_object_id"]) for o in project.manifest["overrides"]}
    # Se voltarem no Archicad, continuam apagados no Affinity.
    used |= {(i["source_layout_guid"], o) for i in project.manifest["instances"] for o in i.get("deleted_object_ids", [])}
    for guid in guids:
        project.rows[guid] = [o for o in project.objects(guid) if o["status"] != "removed" or (guid, o["source_object_id"]) in used]


# --- decisões do utilizador -----------------------------------------------------------


def find_overrides(project, instance_id, object_id, name=None):
    project.instance(instance_id)
    rows = [o for o in project.overrides(instance_id)
            if o["source_object_id"] == object_id and name in (None, o["property"])]
    if not rows:
        raise GraphicSyncError("override_unknown", "Este objeto não tem alterações locais registadas.")
    return rows


def resolve_conflict(project, instance_id, object_id, keep, name=None):
    """keep='local' mantém a versão do Affinity perante a origem atual; 'source' aceita a origem."""
    rows = [o for o in find_overrides(project, instance_id, object_id, name)
            if o["override_status"] == "conflict" or o["override_status"] == "orphaned" and keep == "source"]
    if not rows:
        raise GraphicSyncError("no_conflict", "Este objeto não tem conflitos.")
    item = project.find("objects", source_layout_guid=rows[0]["source_layout_guid"], source_object_id=object_id)
    for row in rows:
        if keep == "source":
            row["override_status"] = "reset"
        else:
            source = LOCAL_TO_SOURCE[row["property"]]
            row.update(override_status="active", base_source_hash=item["source_hash"],
                       source_value_at_override=source_properties(item["source_properties"])[source])
    project.save()


def reset_override(project, instance_id, object_id, name=None):
    for row in find_overrides(project, instance_id, object_id, name):
        row["override_status"] = "reset"
    project.save()


def restore_deleted(project, instance_id, object_id):
    instance = project.instance(instance_id)
    if object_id not in instance["deleted_object_ids"]:
        raise GraphicSyncError("not_deleted", "Este objeto não está apagado nesta instância.")
    instance["deleted_object_ids"].remove(object_id)
    instance["applied_objects"] = [a for a in instance["applied_objects"] if a["source_object_id"] != object_id]
    project.save()


def detach(project, instance_id):
    project.instance(instance_id)["instance_state"] = "detached"
    project.save()
