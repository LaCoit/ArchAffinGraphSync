"""Prepara o PDF antes da leitura: troca as tramas em padrão pelos traços que elas desenham.

O Archicad grava as tramas simbólicas (isolamento, por exemplo) como um azulejo repetido. O PDFium só
as mostra como imagem; repetindo o azulejo no conteúdo da página, passam a ser linhas como as outras.
"""
import io
import math

import pikepdf
from pikepdf import Array, Dictionary, Name, Operator

MAX_TILES = 4000          # por superfície; acima disto a trama fica como imagem
MAX_TILES_PAGE = 40000
MAX_DEPTH = 8
IDENTITY = (1, 0, 0, 1, 0, 0)
FILLS = {"f": "", "F": "", "f*": "*", "B": "", "B*": "*", "b": "", "b*": "*"}
STROKES = {"B": "S", "B*": "S", "b": "s", "b*": "s"}
PATHS = {"m", "l", "c", "v", "y", "re", "h"}
ENDS = {"S", "s", "n", *FILLS}
TINTS = {1: ("g", "G"), 3: ("rg", "RG"), 4: ("k", "K")}


def multiply(m, n):
    """Aplica primeiro m e depois n."""
    return (m[0] * n[0] + m[1] * n[2], m[0] * n[1] + m[1] * n[3],
            m[2] * n[0] + m[3] * n[2], m[2] * n[1] + m[3] * n[3],
            m[4] * n[0] + m[5] * n[2] + n[4], m[4] * n[1] + m[5] * n[3] + n[5])


def invert(m):
    det = m[0] * m[3] - m[1] * m[2]
    if abs(det) < 1e-12:
        return None
    a, b, c, d = m[3] / det, -m[1] / det, -m[2] / det, m[0] / det
    return a, b, c, d, -(m[4] * a + m[5] * c), -(m[4] * b + m[5] * d)


def points(path):
    """Pontos do contorno (os de controlo das curvas incluídos: a caixa fica por excesso)."""
    for operands, operator in path:
        v = [float(x) for x in operands]
        if str(operator) == "re":
            x, y, w, h = v
            yield from ((x, y), (x + w, y), (x + w, y + h), (x, y + h))
        else:
            yield from zip(v[::2], v[1::2])


