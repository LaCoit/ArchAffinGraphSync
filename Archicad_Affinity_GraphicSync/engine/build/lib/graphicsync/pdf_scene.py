"""Lê uma página PDF com PDFium e devolve uma cena normalizada.

Coordenadas em mm, origem no canto superior esquerdo, y para baixo. A ordem da
lista é a ordem de pintura. Nada depende de datas, IDs ou metadados do PDF.
"""
import ctypes
import hashlib
import json
import math
import re

import pypdfium2 as pdfium
import pypdfium2.raw as c

from . import GraphicSyncError, clipping
from .merging import merge_fragments
from .patterns import prepare
from .raster import rasterise
from .texts import merge_texts, without_measures

SCENE_VERSION = "4"
MM = 25.4 / 72
DIGITS = 3
MAX_FORM_DEPTH = 32
CAPS = {0: "butt", 1: "round", 2: "square"}
JOINS = {0: "miter", 1: "round", 2: "bevel"}
SUBSET_PREFIX = re.compile(r"^[A-Z]{6}\+")


def num(value):
    if not math.isfinite(value):
        raise GraphicSyncError("pdf_invalid", "O PDF tem coordenadas inválidas.")
    return round(value, DIGITS) + 0.0  # +0.0 transforma -0.0 em 0.0


def multiply(m, n):
    """Aplica primeiro m e depois n (convenção PDF, [a b c d e f])."""
    return (
        m[0] * n[0] + m[1] * n[2], m[0] * n[1] + m[1] * n[3],
        m[2] * n[0] + m[3] * n[2], m[2] * n[1] + m[3] * n[3],
        m[4] * n[0] + m[5] * n[2] + n[4], m[4] * n[1] + m[5] * n[3] + n[5],
    )


def apply(m, x, y):
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def page_matrix(page):
    """Matriz de espaço PDF para mm com origem em cima, já com rotação e recorte."""
    left, bottom, right, top = page.get_cropbox()
    w, h = right - left, top - bottom
    rotation = page.get_rotation() % 360
    k = MM
    if rotation == 0:
        return (k, 0, 0, -k, -left * k, top * k), w * k, h * k
    if rotation == 90:
        return (0, k, k, 0, -bottom * k, -left * k), h * k, w * k
    if rotation == 180:
        return (-k, 0, 0, k, right * k, -bottom * k), w * k, h * k
    return (0, -k, -k, 0, top * k, right * k), h * k, w * k


def read_segments(count, get_segment, matrix):
    """Converte segmentos PDFium em subpaths [["M",x,y],["L",x,y],["C",...],["Z"]]."""
    commands, pending = [], []
    x, y = ctypes.c_float(), ctypes.c_float()
    for i in range(count):
        segment = get_segment(i)
        kind = c.FPDFPathSegment_GetType(segment)
        if not c.FPDFPathSegment_GetPoint(segment, x, y):
            raise GraphicSyncError("pdf_invalid", "Não foi possível ler um segmento do PDF.")
        point = [num(v) for v in apply(matrix, x.value, y.value)]
        if kind == c.FPDF_SEGMENT_MOVETO:
            commands.append(["M", *point])
        elif kind == c.FPDF_SEGMENT_LINETO:
            commands.append(["L", *point])
        elif kind == c.FPDF_SEGMENT_BEZIERTO:
            pending += point
            if len(pending) == 6:
                commands.append(["C", *pending])
                pending = []
        else:
            raise GraphicSyncError("pdf_invalid", "O PDF tem um segmento desconhecido.")
        if c.FPDFPathSegment_GetClose(segment):
            commands.append(["Z"])
    return commands


def bounds_of(commands):
    xs, ys = [], []
    for command in commands:
        xs += command[1::2]
        ys += command[2::2]
    return [min(xs), min(ys), max(xs), max(ys)] if xs else None


