"""Resolve recortes simples por geometria, para o destino não precisar de máscaras.

Cobre os casos comuns em plantas: linhas de trama cortadas por um polígono e
polígonos cheios cortados por um contorno convexo. O resto mantém o recorte.
"""
import math

EPS = 1e-9
CURVE_TOLERANCE = 0.01  # mm; abaixo do que se distingue numa impressão


def flatten(commands):
    """Troca as curvas por retas curtas, com erro máximo de CURVE_TOLERANCE."""
    result, last = [], (0.0, 0.0)
    for cmd in commands:
        if cmd[0] == "C":
            p = [last, *zip(cmd[1::2], cmd[2::2])]
            bend = max(abs(p[i][k] - 2 * p[i + 1][k] + p[i + 2][k]) for i in (0, 1) for k in (0, 1))
            steps = max(1, min(64, math.ceil(math.sqrt(1.06 * bend / CURVE_TOLERANCE))))
            for step in range(1, steps + 1):
                t = step / steps
                weights = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3)
                result.append(["L", *(sum(w * q[k] for w, q in zip(weights, p)) for k in (0, 1))])
        else:
            result.append(cmd)
        if cmd[0] != "Z":
            last = tuple(cmd[-2:])
    return result


def contains_box(commands, box):
    """True se o recorte for um contorno convexo que contém a caixa inteira."""
    rings = polygons(commands)
    if rings is None or len(rings) != 1:
        return False
    ring = clean_ring(rings[0][0])
    if len(ring) < 3 or not is_convex(ring):
        return False
    x0, y0, x1, y1 = box
    sides = [cross(a, b, corner) for a, b in zip(ring, ring[1:] + ring[:1])
             for corner in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    return all(s >= 0 for s in sides) or all(s <= 0 for s in sides)


def polygons(commands):
    """Subpaths retos como listas de pontos; None se houver curvas."""
    result = []
    for cmd in commands:
        if cmd[0] == "M":
            result.append(([tuple(cmd[1:])], False))
        elif cmd[0] == "L" and result:
            result[-1][0].append(tuple(cmd[1:]))
        elif cmd[0] == "Z" and result:
            result[-1] = (result[-1][0], True)
        else:
            return None
    return result


def clean_ring(points):
    ring = [p for i, p in enumerate(points) if i == 0 or p != points[i - 1]]
    return ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else ring


def cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def is_convex(ring):
    turns = [cross(ring[i - 2], ring[i - 1], ring[i]) for i in range(len(ring))]
    if not (all(t >= -EPS for t in turns) or all(t <= EPS for t in turns)):
        return False
    # Uma estrela também só vira para um lado; num convexo o sentido em x muda duas vezes.
    signs = [s for a, b in zip(ring, ring[1:] + ring[:1]) if (s := (b[0] > a[0]) - (b[0] < a[0]))]
    return sum(a != b for a, b in zip(signs, signs[1:] + signs[:1])) <= 2


def clip_segment(a, b, ring):
    """Partes do segmento a-b dentro do polígono (que pode ser côncavo)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    cuts = [0.0, 1.0]
    for p, q in zip(ring, ring[1:] + ring[:1]):
        ex, ey = q[0] - p[0], q[1] - p[1]
        denominator = dx * ey - dy * ex
        if abs(denominator) < EPS:
            continue
        t = ((p[0] - a[0]) * ey - (p[1] - a[1]) * ex) / denominator
        u = ((p[0] - a[0]) * dy - (p[1] - a[1]) * dx) / denominator
        if 0 < t < 1 and -EPS <= u <= 1 + EPS:
            cuts.append(t)
    cuts.sort()
    parts = []
    for t0, t1 in zip(cuts, cuts[1:]):
        middle = (t0 + t1) / 2
        if t1 - t0 > EPS and inside((a[0] + dx * middle, a[1] + dy * middle), ring):
            if parts and abs(parts[-1][1] - t0) < EPS:
                parts[-1] = (parts[-1][0], t1)
            else:
                parts.append((t0, t1))
    return [((a[0] + dx * t0, a[1] + dy * t0), (a[0] + dx * t1, a[1] + dy * t1)) for t0, t1 in parts]


def inside(point, ring):
    x, y = point
    result = False
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            result = not result
    return result


def clip_polygon(subject, ring):
    """Sutherland-Hodgman: polígono cortado por um contorno convexo."""
    if sum(cross(ring[0], p, q) for p, q in zip(ring[1:], ring[2:])) < 0:
        ring = ring[::-1]
    for a, b in zip(ring, ring[1:] + ring[:1]):
        output = []
        for p, q in zip(subject[-1:] + subject[:-1], subject):
            dp, dq = cross(a, b, p), cross(a, b, q)
            if (dp >= 0) != (dq >= 0):
                t = dp / (dp - dq)
                output.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
            if dq >= 0:
                output.append(q)
        subject = output
        if not subject:
            break
    return subject


def resolve(commands, clips, filled, stroked, dashed):
    """Novos comandos já recortados; [] se nada fica visível; None se não for possível."""
    subject = polygons(flatten(commands))
    rings = [polygons(clip) for clip in clips]
    if any(clip == [] for clip in clips):
        return []
    if subject is None or any(r is None or len(r) != 1 for r in rings):
        return None
    rings = [clean_ring(r[0][0]) for r in rings]
    if any(len(r) < 3 for r in rings):
        return []

    if stroked and not filled and not dashed:
        segments = []
        for points, closed in subject:
            chain = points + points[:1] if closed else points
            segments += [(a, b) for a, b in zip(chain, chain[1:]) if a != b]
        for ring in rings:
            segments = [part for a, b in segments for part in clip_segment(a, b, ring)]
        result, last = [], None
        for a, b in segments:
            if a != last:
                result.append(["M", *a])
            result.append(["L", *b])
            last = b
        return result

    if filled and not stroked and all(is_convex(r) for r in rings):
        result = []
        for points, _ in subject:
            ring = clean_ring(points)
            for clip in rings:
                ring = clip_polygon(ring, clip) if len(ring) >= 3 else []
            if len(ring) >= 3:
                result += [["M", *ring[0]], *(["L", *p] for p in ring[1:]), ["Z"]]
        return result
    return None
