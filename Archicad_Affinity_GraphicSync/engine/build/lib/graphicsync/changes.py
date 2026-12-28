"""O que mudou: em dados, para ler, e numa imagem da folha com as alterações marcadas."""
import copy

import pypdfium2.raw as c

from . import GraphicSyncError
from .jobs import needs_fallback
from .matching import match_objects
from .merging import clusters
from .pdf_scene import MM, object_hash, open_pdf, read_scene
from .raster import png
from .visual import scene_to_pdf

# Cada tipo tem cor e sinal: a imagem lê-se também sem distinguir as cores.
MARKS = {
    "new": ("+", "novos", [0, 140, 60]), "changed": ("~", "alterados", [225, 110, 0]),
    "removed": ("-", "apagados", [215, 20, 30]), "conflict": ("!", "conflitos", [130, 0, 190]),
}
PREVIEW_DPI = 150
MAX_SIDE = 6000         # píxeis
AROUND = 3.0            # mm entre o que mudou e a caixa que o assinala
MIN_LINE = 0.35         # mm: uma linha fina alterada tem de se ver
MAX_LISTED = 200


# --- cálculo -------------------------------------------------------------------------


def between_scenes(old, new):
    match = match_objects({str(i): o for i, o in enumerate(old["objects"])}, new["objects"])
    before = {int(k): n for n, k in match.pairs.items()}
    pairs = [(old["objects"][i], new["objects"][n]) for i, n in sorted(before.items(), key=lambda kv: kv[1])]
    return {
        "new": [(None, new["objects"][n]) for n in match.new],
        "changed": [(a, b) for a, b in pairs if object_hash(a) != object_hash(b)],
        "removed": [(old["objects"][int(i)], None) for i in match.removed],
        "conflict": [(None, new["objects"][n]) for n in match.ambiguous_new],
    }


def for_instance(project, instance):
    """O que a próxima sincronização traz a esta instância, segundo o manifesto (sem ler o documento)."""
    guid = instance["source_layout_guid"]
    revisions = project.revisions(guid)
    applied = {a["source_object_id"]: a["source_hash"] for a in instance.get("applied_objects", [])}
    gone = set(instance.get("deleted_object_ids", []))
    local = {}
    for row in project.overrides(instance["destination_instance_id"]):
        local.setdefault(row["source_object_id"], set()).add(row["override_status"])
    result = {kind: [] for kind in MARKS}
    for row in project.objects(guid):
        object_id, item = row["source_object_id"], row["source_properties"]
        if row["status"] == "removed":
            if object_id in applied and object_id not in gone:
                # Saiu da origem mas o utilizador mexeu-lhe: só sai se ele decidir.
                kept = object_id in local and "reset" not in local[object_id]
                result["conflict" if kept else "removed"].append((item, None))
        elif row["status"] == "unresolved" or "conflict" in local.get(object_id, ()):
            result["conflict"].append((None, item))
        elif object_id in gone or needs_fallback(item):
            continue
        elif object_id not in applied:
            result["new"].append((None, item))
        elif applied[object_id] != row["source_hash"]:
            result["changed"].append((revisions.get(applied[object_id]), item))
    return result


def for_plan(project, plan, entry):
    """O que este plano faz a uma instância."""
    guid = entry["source_layout_guid"]
    revisions = project.revisions(guid)
    rows = {o["source_object_id"]: o["source_properties"] for o in project.objects(guid)}
    instance = project.find("instances", destination_instance_id=entry["destination_instance_id"]) or {}
    applied = {a["source_object_id"]: a["source_hash"] for a in instance.get("applied_objects", [])}
    result = {kind: [] for kind in MARKS}
    for operation in entry["operations"]:
        object_id = operation["object_id"]
        item, before = rows.get(object_id), revisions.get(applied.get(object_id))
        if operation["op"] == "create":
            result["new"].append((None, operation["source"]))
        elif operation["op"] == "update" and item:
            result["changed"].append((before, item))
        elif operation["op"] == "delete" and (item or before):
            result["removed"].append((item or before, None))
    clashes = dict.fromkeys(c["object_id"] for c in plan["conflicts"]  # um objeto pode ter vários conflitos
                            if c["destination_instance_id"] == entry["destination_instance_id"])
    result["conflict"] = [(None, rows[object_id]) for object_id in clashes if object_id in rows]
    return result


