"""Correspondência de objetos entre duas revisões do mesmo Layout.

Só aceita correspondências sem alternativa. O que sobra com mais de um candidato
fica por resolver e nunca é atualizado automaticamente.
"""
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass, field

from .pdf_scene import digest, object_hash

STYLE = ("fill", "stroke", "font", "size_mm", "angle", "x_scale", "unsupported", "sha256")


@dataclass
class Match:
    pairs: dict = field(default_factory=dict)        # índice novo -> id antigo
    new: list = field(default_factory=list)          # índices novos sem antecedente
    removed: list = field(default_factory=list)      # ids antigos que desapareceram
    ambiguous_old: list = field(default_factory=list)
    ambiguous_new: list = field(default_factory=list)


def anchor(item):
    if item["type"] == "text":
        return item["x"], item["y"]
    return item["bounds"][0], item["bounds"][1]


def style(item):
    return {k: item.get(k) for k in STYLE}


def shape_key(item):
    """Conteúdo e estilo, independentes da posição na folha."""
    ax, ay = anchor(item)
    key = {"type": item["type"], "style": style(item), "text": item.get("text")}
    if "commands" in item:
        # 0,01 mm: mover um objeto altera o último dígito dos pontos relativos.
        key["commands"] = [
            [cmd[0], *(round(v - (ax if i % 2 == 0 else ay), 2) + 0.0 for i, v in enumerate(cmd[1:]))]
            for cmd in item["commands"]]
    elif item["type"] != "text":
        b = item["bounds"]
        key["size"] = [round(b[2] - b[0], 2), round(b[3] - b[1], 2)]
    return digest(key)


def place_key(item):
    """Mesmo sítio e mesmo tipo; o conteúdo ou o estilo pode ter mudado."""
    return item["type"], *(round(v, 2) for v in anchor(item))


def overlap(a, b):
    """Área comum sobre área total das caixas, com folga mínima para linhas."""
    pad = 0.05
    w = min(a[2], b[2]) - max(a[0], b[0]) + 2 * pad
    h = min(a[3], b[3]) - max(a[1], b[1]) + 2 * pad
    if w <= 0 or h <= 0:
        return 0.0
    area = lambda r: (r[2] - r[0] + 2 * pad) * (r[3] - r[1] + 2 * pad)
    return w * h / (area(a) + area(b) - w * h)


def overlapping(old, new):
    """Pares do mesmo tipo com sobreposição >= 0,5.

    Com essa sobreposição, o centro de um está dentro da caixa do outro; ordenar os
    centros evita comparar todos com todos.
    """
    centres = sorted(((item["bounds"][0] + item["bounds"][2]) / 2, index) for index, item in new.items())
    for old_id, item in old.items():
        x0, _, x1, _ = item["bounds"]
        start = bisect_left(centres, (x0 - 0.1, -1))
        for centre, index in centres[start:]:
            if centre > x1 + 0.1:
                break
            if item["type"] == new[index]["type"] and overlap(item["bounds"], new[index]["bounds"]) >= 0.5:
                yield old_id, index


CROWD = 40_000  # pares de formas iguais a comparar um a um


