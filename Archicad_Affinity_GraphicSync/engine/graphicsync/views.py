"""Atribui cada objeto de uma folha à vista do Archicad (Drawing) a que pertence.

O PDF não diz que vista desenhou o quê. O Add-On envia o nome e a moldura de cada uma, e o Archicad pinta-as uma a
seguir à outra: procura-se a divisão da ordem de pintura em troços seguidos que melhor respeita as molduras. Um grupo
é sempre um troço seguido, por isso agrupar nunca muda o que se vê. O que fica de fora é da folha (carimbo, textos).
"""
import math

TOLERANCE_MM = 1.0
OUTSIDE = 1.0   # estar numa vista cuja moldura não contém o objeto
LOOSE = 0.6     # ficar solto apesar de caber numa vista
LARGER = 0.05   # caber também numa vista mais pequena, posta por cima


def clean(drawings):
    """As vistas que se podem usar, com nomes que não se repetem. O que vier estragado é ignorado: só serve para agrupar."""
    found, names = [], {}
    for item in drawings if isinstance(drawings, list) else []:
        box = item.get("bounds_mm") if isinstance(item, dict) else None
        if not (isinstance(box, list) and len(box) == 4 and isinstance(item.get("guid"), str) and item["guid"]
                and all(isinstance(v, (int, float)) and math.isfinite(v) for v in box) and box[0] < box[2] and box[1] < box[3]):
            continue
        if any(v["view_id"] == item["guid"] for v in found):
            continue
        name = " ".join(str(item.get("name") or "").split())[:120] or "Vista"
        names[name] = names.get(name, 0) + 1
        found.append({"view_id": item["guid"], "name": name if names[name] == 1 else f"{name} ({names[name]})",
                      "bounds_mm": [round(v, 3) for v in box]})
    return found


def assign(boxes, views):
    """Para cada caixa, por ordem de pintura, o view_id ou None."""
    if not boxes or not views:
        return [None] * len(boxes)
    views = paint_order(boxes, views)
    if not views:
        return [None] * len(boxes)
    frames = [v["bounds_mm"] for v in views]
    by_size = sorted(range(len(frames)), key=lambda i: area(frames[i]))
    # Estados pela ordem de pintura: solto, vista 0, solto, vista 1, solto... Só se avança, nunca se volta atrás.
    states = range(2 * len(frames) + 1)
    best, back = [0.0] * len(states), []
    for box in boxes:
        inside = [contains(frame, box) for frame in frames]
        smallest = next((i for i in by_size if inside[i]), None)
        came, costs, cheapest = [], [], 0
        for state in states:
            if best[state] < best[cheapest]:
                cheapest = state
            came.append(cheapest)
            view = state // 2
            if state % 2 == 0:
                own = 0.0 if smallest is None else LOOSE
            else:
                own = OUTSIDE if not inside[view] else 0.0 if view == smallest else LARGER
            costs.append(best[cheapest] + own)
        back.append(came)
        best = costs
    state, result = min(states, key=best.__getitem__), []
    for came in reversed(back):
        result.append(views[state // 2]["view_id"] if state % 2 else None)
        state = came[state]
    return result[::-1]


def paint_order(boxes, views):
    """As vistas pela ordem em que foram pintadas. A que o Archicad indica (sortIndex) não é essa (TESTED no 30)."""
    by_size, places = sorted(views, key=lambda v: area(v["bounds_mm"])), {}
    for index, box in enumerate(boxes):
        view = next((v for v in by_size if contains(v["bounds_mm"], box)), None)
        if view:
            places.setdefault(view["view_id"], []).append(index)
    found = [v for v in views if v["view_id"] in places]
    return sorted(found, key=lambda v: places[v["view_id"]][len(places[v["view_id"]]) // 2])


def area(box):
    return (box[2] - box[0]) * (box[3] - box[1])


def contains(frame, box):
    return (frame[0] - TOLERANCE_MM <= box[0] and frame[1] - TOLERANCE_MM <= box[1]
            and box[2] <= frame[2] + TOLERANCE_MM and box[3] <= frame[3] + TOLERANCE_MM)


def update_layout(project, layout, drawings):
    """Guarda as vistas e a quem pertence cada objeto. Sem a lista do Add-On, fica o que já se sabia."""
    if drawings is not None:
        layout["views"] = clean(drawings)
    objects = project.objects(layout["source_layout_guid"])
    for item in objects:
        item["source_view_id"] = None
    rows = [o for o in objects if o["status"] not in ("removed", "unresolved")]
    for row, view in zip(rows, assign([o["source_properties"]["bounds"] for o in rows], layout.get("views", []))):
        row["source_view_id"] = view