def counts(changes):
    return {kind: len(pairs) for kind, pairs in changes.items()}


def differences(before, after):
    """Nomes do que mudou entre duas versões do mesmo objeto."""
    if before is None:
        return []
    names = {"text": "text", "font": "font", "family": "font", "size_mm": "font", "leading_mm": "font", "fill": "fill", "stroke": "stroke",
             "commands": "geometry", "x": "geometry", "y": "geometry", "angle": "geometry", "x_scale": "geometry"}
    return sorted({name for key, name in names.items() if before.get(key) != after.get(key)})


def pending(project):
    """Uma linha por instância ligada: (instância, alterações por trazer)."""
    return [(i, for_instance(project, i)) for i in project.manifest["instances"]
            if i["instance_state"] in ("linked", "conflict")]


def describe(changes):
    """Resumo para um programa: contagens e uma linha por objeto, com a posição na folha em mm."""
    listed = []
    for kind, pairs in changes.items():
        for before, after in pairs:
            item = after or before
            row = {"change": kind, "type": item["type"], "bounds_mm": [round(v, 1) for v in item["bounds"]]}
            if item["type"] == "text":
                row["text"] = item["text"]
                if before and after and before["text"] != after["text"]:
                    row["previous_text"] = before["text"]
            if kind == "changed":
                row["properties"] = differences(before, after)
            listed.append(row)
    # Os textos primeiro: são o que uma pessoa reconhece.
    listed.sort(key=lambda row: row["type"] != "text")
    return {"counts": counts(changes), "objects": listed[:MAX_LISTED], "not_listed": max(0, len(listed) - MAX_LISTED)}


def summary(changes):
    parts = [f"{len(changes[kind])} {name}" for kind, (_, name, _) in MARKS.items() if changes[kind]]
    return ", ".join(parts) or "nada mudou"


# --- imagem ----------------------------------------------------------------------------


def tinted(item, colour):
    """O objeto na cor da alteração: cheio translúcido, linhas opacas e nunca finas de mais."""
    item = copy.deepcopy(item)
    item.pop("clip", None)
    if item["type"] == "text":
        item["fill"]["rgba"] = [*colour, 255]
        return item
    if "commands" not in item:
        return None
    if item["fill"]:
        item["fill"] = {"rgba": [*colour, 70], "rule": item["fill"].get("rule", "nonzero")}
    if item["stroke"]:
        item["stroke"].update(rgba=[*colour, 255], width_mm=max(item["stroke"]["width_mm"], MIN_LINE))
    return {**item, "type": "path"}


def rectangle(box, colour, width=0.0, fill=None):
    x0, y0, x1, y1 = box
    return {"type": "path", "bounds": list(box), "fill": fill and {"rgba": fill, "rule": "nonzero"},
            "commands": [["M", x0, y0], ["L", x1, y0], ["L", x1, y1], ["L", x0, y1], ["Z"]],
            "stroke": width and {"rgba": [*colour, 255], "width_mm": width, "cap": "butt", "join": "miter",
                                 "dash_mm": [], "dash_phase_mm": 0} or None}


def words(text, x, y, size, colour):
    return {"type": "text", "text": text, "x": x, "y": y, "angle": 0, "x_scale": 1.0, "size_mm": size,
            "fill": {"rgba": [*colour, 255]}, "stroke": None, "bounds": [x, y - size, x, y]}


