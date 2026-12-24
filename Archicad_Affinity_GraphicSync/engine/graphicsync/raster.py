"""Transforma em imagem os objetos do PDF que não têm equivalente editável (fotografias, gradientes, máscaras)."""
import ctypes
import hashlib
import math
import struct
import zlib

import pypdfium2.raw as c

MM = 25.4 / 72
DPI = 600            # do que não é imagem
MIN_DPI = 150        # imagens com menos píxeis são ampliadas até aqui
MAX_PIXELS = 16_000_000


def leaves(page):
    """Todos os objetos da página que desenham alguma coisa, também dentro de formulários."""
    pending = [c.FPDFPage_GetObject(page, i) for i in range(c.FPDFPage_CountObjects(page))]
    while pending:
        obj = pending.pop()
        if c.FPDFPageObj_GetType(obj) == c.FPDF_PAGEOBJ_FORM:
            pending += [c.FPDFFormObj_GetObject(obj, i) for i in range(c.FPDFFormObj_CountObjects(obj))]
        else:
            yield obj


def render(page, box, width, height):
    """Desenha a zona `box` (mm) com fundo transparente. RGBA sem alfa pré-multiplicado."""
    bitmap = c.FPDFBitmap_CreateEx(width, height, c.FPDFBitmap_BGRA, None, 0)
    if not bitmap:
        raise MemoryError("imagem demasiado grande")
    try:
        c.FPDFBitmap_FillRect(bitmap, 0, 0, width, height, 0)
        sx, sy = width / (box[2] - box[0]), height / (box[3] - box[1])
        matrix = c.FS_MATRIX(MM * sx, 0, 0, MM * sy, -box[0] * sx, -box[1] * sy)
        c.FPDF_RenderPageBitmapWithMatrix(bitmap, page, matrix, c.FS_RECTF(0, 0, width, height),
                                          c.FPDF_REVERSE_BYTE_ORDER)
        stride = c.FPDFBitmap_GetStride(bitmap)
        data = ctypes.string_at(c.FPDFBitmap_GetBuffer(bitmap), stride * height)
        return data if stride == width * 4 else b"".join(
            data[y * stride:y * stride + width * 4] for y in range(height))
    finally:
        c.FPDFBitmap_Destroy(bitmap)


def pixel_size(item, box):
    width, height = box[2] - box[0], box[3] - box[1]
    density = DPI / 25.4
    if item["type"] == "image":
        a, b, cc, d = item["matrix"][:4]
        across, down = math.hypot(a, b), math.hypot(cc, d)
        native = max(item["pixels"][0] / across if across else 0, item["pixels"][1] / down if down else 0)
        density = min(max(native, MIN_DPI / 25.4), density)
    density = min(density, math.sqrt(MAX_PIXELS / (width * height)))
    return max(1, round(width * density)), max(1, round(height * density))


def rasterise(page, entries, visible_box):
    """entries: [(item, objeto PDFium)]. Devolve ({índice: imagem ou None}, {nome: (largura, altura, RGBA)})."""
    replaced, images = {}, {}
    if not entries:
        return replaced, images
    for obj in leaves(page):
        c.FPDFPageObj_SetIsActive(obj, False)
    for index, (item, obj) in enumerate(entries):
        box = visible_box(item)
        if box is None:
            replaced[index] = None
            continue
        width, height = pixel_size(item, box)
        c.FPDFPageObj_SetIsActive(obj, True)
        data = render(page, box, width, height)
        c.FPDFPageObj_SetIsActive(obj, False)
        if not any(data[3::4]):
            replaced[index] = None  # nada visível
            continue
        name = hashlib.sha256(struct.pack("<II", width, height) + data).hexdigest()[:32] + ".png"
        images[name] = (width, height, data)
        x0, y0, x1, y1 = box
        replaced[index] = {
            "type": "image", "bounds": box, "pixels": [width, height], "stroke": None,
            "commands": [["M", x0, y0], ["L", x1, y0], ["L", x1, y1], ["L", x0, y1], ["Z"]],
            "fill": {"image": name, "box": box},
        }
    return replaced, images


def png(width, height, data):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    rows = b"".join(b"\0" + data[y * width * 4:(y + 1) * width * 4] for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))
