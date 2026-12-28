"""Junta os fragmentos em que o Archicad parte as linhas e as tramas.

Uma planta A3 real tem 60 a 90 mil caminhos, quase todos traços de décimas de milímetro.
Só se juntam caminhos opacos, do mesmo estilo, seguidos na ordem de pintura e próximos
entre si: a imagem fica igual e uma alteração local só afeta o objeto desse sítio.
"""
from itertools import groupby

GAP = 0.3    # mm entre caixas para ainda contar como o mesmo desenho
CELL = 5.0   # mm, lado das células usadas para procurar vizinhos


def turn(a, b, c):
    return (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])


def convex_direction(commands):
    """1 ou -1 para um polígono convexo só com retas; 0 nos restantes casos."""
    if [cmd[0] for cmd in commands[:1]] != ["M"] or any(cmd[0] != "L" for cmd in commands[1:] if cmd[0] != "Z"):
        return 0
    points = [cmd[1:] for cmd in commands if cmd[0] != "Z"]
    if points[0] == points[-1]:
        points.pop()
    if not 3 <= len(points) <= 4:  # com mais lados, só o sinal dos ângulos não exclui estrelas
        return 0
    turns = [turn(points[i - 2], points[i - 1], points[i]) for i in range(len(points))]
    if all(t >= 0 for t in turns) and any(turns):
        return 1
    if all(t <= 0 for t in turns) and any(turns):
        return -1
    return 0


def reverse(commands):
    points = [cmd[1:] for cmd in commands if cmd[0] != "Z"][::-1]
    closing = [cmd for cmd in commands if cmd[0] == "Z"]
    return [["M", *points[0]], *(["L", *p] for p in points[1:]), *closing]


def merge_key(item):
    """Estilo comum, ou None se o objeto não se puder juntar sem mudar a imagem."""
    if item["type"] != "path" or item.get("unsupported") or item.get("clip"):
        return None
    fill, stroke = item["fill"], item["stroke"]
    if stroke and not fill and stroke["rgba"][3] == 255:
        return "stroke", tuple(stroke["rgba"]), stroke["width_mm"], stroke["cap"], stroke["join"], \
            tuple(stroke["dash_mm"]), stroke["dash_phase_mm"]
    if fill and not stroke and fill["rgba"][3] == 255 and convex_direction(item["commands"]):
        return "fill", tuple(fill["rgba"])
    return None


def clusters(items):
    """Divide uma sequência em conjuntos de caixas próximas, pela ordem do primeiro elemento."""
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    cells = {}
    for index, item in enumerate(items):
        X0, Y0, X1, Y1 = item["bounds"]
        x0, y0, x1, y1 = X0 - GAP, Y0 - GAP, X1 + GAP, Y1 + GAP
        for cx in range(int(x0 // CELL), int(x1 // CELL) + 1):
            for cy in range(int(y0 // CELL), int(y1 // CELL) + 1):
                # Por célula basta um representante de cada conjunto já ligado que ainda não toque neste.
                near = cells.setdefault((cx, cy), [])
                whole = X0 <= cx * CELL and X1 >= (cx + 1) * CELL and Y0 <= cy * CELL and Y1 >= (cy + 1) * CELL
                for other in near:
                    b = items[other]["bounds"]
                    if b[0] <= x1 and b[2] >= x0 and b[1] <= y1 and b[3] >= y0:
                        a, z = sorted((find(index), find(other)))
                        parent[z] = a
                if whole:  # tapa a célula toda: quem vier a seguir toca sempre nele, os outros já não fazem falta
                    near[:] = [index]
                else:
                    near.append(index)
    result = {}
    for index, item in enumerate(items):
        result.setdefault(find(index), []).append(item)
    return result.values()


def join(items):
    if len(items) == 1:
        return items[0]
    first = items[0]
    merged = {**first, "commands": [], "bounds": [
        min(i["bounds"][0] for i in items), min(i["bounds"][1] for i in items),
        max(i["bounds"][2] for i in items), max(i["bounds"][3] for i in items)]}
    for item in items:
        commands = item["commands"]
        if first["fill"] and convex_direction(commands) < 0:
            commands = reverse(commands)  # todos no mesmo sentido: as sobreposições não abrem buracos
        merged["commands"] += commands
    if first["fill"]:
        merged["fill"] = {**first["fill"], "rule": "nonzero"}
    return merged


def merge_fragments(objects):
    result = []
    for key, run in groupby(objects, merge_key):
        run = list(run)
        result += run if key is None or len(run) == 1 else (join(group) for group in clusters(run))
    return result