def is_axis_rect(commands):
    points = [cmd[1:] for cmd in commands if cmd[0] in "ML"]
    if any(cmd[0] == "C" for cmd in commands) or sum(cmd[0] == "M" for cmd in commands) != 1:
        return False
    if len(points) == 5 and points[0] == points[4]:
        points.pop()
    if len(points) != 4:
        return False
    x0, y0, x1, y1 = bounds_of(commands)
    corners = {(x0, y0), (x1, y0), (x1, y1), (x0, y1)}
    diagonal = points[0][0] != points[2][0] and points[0][1] != points[2][1]
    return {tuple(p) for p in points} == corners and diagonal


class PageReader:
    def __init__(self, document, page, blending=False):
        self.document, self.page, self.blending = document, page, blending
        self.handles = {}  # objetos sem equivalente editável: posição na lista -> objeto PDFium
        self.textpage = page.get_textpage()
        self.objects, self.warnings = [], []
        self.matrix, self.width, self.height = page_matrix(page)

    def read(self):
        page = self.page.raw
        for i in range(c.FPDFPage_CountObjects(page)):
            self.visit(c.FPDFPage_GetObject(page, i), self.matrix, [], 0)
        if c.FPDFPage_GetAnnotCount(page):
            self.warnings.append("A página tem anotações PDF, que não são sincronizadas.")
        images = self.replace_with_images()
        return {
            "scene_version": SCENE_VERSION,
            "page": {"width_mm": num(self.width), "height_mm": num(self.height)},
            "objects": self.objects,
            "warnings": self.warnings,
            "images": images,
        }

    def replace_with_images(self):
        """O que não tem equivalente editável passa a imagem, no mesmo lugar da ordem de pintura."""
        indexes = list(self.handles)
        entries = [(self.objects[i], self.handles[i]) for i in indexes]
        replaced, images = rasterise(self.page.raw, entries, self.visible_box)
        for position, item in replaced.items():
            self.objects[indexes[position]] = item
        self.objects = [item for item in self.objects if item is not None]
        return images

    def visible_box(self, item):
        """Caixa do objeto dentro da folha e dos recortes, ou None se não se vir nada."""
        x0, y0, x1, y1 = item["bounds"]
        for box in [(0, 0, self.width, self.height), *(bounds_of(clip) for clip in item.get("clip", []))]:
            if box is None:
                return None
            x0, y0, x1, y1 = max(x0, box[0]), max(y0, box[1]), min(x1, box[2]), min(y1, box[3])
        box = [num(x0), num(y0), num(x1), num(y1)]
        return box if box[2] - box[0] > 0.01 and box[3] - box[1] > 0.01 else None

    def visit(self, obj, parent, clips, depth):
        kind = c.FPDFPageObj_GetType(obj)
        clips = clips + self.read_clips(obj, parent)
        own = self.object_matrix(obj)
        matrix = multiply(own, parent)
        effects = self.has_unreadable_effects(obj)

        if kind == c.FPDF_PAGEOBJ_FORM:
            if depth >= MAX_FORM_DEPTH:
                raise GraphicSyncError("pdf_invalid", "O PDF tem formulários aninhados a mais.")
            if effects:
                self.warnings.append("Um grupo tem transparência ou máscara que não é reproduzida.")
            for i in range(c.FPDFFormObj_CountObjects(obj)):
                self.visit(c.FPDFFormObj_GetObject(obj, i), matrix, clips, depth + 1)
            return

        if kind == c.FPDF_PAGEOBJ_PATH:
            item = self.read_path(obj, matrix)
        elif kind == c.FPDF_PAGEOBJ_TEXT:
            item = self.read_text(obj, matrix, parent)
        elif kind == c.FPDF_PAGEOBJ_IMAGE:
            item = self.read_image(obj, matrix, parent)
        else:
            item = {"type": "unsupported", "reason": "shading", "bounds": self.read_bounds(obj, parent)}
        if item is None:
            return
        if effects:
            item["unsupported"] = sorted({*item.get("unsupported", []), "blend_or_mask"})
        clips = [clip for clip in clips if not self.clip_is_noop(clip, item)]
        if clips and not self.resolve_clips(item, clips):
            return
        if item["type"] not in ("path", "text") or "unsupported" in item:
            if self.visible_box(item) is None:
                return
            # Um modo de fusão depende do que está por baixo: em imagem ficaria errado.
            if not (effects and self.blending):
                self.handles[len(self.objects)] = obj
        self.objects.append(item)

    @staticmethod
    def resolve_clips(item, clips):
        """Aplica o recorte à geometria ou guarda-o. False se nada ficar visível."""
        commands = None
        if item["type"] == "path" and "unsupported" not in item:
            stroke = item["stroke"]
            commands = clipping.resolve(
                item["commands"], clips, item["fill"] is not None, stroke is not None,
                bool(stroke and stroke["dash_mm"]))
        if commands is None:
            item["clip"] = clips
            item["unsupported"] = sorted({*item.get("unsupported", []), "clip"})
            return True
        item["commands"] = [[cmd[0], *(num(v) for v in cmd[1:])] for cmd in commands]
        if commands:
            half = item["stroke"]["width_mm"] / 2 if item["stroke"] else 0
            x0, y0, x1, y1 = bounds_of(item["commands"])
            item["bounds"] = [num(x0 - half), num(y0 - half), num(x1 + half), num(y1 + half)]
        return bool(commands)

    @staticmethod
    def object_matrix(obj):
        m = c.FS_MATRIX()
        if not c.FPDFPageObj_GetMatrix(obj, m):
            return (1, 0, 0, 1, 0, 0)
        return m.a, m.b, m.c, m.d, m.e, m.f

    @staticmethod
    def colour(getter, obj):
        r, g, b, a = (ctypes.c_uint() for _ in range(4))
        return [r.value, g.value, b.value, a.value] if getter(obj, r, g, b, a) else None

    def has_unreadable_effects(self, obj):
        """Transparência que não vem só do alfa da cor: modo de mistura ou máscara."""
        if not c.FPDFPageObj_HasTransparency(obj):
            return False
        colours = [self.colour(f, obj) for f in (c.FPDFPageObj_GetFillColor, c.FPDFPageObj_GetStrokeColor)]
        return all(colour is None or colour[3] == 255 for colour in colours)

    def read_bounds(self, obj, parent):
        l, b, r, t = (ctypes.c_float() for _ in range(4))
        if not c.FPDFPageObj_GetBounds(obj, l, b, r, t):
            return [0.0, 0.0, 0.0, 0.0]
        corners = [apply(parent, x.value, y.value) for x in (l, r) for y in (b, t)]
        xs, ys = zip(*corners)
        return [num(min(xs)), num(min(ys)), num(max(xs)), num(max(ys))]

    def read_clips(self, obj, parent):
        clip = c.FPDFPageObj_GetClipPath(obj)
        if not clip:
            return []
        clips = []
        for i in range(max(0, c.FPDFClipPath_CountPaths(clip))):
            commands = read_segments(
                max(0, c.FPDFClipPath_CountPathSegments(clip, i)),
                lambda j, i=i: c.FPDFClipPath_GetPathSegment(clip, i, j), parent)
            clips.append(commands)
        return clips

    def clip_is_noop(self, clip, item):
        if not clip:
            return False
        if not is_axis_rect(clip):
            return clipping.contains_box(clip, item["bounds"])
        x0, y0, x1, y1 = bounds_of(clip)
        bx0, by0, bx1, by1 = item["bounds"]
        page = (0, 0, self.width, self.height)
        # O que cai fora da folha não se vê; só interessa cortar dentro dela.
        bx0, by0 = max(bx0, page[0]), max(by0, page[1])
        bx1, by1 = min(bx1, page[2]), min(by1, page[3])
        tolerance = 0.01
        return (x0 <= bx0 + tolerance and y0 <= by0 + tolerance
                and x1 >= bx1 - tolerance and y1 >= by1 - tolerance)

    def read_path(self, obj, matrix):
        fill_mode, stroked = ctypes.c_int(), ctypes.c_int()
        c.FPDFPath_GetDrawMode(obj, fill_mode, stroked)
        commands = read_segments(
            max(0, c.FPDFPath_CountSegments(obj)), lambda i: c.FPDFPath_GetPathSegment(obj, i), matrix)
        bounds = bounds_of(commands)
        if bounds is None or not (fill_mode.value or stroked.value):
            return None
        item = {"type": "path", "commands": commands, "bounds": bounds, "fill": None, "stroke": None}
        unsupported = []
        if fill_mode.value:
            if self.has_pattern(obj, c.FPDFPageObj_GetRenderedFillPattern):
                unsupported.append("fill_pattern")
            item["fill"] = {
                "rgba": self.colour(c.FPDFPageObj_GetFillColor, obj) or [0, 0, 0, 255],
                "rule": "evenodd" if fill_mode.value == c.FPDF_FILLMODE_ALTERNATE else "nonzero",
            }
        if stroked.value:
            if self.has_pattern(obj, c.FPDFPageObj_GetRenderedStrokePattern):
                unsupported.append("stroke_pattern")
            item["stroke"] = self.read_stroke(obj, matrix)
            half = item["stroke"]["width_mm"] / 2
            item["bounds"] = [num(bounds[0] - half), num(bounds[1] - half),
                              num(bounds[2] + half), num(bounds[3] + half)]
        if unsupported:
            item["unsupported"] = unsupported
        return item

    def has_pattern(self, obj, getter):
        bitmap = getter(self.document.raw, obj)
        if not bitmap:
            return False
        c.FPDFBitmap_Destroy(bitmap)
        return True

    def read_stroke(self, obj, matrix):
        scale = math.sqrt(abs(matrix[0] * matrix[3] - matrix[1] * matrix[2]))
        width, phase = ctypes.c_float(), ctypes.c_float()
        c.FPDFPageObj_GetStrokeWidth(obj, width)
        count = max(0, c.FPDFPageObj_GetDashCount(obj))
        dash = (ctypes.c_float * count)()
        if count:
            c.FPDFPageObj_GetDashArray(obj, dash, count)
            c.FPDFPageObj_GetDashPhase(obj, phase)
        return {
            "rgba": self.colour(c.FPDFPageObj_GetStrokeColor, obj) or [0, 0, 0, 255],
            "width_mm": num(width.value * scale),
            "cap": CAPS.get(c.FPDFPageObj_GetLineCap(obj), "butt"),
            "join": JOINS.get(c.FPDFPageObj_GetLineJoin(obj), "miter"),
            "dash_mm": [num(v * scale) for v in dash],
            "dash_phase_mm": num(phase.value * scale),
        }

    def read_text(self, obj, matrix, parent):
        mode = c.FPDFTextObj_GetTextRenderMode(obj)
        if mode in (c.FPDF_TEXTRENDERMODE_INVISIBLE, c.FPDF_TEXTRENDERMODE_CLIP):
            return None
        size = c.FPDFTextObj_GetText(obj, self.textpage.raw, None, 0)
        buffer = (ctypes.c_ushort * max(1, size // 2))()
        c.FPDFTextObj_GetText(obj, self.textpage.raw, buffer, size)
        text = bytes(buffer).decode("utf-16-le", "replace").rstrip("\0")
        # O PDFium acrescenta um espaço quando há outro texto na mesma linha; sem isto,
        # uma etiqueta nova faria a vizinha parecer alterada.
        text = text.rstrip()
        if not text:
            return None
        points = ctypes.c_float()
        c.FPDFTextObj_GetFontSize(obj, points)
        font = c.FPDFTextObj_GetFont(obj)
        scale_y = math.hypot(matrix[2], matrix[3])
        angle = math.degrees(math.atan2(matrix[1], matrix[0]))
        x, y = apply(matrix, 0, 0)
        item = {
            "type": "text",
            "text": text,
            "font": SUBSET_PREFIX.sub("", self.font_name(font, c.FPDFFont_GetBaseFontName)),
            "family": SUBSET_PREFIX.sub("", self.font_name(font, c.FPDFFont_GetFamilyName)),
            "size_mm": num(points.value * scale_y),
            "x": num(x), "y": num(y),
            "angle": num(angle),
            "x_scale": num(math.hypot(matrix[0], matrix[1]) / scale_y) if scale_y else 1.0,
            "bounds": self.read_bounds(obj, parent),
            "fill": {"rgba": self.colour(c.FPDFPageObj_GetFillColor, obj) or [0, 0, 0, 255], "rule": "nonzero"},
            "stroke": None,
        }
        if mode != c.FPDF_TEXTRENDERMODE_FILL:
            item["unsupported"] = ["text_render_mode"]
        scale_x = math.hypot(matrix[0], matrix[1])
        item["_advance"] = self.text_width(font, text, points.value) * scale_x
        item["_space"] = self.text_width(font, " ", points.value) * scale_x
        return item

    @staticmethod
    def text_width(font, text, points):
        """Largura do texto segundo a fonte do PDF; 0 se alguma letra não tiver medida."""
        total, width = 0.0, ctypes.c_float()
        for letter in text:
            if not font or not c.FPDFFont_GetGlyphWidth(font, ord(letter), points, width) or width.value <= 0:
                return 0.0
            total += width.value
        return total

    @staticmethod
    def font_name(font, getter):
        size = getter(font, None, 0) if font else 0
        if not size:
            return ""
        buffer = ctypes.create_string_buffer(size)
        getter(font, buffer, size)
        return buffer.value.decode("utf-8", "replace")

    def read_image(self, obj, matrix, parent):
        size = c.FPDFImageObj_GetImageDataRaw(obj, None, 0)
        buffer = (ctypes.c_ubyte * max(1, size))()
        c.FPDFImageObj_GetImageDataRaw(obj, buffer, size)
        width, height = ctypes.c_uint(), ctypes.c_uint()
        c.FPDFImageObj_GetImagePixelSize(obj, width, height)
        return {
            "type": "image",
            "sha256": hashlib.sha256(bytes(buffer)[:size]).hexdigest(),
            "pixels": [width.value, height.value],
            "matrix": [num(v) for v in matrix],
            "bounds": self.read_bounds(obj, parent),
        }


def open_pdf(data):
    try:
        document = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise GraphicSyncError("pdf_invalid", f"O ficheiro não é um PDF legível: {exc}") from exc
    if len(document) != 1:
        pages = len(document)
        document.close()
        raise GraphicSyncError("pdf_page_count", f"Esperada 1 página por Layout, o PDF tem {pages}.")
    return document


def read_scene(data, merge=True):
    """Bytes de um PDF de uma página -> cena normalizada. merge=False deixa os fragmentos separados.

    `images` ({nome: (largura, altura, RGBA)}) acompanha a cena; os objetos só guardam o nome.
    """
    open_pdf(data).close()  # recusa já o que não for um PDF de uma página
    data, blending = prepare(data)
    document = open_pdf(data)
    try:
        scene = PageReader(document, document[0], blending).read()
    finally:
        document.close()
    if merge:
        scene["objects"] = merge_fragments(merge_texts(scene["objects"]))
    scene["objects"] = without_measures(scene["objects"])
    for z, item in enumerate(scene["objects"]):
        item["z"] = z
    return scene


def page_size(data):
    """Largura e altura da folha em mm, sem ler o conteúdo."""
    document = open_pdf(data)
    try:
        _, width, height = page_matrix(document[0])
        return num(width), num(height)
    finally:
        document.close()


def object_hash(item):
    """Hash do conteúdo de um objeto, sem a posição na ordem de pintura."""
    return digest({k: v for k, v in item.items() if k != "z"})


def scene_hash(scene):
    """O source_hash do Layout: conteúdo normalizado, pela ordem de pintura."""
    return digest([scene["scene_version"], scene["page"], [object_hash(o) for o in scene["objects"]]])