def match_objects(old, new):
    """old: {id: objeto}; new: lista de objetos pela ordem de pintura."""
    result = Match()
    free_old = dict(sorted(old.items(), key=lambda kv: kv[1]["z"]))
    free_new = dict(enumerate(new))

    def accept(old_id, index):
        result.pairs[index] = old_id
        del free_old[old_id], free_new[index]

    def groups(key):
        table = defaultdict(lambda: ([], []))
        for old_id, item in free_old.items():
            table[key(item)][0].append(old_id)
        for index, item in free_new.items():
            table[key(item)][1].append(index)
        return [(o, n) for o, n in table.values() if o and n]

    # 1. Iguais. Cópias idênticas no mesmo sítio são indistinguíveis: valem pela ordem.
    for old_ids, indexes in groups(object_hash):
        if len(old_ids) == len(indexes):
            for pair in zip(old_ids, indexes):
                accept(*pair)

    # Cópias iguais entre si, no mesmo sítio, que mudaram todas da mesma forma (o Archicad desenha
    # algumas etiquetas duas vezes): também valem pela ordem.
    for old_ids, indexes in groups(place_key):
        if (len(old_ids) == len(indexes) > 1 and len({object_hash(old[i]) for i in old_ids}) == 1
                and len({object_hash(new[i]) for i in indexes}) == 1):
            for pair in zip(old_ids, indexes):
                accept(*pair)

    # Indícios locais: mesmo sítio ou sobreposição. Indícios de forma: igual noutro sítio.
    near_old, near_new = defaultdict(set), defaultdict(set)
    shape_old, shape_new = defaultdict(set), defaultdict(set)
    crowds = []
    local = [(o, n) for olds, news in groups(place_key) for o in olds for n in news]
    # Um texto que começa no mesmo ponto é o mesmo; os que só se sobrepõem a ele são outras palavras.
    begun = ({o for o, _ in local if old[o]["type"] == "text"}, {n for _, n in local if new[n]["type"] == "text"})
    crossed = [(o, n) for o, n in overlapping(free_old, free_new) if o not in begun[0] and n not in begun[1]]
    for old_id, index in [*local, *crossed]:
        near_old[old_id].add(index)
        near_new[index].add(old_id)

    # 2. Conjunto de formas iguais deslocado em bloco, sem indícios locais contrários.
    for old_ids, indexes in groups(shape_key):
        pairs = list(zip(sorted(old_ids, key=lambda i: anchor(old[i])),
                         sorted(indexes, key=lambda i: anchor(new[i]))))
        shifts = [(anchor(new[n])[0] - anchor(old[o])[0], anchor(new[n])[1] - anchor(old[o])[1])
                  for o, n in pairs]
        if (len(old_ids) == len(indexes) > 1
                and all(abs(a - b) <= 0.02 for s in shifts for a, b in zip(s, shifts[0]))
                and all(near_old[o] <= {n} and near_new[n] <= {o} for o, n in pairs)):
            for pair in pairs:
                accept(*pair)
            continue
        if len(old_ids) * len(indexes) > CROWD:  # milhares de símbolos iguais: os pares todos não cabiam na memória
            crowds.append((old_ids, indexes))
            continue
        for old_id in old_ids:
            for index in indexes:
                shape_old[old_id].add(index)
                shape_new[index].add(old_id)

    crowded_old, crowded_new = {o for c in crowds for o in c[0]}, {n for c in crowds for n in c[1]}

    # 3. Alterado no mesmo sítio: única hipótese local dos dois lados. Uma linha igual
    #    noutro lado da folha é coincidência comum; um texto igual não, e trava a decisão.
    for index in list(free_new):
        if len(near_new[index]) != 1:
            continue
        (old_id,) = near_new[index]
        text = new[index]["type"] == "text"
        opposed = text and (index in crowded_new or old_id in crowded_old or shape_new[index] - {old_id} or shape_old[old_id] - {index})
        if near_old[old_id] == {index} and not opposed:
            accept(old_id, index)

    # 4. Movido: forma única entre os que sobram e nada no sítio de origem ou de destino.
    def options(near, shape, key, free):
        return {k for k in near[key] | shape[key] if k in free}

    for index in list(free_new):
        if index in crowded_new:
            continue
        found = options(near_new, shape_new, index, free_old)
        if len(found) == 1:
            (old_id,) = found
            if old_id not in crowded_old and options(near_old, shape_old, old_id, free_new) == {index}:
                accept(old_id, index)
    candidates_new = {i: options(near_new, shape_new, i, free_old) for i in free_new}
    candidates_old = {i: options(near_old, shape_old, i, free_new) for i in free_old}
    for old_ids, indexes in crowds:
        left_old, left_new = [i for i in old_ids if i in free_old], [i for i in indexes if i in free_new]
        if left_old and left_new:
            candidates_new.update({i: candidates_new[i] or {left_old[0]} for i in left_new})
            candidates_old.update({i: candidates_old[i] or {left_new[0]} for i in left_old})
    result.ambiguous_new = [i for i in free_new if candidates_new[i]]
    result.new = [i for i in free_new if not candidates_new[i]]
    result.removed = [i for i in free_old if not candidates_old[i]]
    result.ambiguous_old = [i for i in free_old if candidates_old[i]]
    return result
