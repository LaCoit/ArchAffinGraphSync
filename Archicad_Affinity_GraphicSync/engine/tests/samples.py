"""PDFs sintéticos com conteúdo e ordem de pintura conhecidos."""
from graphicsync.visual import build_pdf

A4 = (841.89, 595.276)


def sheet(content, resources=b"", extra=(), date="20261223", file_id="00", size=A4):
    """Página com metadados variáveis: `date` e `file_id` não podem mudar o hash."""
    if isinstance(content, str):
        content = content.encode("cp1252")
    trailer = b"/Info << /CreationDate (D:%s) /Producer (Teste) >> /ID [<%s> <%s>]" % (
        date.encode(), file_id.encode(), file_id.encode())
    return build_pdf(content, *size, resources, extra, trailer)


HATCH = "0.8 0.8 0.8 rg 100 100 200 150 re f"
WALL = "0 0 0 RG 2 w 100 100 m 300 100 l 300 250 l 100 250 l s"
DOOR = "0.2 0.4 0.9 RG 0.5 w [4 2] 1 d 300 150 m 330 150 350 170 350 200 c S [] 0 d"


def label(text, x=150, y=170, size=18):
    return f"BT /F1 {size} Tf 0 0 0 rg {x} {y} Td ({text}) Tj ET"


def plan(text="Cozinha", **kwargs):
    return sheet("\n".join([HATCH, WALL, DOOR, label(text)]), **kwargs)


GRAPHICS = b"""/ExtGState << /Half << /ca 0.5 >> /Multiply << /BM /Multiply >> >>
/XObject << /Form 5 0 R /Img 6 0 R >> /Pattern << /P1 7 0 R /Sh 8 0 R >> /Shading << /S1 9 0 R >>"""
EXTRA = (
    b"<< /Type /XObject /Subtype /Form /BBox [0 0 50 50] /Matrix [2 0 0 2 0 0] /Length 38 >>\n"
    b"stream\n1 0 0 rg 0 0 20 10 re f 5 5 m 9 9 l S \nendstream",
    b"<< /Type /XObject /Subtype /Image /Width 2 /Height 1 /BitsPerComponent 8 /ColorSpace /DeviceRGB /Length 6 >>\n"
    b"stream\n\xff\x00\x00\x00\xff\x00\nendstream",
    b"<< /Type /Pattern /PatternType 1 /PaintType 1 /TilingType 1 /BBox [0 0 8 8] /XStep 8 /YStep 8 "
    b"/Resources << >> /Length 21 >>\nstream\n0 0 m 8 8 l 1 w S    \nendstream",
    b"<< /Type /Pattern /PatternType 2 /Shading 9 0 R >>",
    b"<< /ShadingType 2 /ColorSpace /DeviceRGB /Coords [0 0 100 0] "
    b"/Function << /FunctionType 2 /Domain [0 1] /C0 [1 0 0] /C1 [0 0 1] /N 1 >> >>",
)


def graphics(content, **kwargs):
    return sheet(content, GRAPHICS, EXTRA, **kwargs)


def patterned(content):
    """Página com /P1 (azulejo com as suas cores), /P2 (azulejo de uma cor) e um formulário com trama própria."""
    tile = b"/PatternType 1 /TilingType 1 /BBox [-1 -1 9 9] /XStep 8 /YStep 8 /Resources << >>"
    resources = (b"/ColorSpace << /Tint [/Pattern /DeviceRGB] >> /XObject << /Tiled 5 0 R >> "
                 b"/Pattern << /P1 6 0 R /P2 7 0 R >>")
    return sheet(content, resources, (
        b"<< /Type /XObject /Subtype /Form /BBox [0 0 100 100] /Matrix [1 0 0 1 5 5] "
        b"/Resources << /Pattern << /P1 6 0 R >> >> /Length 43 >>\n"
        b"stream\n/Pattern cs /P1 scn 10 10 60 40 re f       \nendstream",
        b"<< /Type /Pattern /PaintType 1 %s /Matrix [0.9 0.1 -0.1 0.9 3 4] /Length 34 >>\n"
        b"stream\n0 0.4 0 RG 1 w 0 0 m 8 8 l S       \nendstream" % tile,
        b"<< /Type /Pattern /PaintType 2 %s /Length 34 >>\n"
        b"stream\n1 w 0 8 m 8 0 l S                  \nendstream" % tile))