class Expander:
    def __init__(self, pdf):
        self.pdf, self.tiles, self.changed = pdf, 0, False
        self.visited = set()

    def visit(self, holder, resources, depth=0):
        """holder: página ou formulário, com os seus recursos."""
        if resources is None or depth > MAX_DEPTH:
            return
        patterns = {str(k): v for k, v in (resources.get("/Pattern") or {}).items()
                    if v.get("/PatternType") == 1 and isinstance(v, pikepdf.Stream)}
        if patterns:
            self.rewrite(holder, resources, patterns)
        for form in list((resources.get("/XObject") or {}).values()):
            if form.get("/Subtype") == "/Form" and form.objgen not in self.visited:
                self.visited.add(form.objgen)
                self.visit(form, form.get("/Resources"), depth + 1)

    def rewrite(self, holder, resources, patterns):
        output, before = [], self.tiles
        matrix, fill = IDENTITY, None      # fill: (azulejo, cor) quando a cor atual é um padrão
        stack, path, clip = [], [], None
        for instruction in pikepdf.parse_content_stream(holder):
            operands, name = instruction.operands, str(instruction.operator)
            if name in PATHS:
                path.append(instruction)
                continue
            if name in ("W", "W*"):
                clip = instruction
                continue
            if name in ENDS:
                tiles = self.tile(resources, fill, matrix, path) if name in FILLS and fill else None
                if tiles is None:
                    output += [*path, *([clip] if clip else []), instruction]
                else:
                    output += [([], Operator("q")), *path, ([], Operator("W" + FILLS[name])), ([], Operator("n")),
                               *tiles, ([], Operator("Q"))]
                    if name in STROKES:
                        output += [*path, ([], Operator(STROKES[name]))]
                    if clip:
                        output += [*path, clip, ([], Operator("n"))]
                path, clip = [], None
                continue
            if name == "q":
                stack.append((matrix, fill))
            elif name == "Q" and stack:
                matrix, fill = stack.pop()
            elif name == "cm":
                matrix = multiply([float(v) for v in operands], matrix)
            elif name in ("scn", "sc"):
                last = operands[-1] if len(operands) else None
                pattern = patterns.get(str(last)) if isinstance(last, Name) else None
                fill = (pattern, list(operands[:-1])) if pattern is not None else None
            elif name in ("cs", "g", "rg", "k"):
                fill = None
            output.append(instruction)
        if self.tiles == before:
            return
        content = pikepdf.unparse_content_stream(output)
        if isinstance(holder, pikepdf.Page):
            holder.obj.Contents = self.pdf.make_stream(content)
        else:
            holder.write(content)
        self.changed = True

    def tile(self, resources, fill, matrix, path):
        """Instruções que repetem o azulejo por cima do contorno, ou None se não for possível."""
        pattern, colour = fill
        own = tuple(float(v) for v in pattern.get("/Matrix", IDENTITY))
        back, to_tile = invert(matrix), invert(own)
        outline = list(points(path))
        if back is None or to_tile is None or not outline:
            return None
        start = [([], Operator("q"))]
        if pattern.get("/PaintType") == 2:
            if len(colour) not in TINTS:
                return None
            start += [(colour, Operator(o)) for o in TINTS[len(colour)]]
        else:
            start += [([0], Operator("g")), ([0], Operator("G"))]
        start += [([1], Operator("w")), ([0], Operator("J")), ([0], Operator("j")), ([Array(), 0], Operator("d"))]

        into = multiply(matrix, to_tile)
        xs, ys = zip(*((into[0] * x + into[2] * y + into[4], into[1] * x + into[3] * y + into[5]) for x, y in outline))
        x0, y0, x1, y1 = (float(v) for v in pattern.BBox)
        x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        step_x, step_y = abs(float(pattern.XStep)), abs(float(pattern.YStep))
        if not step_x or not step_y:
            return None
        columns = range(math.floor((min(xs) - x1) / step_x) + 1, math.ceil((max(xs) - x0) / step_x))
        rows = range(math.floor((min(ys) - y1) / step_y) + 1, math.ceil((max(ys) - y0) / step_y))
        count = len(columns) * len(rows)
        if count > MAX_TILES or self.tiles + count > MAX_TILES_PAGE:
            return None
        self.tiles += count
        name = self.form(resources, pattern)
        place = multiply(own, back)
        result = [*start, ([round(v, 6) for v in place], Operator("cm"))]
        for row in rows:
            for column in columns:
                result += [([], Operator("q")),
                           ([1, 0, 0, 1, round(column * step_x, 6), round(row * step_y, 6)], Operator("cm")),
                           ([name], Operator("Do")), ([], Operator("Q"))]
        return [*result, ([], Operator("Q"))]

    def form(self, resources, pattern):
        if "/XObject" not in resources:
            resources.XObject = Dictionary()
        name = Name(f"/GraphicSync{pattern.objgen[0]}")
        if name not in resources.XObject:
            form = self.pdf.make_stream(pattern.read_bytes(), Type=Name.XObject, Subtype=Name.Form,
                                        BBox=pattern.BBox, Resources=pattern.get("/Resources", Dictionary()))
            resources.XObject[name] = form
            self.visited.add(form.objgen)
        return name


def uses_blending(pdf):
    """Procura /BM em todos os dicionários; as referências indiretas aparecem por si em pdf.objects."""
    pending = list(pdf.objects)
    while pending:
        item = pending.pop()
        if isinstance(item, Array):
            pending += [v for v in item if isinstance(v, (Array, Dictionary)) and not v.is_indirect]
        elif isinstance(item, (Dictionary, pikepdf.Stream)):
            mode = item.get("/BM")
            modes = list(mode) if isinstance(mode, Array) else [mode]
            if mode is not None and str(modes[0]) not in ("/Normal", "/Compatible"):
                return True
            pending += [v for _, v in item.items() if isinstance(v, (Array, Dictionary)) and not v.is_indirect]
    return False


def prepare(data):
    """Devolve (PDF com as tramas repetidas, se usa modos de fusão). Um PDF estranho fica como está."""
    try:
        with pikepdf.open(io.BytesIO(data)) as pdf:
            blending = uses_blending(pdf)
            if len(pdf.pages) != 1:
                return data, blending
            page = pdf.pages[0]
            expander = Expander(pdf)
            expander.visit(page, page.obj.get("/Resources") or page.resources)
            if not expander.changed:
                return data, blending
            output = io.BytesIO()
            pdf.save(output, compress_streams=False)
            return output.getvalue(), blending
    except Exception:  # o pikepdf usa muitos tipos de erro; as tramas passam então a imagem
        return data, True
