"""Comparação visual: redesenha a cena num PDF novo e compara com o original.

Mede se a leitura perdeu geometria, cor ou ordem. O texto é redesenhado com
Helvetica, por isso em PDFs reais só a parte sem texto é comparável.
"""
import math
import zlib

import pypdfium2 as pdfium
import pypdfium2.raw as c

from .pdf_scene import MM, open_pdf

PT = 1 / MM


def build_pdf(content, width_pt, height_pt, resources=b"", extra=(), trailer=b""):
    """PDF mínimo de uma página. `extra` são corpos de objetos a partir do nº 5."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.4f %.4f] /Contents 4 0 R /Resources << "
        b"/Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >> >> %s >> >>"
        % (width_pt, height_pt, resources),
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content),
        *extra,
    ]
    out = bytearray(b"%PDF-1.7\n")
    offsets = []
    for i, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R %s >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, trailer, xref)
    return bytes(out)


def image_streams(name, pixels, number):
    """Objetos PDF de uma imagem RGBA: a cor e, à parte, a transparência."""
    width, height, data = pixels
    rgb = bytearray(width * height * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = data[0::4], data[1::4], data[2::4]
    head = b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /BitsPerComponent 8 /Filter /FlateDecode" % (width, height)
    colour, alpha = zlib.compress(bytes(rgb), 1), zlib.compress(data[3::4], 1)
    return (b"%s /ColorSpace /DeviceRGB /SMask %d 0 R /Length %d >>\nstream\n%s\nendstream"
            % (head, number + 1, len(colour), colour),
            b"%s /ColorSpace /DeviceGray /Length %d >>\nstream\n%s\nendstream" % (head, len(alpha), alpha))


def scene_to_pdf(scene, with_text=True, with_images=False):
    height = scene["page"]["height_mm"]
    states, out = {}, []
    images, extra = {}, []

    def point(x, y):
        return f"{x * PT:.4f} {(height - y) * PT:.4f}"

    def path(commands):
        parts = []
        for cmd in commands:
            if cmd[0] == "Z":
                parts.append("h")
            else:
                points = " ".join(point(*cmd[i:i + 2]) for i in range(1, len(cmd), 2))
                parts.append(f"{points} {dict(M='m', L='l', C='c')[cmd[0]]}")
        return "\n".join(parts)

    def colour(rgba, operator):
        return " ".join(f"{v / 255:.4f}" for v in rgba[:3]) + f" {operator}"

    for item in scene["objects"]:
        if item["type"] == "image" and with_images and "unsupported" not in item:
            name = item["fill"]["image"]
            if name not in images:
                images[name] = 5 + len(extra)
                extra += image_streams(name, scene["images"][name], images[name])
            x0, y0, x1, y1 = item["fill"]["box"]
            out.append(f"q {(x1 - x0) * PT:.4f} 0 0 {(y1 - y0) * PT:.4f} {point(x0, y1)} cm /I{images[name]} Do Q")
        if item["type"] == "text" and not with_text or item["type"] not in ("path", "text"):
            continue
        fill, stroke = item["fill"], item["stroke"]
        alpha = (fill["rgba"][3] if fill else 255, stroke["rgba"][3] if stroke else 255)
        name = states.setdefault(alpha, f"G{len(states)}")
        out.append(f"q /{name} gs")
        for clip in item.get("clip", []):
            out.append((path(clip) or "0 0 m") + " W n")
        if fill:
            out.append(colour(fill["rgba"], "rg"))
        if stroke:
            out.append(colour(stroke["rgba"], "RG"))
            out.append(f"{stroke['width_mm'] * PT:.4f} w "
                       f"{['butt', 'round', 'square'].index(stroke['cap'])} J "
                       f"{['miter', 'round', 'bevel'].index(stroke['join'])} j "
                       f"[{' '.join(f'{v * PT:.4f}' for v in stroke['dash_mm'])}] {stroke['dash_phase_mm'] * PT:.4f} d")
        if item["type"] == "path":
            star = "*" if fill and fill["rule"] == "evenodd" else ""
            out.append(path(item["commands"]))
            out.append(f"B{star}" if fill and stroke else f"f{star}" if fill else "S")
        else:
            angle = math.radians(-item["angle"])
            cos, sin, k = math.cos(angle), math.sin(angle), item["x_scale"]
            text = item["text"].encode("cp1252", "replace")
            text = text.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)").decode("latin-1")
            out.append(f"BT /F1 {item['size_mm'] * PT:.4f} Tf {cos * k:.5f} {sin * k:.5f} {-sin:.5f} {cos:.5f} "
                       f"{point(item['x'], item['y'])} Tm {item.get('leading_mm', 0) * PT:.4f} TL "
                       + " T* ".join(f"({line}) Tj" for line in text.split("\n")) + " ET")
        out.append("Q")
    resources = b"/ExtGState << %s >>" % b" ".join(
        f"/{n} << /ca {a[0] / 255:.4f} /CA {a[1] / 255:.4f} >>".encode() for a, n in states.items())
    resources += b" /XObject << %s >>" % b" ".join(b"/I%d %d 0 R" % (n, n) for n in images.values())
    return build_pdf("\n".join(out).encode("latin-1"), scene["page"]["width_mm"] * PT, height * PT, resources, extra)


def render(data, dpi=72, hide=()):
    """Página em RGB, escondendo os tipos de objeto indicados."""
    document = open_pdf(data)
    try:
        page = document[0]
        if hide:
            hide_objects(page.raw, hide)
            c.FPDFPage_GenerateContent(page.raw)
        bitmap = page.render(scale=dpi / 72, rev_byteorder=False, force_bitmap_format=c.FPDFBitmap_BGR)
        stride, width, height = bitmap.stride, bitmap.width, bitmap.height
        raw = bytes(bitmap.buffer)
        rows = [raw[y * stride:y * stride + width * 3] for y in range(height)]
        return width, height, b"".join(rows)
    finally:
        document.close()


def hide_objects(page, kinds):
    for i in reversed(range(c.FPDFPage_CountObjects(page))):
        obj = c.FPDFPage_GetObject(page, i)
        if c.FPDFPageObj_GetType(obj) in kinds:
            c.FPDFPage_RemoveObject(page, obj)
            c.FPDFPageObj_Destroy(obj)


def difference(data, scene, dpi=72, with_text=False, with_images=False, threshold=48):
    """Fração de píxeis visivelmente diferentes entre o PDF e a cena redesenhada."""
    hide = [] if with_images else [c.FPDF_PAGEOBJ_IMAGE, c.FPDF_PAGEOBJ_SHADING]
    hide += [] if with_text else [c.FPDF_PAGEOBJ_TEXT]
    a = render(data, dpi, hide)
    b = render(scene_to_pdf(scene, with_text, with_images), dpi)
    if abs(a[0] - b[0]) > 1 or abs(a[1] - b[1]) > 1:
        return 1.0
    width, height = min(a[0], b[0]), min(a[1], b[1])
    different = 0
    for y in range(height):
        ra = a[2][y * a[0] * 3:(y * a[0] + width) * 3]
        rb = b[2][y * b[0] * 3:(y * b[0] + width) * 3]
        if ra != rb:
            different += sum(
                max(abs(ra[i] - rb[i]), abs(ra[i + 1] - rb[i + 1]), abs(ra[i + 2] - rb[i + 2])) > threshold
                for i in range(0, len(ra), 3))
    return different / (width * height)
