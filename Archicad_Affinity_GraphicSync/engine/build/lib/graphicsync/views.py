"""Atribui cada objeto de uma folha à vista do Archicad (Drawing) a que pertence.

O PDF não diz que vista desenhou o quê. O Add-On envia o nome e a moldura de cada uma, e o Archicad pinta-as uma a
seguir à outra: procura-se a divisão da ordem de pintura em troços seguidos que melhor respeita as molduras. Um grupo
é sempre um troço seguido, por isso agrupar nunca muda o que se vê. O que fica de fora é da folha (carimbo, textos).

Os títulos dos desenhos são pintados no fim de tudo. Passam para junto da sua vista só se nada pintado pelo meio lhes tocar.
"""
import math
import re

TOLERANCE_MM = 1.0
OUTSIDE = 1.0   # estar numa vista cuja moldura não contém o objeto
LOOSE = 0.6     # ficar solto apesar de caber numa vista
LARGER = 0.05   # caber também numa vista mais pequena, posta por cima
TITLE_GAP_MM = 40.0    # do título à moldura
TITLE_HEIGHT_MM = 15.0  # do nome às outras peças do título, para cima e para baixo
TITLE_SIDE_MM = 5.0    # o que o título pode passar dos lados da moldura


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


def plain(text):
    return " ".join(str(text or "").split()).casefold()


def titles(items, owners, views):
    """Para cada vista, o troço (início, fim) de objetos soltos que forma o título dela."""
    found, used = {}, set()
    for view in views:
        if view["view_id"] not in owners:
            continue
        left, top, right, bottom = view["bounds_mm"]
        # "Corte (2)" pode ser o nome dado por clean() à segunda vista chamada "Corte".
        names = {plain(view["name"]), plain(re.sub(r" \(\d+\)$", "", view["name"]))}

        def near(box, low, high):
            return left - TITLE_SIDE_MM <= box[0] and box[2] <= right + TITLE_SIDE_MM and low <= box[1] and box[3] <= high

        def distance(box):
            return max(box[1] - bottom, top - box[3])

        anchors = [i for i, item in enumerate(items) if owners[i] is None and i not in used and item.get("text")
                   and any(name in plain(item["text"]) for name in names)
                   and near(item["bounds"], -math.inf, math.inf) and -TOLERANCE_MM <= distance(item["bounds"]) <= TITLE_GAP_MM]
        if not anchors:
            continue
        anchor = min(anchors, key=lambda i: (plain(items[i]["text"]) not in names, distance(items[i]["bounds"])))
        box = items[anchor]["bounds"]

        def belongs(i):
            return (0 <= i < len(items) and owners[i] is None and i not in used
                    and near(items[i]["bounds"], box[1] - TITLE_HEIGHT_MM, box[3] + TITLE_HEIGHT_MM)
                    and distance(items[i]["bounds"]) >= -TOLERANCE_MM)
        start, end = anchor, anchor + 1
        while belongs(start - 1):
            start -= 1
        while belongs(end):
            end += 1
        used.update(range(start, end))
        found[view["view_id"]] = (start, end)
    return found


def touch(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def arrange(items, views):
    """(ordem, donos): os índices de `items` pela nova ordem de pintura e a vista de cada um, já com os títulos."""
    owners = assign([item["bounds"] for item in items], views)
    order = list(range(len(items)))
    for view, (start, end) in titles(items, owners, views).items():
        title = list(range(start, end))
        places = [k for k, i in enumerate(order) if owners[i] == view]
        first, after = places[0], places[-1] + 1
        now = order.index(start)
        between = order[after:now] if now >= after else order[now + len(title):first]
        if any(touch(items[i]["bounds"], items[k]["bounds"]) for i in title for k in between):
            continue
        rest = order[:now] + order[now + len(title):]
        target = after if now >= after else first - len(title)
        order = rest[:target] + title + rest[target:]
        for i in title:
            owners[i] = view
    return order, owners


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
    contents = [o["source_properties"] for o in rows]
    order, owners = arrange(contents, layout.get("views", []))
    places = [content["z"] for content in contents]
    for place, index in zip(places, order):
        contents[index]["z"] = place
        rows[index]["source_view_id"] = owners[index]