def overlay(changes, page):
    """Cena só com as marcas, para desenhar por cima da folha."""
    width, height = page
    unit = max(width, height) / 420          # marcas legíveis em qualquer formato
    objects, notes = [], []
    for kind, (sign, _, colour) in MARKS.items():
        items = [after or before for before, after in changes[kind]]
        objects += [shape for item in items if (shape := tinted(item, colour))]
        wide = [{"bounds": [b[0] - AROUND * unit, b[1] - AROUND * unit, b[2] + AROUND * unit, b[3] + AROUND * unit]}
                for b in (item["bounds"] for item in items)]
        for group in clusters(wide):
            boxes = [item["bounds"] for item in group]
            box = [max(1, min(b[0] for b in boxes)), max(1, min(b[1] for b in boxes)),
                   min(width - 1, max(b[2] for b in boxes)), min(height - 1, max(b[3] for b in boxes))]
            if box[0] >= box[2] or box[1] >= box[3]:
                continue  # fora da folha
            notes.append(rectangle(box, colour, 0.6 * unit))
            # Por cima da caixa, para não tapar o desenho; por baixo, se estiver no topo da folha.
            y = box[1] - 1.2 * unit if box[1] > 8 * unit else box[3] + 5.5 * unit
            notes.append(words(sign, box[0], y, 7 * unit, colour))
    legend = [f"{sign} {len(changes[kind])} {name}" for kind, (sign, name, _) in MARKS.items() if changes[kind]]
    notes.append(rectangle([2 * unit, 2 * unit, (12 + 34 * max(1, len(legend))) * unit, 11 * unit], [90, 90, 90],
                           0.3 * unit, [255, 255, 255, 255]))
    x = 5 * unit
    for (kind, (_, _, colour)) in MARKS.items():
        if changes[kind]:
            notes.append(words(legend.pop(0), x, 8.2 * unit, 5 * unit, colour))
            x += 34 * unit
    if x == 5 * unit:
        notes.append(words("nada mudou", x, 8.2 * unit, 5 * unit, [90, 90, 90]))
    return {"page": {"width_mm": width, "height_mm": height}, "objects": [*objects, *notes]}


def preview(data, changes, dpi=PREVIEW_DPI):
    """PNG da folha em tons claros, com as alterações por cima."""
    document = open_pdf(data)
    try:
        page = document[0]
        width_pt, height_pt = page.get_size()
        scale = min(dpi / 72, MAX_SIDE / max(width_pt, height_pt))
        marks = open_pdf(scene_to_pdf(overlay(changes, (width_pt * MM, height_pt * MM))))
        try:
            bitmap = page.render(scale=scale, rev_byteorder=True, force_bitmap_format=c.FPDFBitmap_BGRA)
            pale = bytes(255 - (255 - v) * 45 // 100 for v in range(256))
            pixels = bytes(bitmap.buffer).translate(pale)
            bitmap.buffer[:] = pixels
            sheet = marks[0]  # guardar a referência: sem ela o PDFium liberta a página a meio
            c.FPDF_RenderPageBitmap(bitmap.raw, sheet.raw, 0, 0, bitmap.width, bitmap.height, 0,
                                    c.FPDF_REVERSE_BYTE_ORDER)
            raw, stride = bytearray(bitmap.buffer), bitmap.stride
            size = bitmap.width, bitmap.height
        finally:
            marks.close()
    finally:
        document.close()
    raw[3::4] = b"\xff" * len(raw[3::4])
    if stride != size[0] * 4:
        raw = b"".join(raw[y * stride:y * stride + size[0] * 4] for y in range(size[1]))
    return png(*size, bytes(raw))


def layout_pdf(project, guid):
    path = project.root / project.layout(guid)["output_path"]
    try:
        return path.read_bytes()
    except OSError as exc:
        raise GraphicSyncError("file_unreadable", f"Não foi possível ler {path}: {exc}") from exc


def compare(old, new):
    """Alterações entre dois PDFs de uma página."""
    return between_scenes(read_scene(old), read_scene(new))
