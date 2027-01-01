"""Teste de integração no Affinity real: motor -> plano -> script -> documento -> motor.

    python affinity/tests/run_in_affinity.py [--keep]

Precisa do Affinity aberto com o MCP ativo e com acesso à Área de Trabalho. Cria documentos novos
(graphicsync-teste*.af na Área de Trabalho) e não toca nos que estiverem abertos.
"""
import argparse
import json
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "engine")]

from affinity_mcp import Affinity  # noqa: E402
from graphicsync import plan as planning  # noqa: E402
from graphicsync import views as view_module  # noqa: E402
from graphicsync.exchange import import_pdf  # noqa: E402
from graphicsync.sources import Sources, signature  # noqa: E402
from graphicsync.store import Project  # noqa: E402
from tests import samples  # noqa: E402
from tests.test_texts import words  # noqa: E402

ADAPTER = (HERE.parent / "graphicsync.js").read_text(encoding="utf-8")
MARK = "@@RESULTADO@@"
SHAPES = """0.9 0.2 0.1 rg 420 420 120 80 re 450 440 60 40 re f*
0.1 0.6 0.2 rg 580 420 120 80 re 610 440 60 40 re f
0 0 0.8 RG 6 w 1 J 1 j 420 330 m 480 390 l 540 330 l S 0 J 0 j
q 0.866 0.5 -0.5 0.866 600 300 cm BT /F1 20 Tf 0.5 0 0.5 rg 0 0 Td (Rodado 12) Tj ET Q
BT /F1 14 Tf 80 Tz 0 0 0 rg 420 280 Td (Estreito) Tj 100 Tz ET"""


def sheet(*parts):
    return samples.sheet("\n".join(parts))


FIRST = [samples.HATCH, samples.WALL, samples.DOOR, samples.label("Cozinha"), SHAPES]


class Session:
    def __init__(self, folder):
        self.affinity, self.root = Affinity(), Path(folder) / "GraphicSync"
        desktop = self.js("return Application.userDesktopPath;")
        self.windows = f"{desktop}\\{self.root.parent.name}\\{self.root.name}"  # a mesma pasta, vista do Affinity
        self.root.mkdir()
        self.pdf = Path(folder) / "Planta.pdf"
        self.failures = 0

    def js(self, body):
        """Corre `body` com o script carregado. `body` devolve um valor convertível em JSON."""
        output = self.affinity.run(
            f"const GRAPHICSYNC_TEST = true;\n{ADAPTER}\nconst G = module.exports;\nconst result = (() => {{ {body} }})();\n"
            f"console.log('{MARK}' + JSON.stringify(result ?? null) + '{MARK}');")
        if output.count(MARK) != 2:
            raise RuntimeError(output)
        return json.loads(output.split(MARK)[1])

    def publish(self, *parts):
        data = sheet(*parts)
        self.pdf.write_bytes(data)
        import_pdf(self.root, self.pdf)
        return data

    @property
    def project(self):
        return Project(self.root).load()

    @property
    def layout(self):
        return self.project.manifest["layouts"][0]["source_layout_guid"]

    def state(self):
        return self.js("G.finishUndo(Document.current); return G.readState(Document.current);")

    def plan(self, **kwargs):
        state = self.state()
        planning.confirm_plan(self.project, state, late=True)  # como o programa: depois de um Ctrl+Z, conta o que lá está
        return planning.make_plan(self.project, state, **kwargs)

    def apply(self, plan):
        return self.js(f"return G.applyPlan(Document.current, {json.dumps(plan)}, {json.dumps(self.windows)});")

    def sync(self, **kwargs):
        plan = self.plan(**kwargs)
        if plan["instances"]:
            self.warnings = self.apply(plan)
            planning.confirm_plan(self.project, self.state())
        return plan

    def id_of(self, text=None, index=None):
        objects = [o for o in self.project.objects(self.layout) if o["status"] != "removed"]
        return next(o["source_object_id"] for i, o in enumerate(objects)
                    if i == index or (text and o["source_properties"].get("text") == text))

    def image(self):
        return self.affinity.render(self.js("return Document.current.sessionUuid;"))

    def check(self, name, condition, detail=""):
        self.failures += not condition
        print(f"{'OK    ' if condition else 'FALHA '} {name}{f': {detail}' if detail else ''}", flush=True)


CLOSE_TESTS = """for (const doc of [...Document.all])
    if (doc.path && doc.title.startsWith('graphicsync-teste')) { doc.save(); doc.close(); }"""

NEW_DOCUMENT = """
const { NewDocumentOptions } = require('/document.js'); const { UnitType } = require('/units.js');
const options = NewDocumentOptions.createDefault();
options.dpi = 300; options.units = UnitType.Millimetre; options.width = 297; options.height = 210;
const doc = Document.create(options);
doc.saveAs(Application.userDesktopPath + '\\\\graphicsync-teste.af');
return doc.path;"""

NODE = """const doc = Document.current; const all = G.findContainers(doc);
const find = (id, c = 0) => all[c].objects.find(o => o.tag.id === id).node;
const at = (x, y) => Transform.createTranslate(x * doc.dpi / 25.4, y * doc.dpi / 25.4);"""


PAGES = """const doc = Document.current;
return doc.spreads.toArray().map(spread => {
    const box = spread.getSpreadExtents(false, false, false);
    const sheets = G.findContainers(doc).filter(c => { let n = c.node; while (n.parent && !n.isSameNode(spread)) n = n.parent;
        return n.isSameNode(spread); });
    return { size: [box.width, box.height].map(v => Math.round(v * 25.4 / doc.dpi)), sheets: sheets.map(c => c.node.userDescription),
        objects: sheets.map(c => c.objects.length) };
});"""


def pages(session):
    """Várias folhas de uma vez: uma página para cada uma, ou por cima; depois atualizam-se todas."""
    from graphicsync.service import Pulse, Service
    hub = session.root.parent
    service = Service(hub, report=lambda *_: None)
    a3 = (1190.55, 841.89)
    drawings = {"Planta": samples.plan("Cozinha"), "Corte": samples.plan("Sala", size=a3), "Alçado": samples.plan("Quarto")}
    for name, data in drawings.items():
        (hub / f"{name}.pdf").write_bytes(data)
        service.add(hub / f"{name}.pdf")
    (root,) = service.roots
    windows = f"{session.windows.rsplit(chr(92), 1)[0]}\\{root.name}"
    cards = [{**card, "project": windows} for card in service.layouts[root]]
    stop = threading.Event()

    def engine():
        while not stop.wait(0.2):
            service.step()

    with Pulse(lambda: list(service.roots)):
        thread = threading.Thread(target=engine, daemon=True)
        thread.start()
        try:
            def place(target, chosen, **options):
                return session.js(f"""const lines = G.placeSheets({target}, {json.dumps(chosen)}, {json.dumps(options)});
                    const doc = Document.current;
                    if (!doc.path) doc.saveAs(Application.userDesktopPath + '\\\\graphicsync-teste-{time.time_ns()}.af');
                    return lines;""")
            lines = place("null", cards, newPage=True)
            found = session.js(PAGES)
            told = json.loads((root / "affinity" / "progress.json").read_text(encoding="utf-8"))
            session.check("o progresso diz que acabou", (told["step"], told["placed"], told["total"], told["sheet"]) == ("done", 3, 3, 3), str(told))
            sizes = {"Alçado": [297, 210], "Corte": [420, 297], "Planta": [297, 210]}
            session.check("uma página para cada folha, com o tamanho dela e por ordem", lines[0].startswith("3 de 3")
                          and [(p["sheets"], p["size"]) for p in found] == [([c["name"]], sizes[c["name"]]) for c in cards],
                          f"{lines[:4]} {found}")
            count = [p["objects"][0] for p in found]
            place("Document.current", cards[1:2], newPage=True)
            found = session.js(PAGES)
            session.check("mais uma, numa página nova", len(found) == 4 and found[3]["size"] == sizes[cards[1]["name"]]
                          and found[3]["objects"] == [count[1]], str(found))
            place("Document.current", cards[:1], newPage=False)
            after = session.js(PAGES)
            session.check("por cima, na página atual", len(after) == 4 and sum(len(p["sheets"]) for p in after) == 5, str(after))
            session.js(CLOSE_TESTS)
            lines = place("null", cards, newPage=True, press=True)
            press_found = session.js(PAGES)
            session.check("o mesmo num documento novo em CMYK", lines[0].startswith("3 de 3") and [p["size"] for p in press_found]
                          == [sizes[c["name"]] for c in cards] and session.js("return G.isPress(Document.current);"), str(press_found))
            session.js(CLOSE_TESTS)
            lines = place("null", cards, newPage=True)
            place("Document.current", cards[1:2], newPage=True)
            place("Document.current", cards[:1], newPage=False)
            for name, data in drawings.items():
                (hub / f"{name}.pdf").write_bytes(samples.plan(f"Novo {name}", size=a3 if name == "Corte" else samples.A4))
            limit = time.monotonic() + 30
            while time.monotonic() < limit and not all(Sources(root).find(n)["seen"] == list(signature(hub / f"{n}.pdf")) for n in drawings):
                time.sleep(0.5)
            texts = session.js(f"""const doc = Document.current;
                const answer = G.requestPlan(doc, {json.dumps(windows)}, []).plan;
                G.applyPlan(doc, answer, {json.dumps(windows)});
                return G.findContainers(doc).map(c => c.objects.filter(o => o.node.isTextNode).map(o => o.node.text).join(' '));""")
            session.check("atualizar chega a todas as páginas", len(texts) == 5 and all("Novo" in t for t in texts), str(texts))
        finally:
            stop.set()
            thread.join()


def image_difference(data, jpeg):
    """Fração de píxeis claramente diferentes entre o PDF e a imagem do Affinity, com 1 px de folga."""
    import io
    import numpy as np
    import pypdfium2 as pdfium
    from PIL import Image, ImageFilter
    shot = Image.open(io.BytesIO(jpeg)).convert("L")
    page = pdfium.PdfDocument(data)[0]
    # O PDFium desenha as linhas finas com pelo menos 1 px: desenhar maior e reduzir dá a espessura real.
    reference = page.render(scale=4 * shot.width / page.get_width()).to_pil().convert("L").resize(shot.size, Image.BOX)
    a, b = shot.filter(ImageFilter.GaussianBlur(1.2)), reference.filter(ImageFilter.GaussianBlur(1.2))
    return float((abs(np.asarray(a, dtype=int) - np.asarray(b, dtype=int)) > 60).mean())


def run(session):
    s, check = session, session.check
    path = s.js(NEW_DOCUMENT)
    first = s.publish(*FIRST)
    s.sync(place=[s.layout])
    check("colocar Layout", s.plan()["instances"] == [], f"{len(s.state()['instances'][0]['objects'])} objetos")
    difference = image_difference(first, s.image())
    check("aspeto igual ao PDF", difference < 0.01, f"{difference:.2%} dos píxeis diferentes; avisos {s.warnings}")

    state = s.js("const d = Document.current; const p = d.path; d.save(); d.close(); Document.load(p);"
                 " return G.readState(Document.current);")
    check("guardar e reabrir não parece alteração",
          state["document"]["path"] == path and not any(o["changed"] for o in state["instances"][0]["objects"]),
          str([o["changed"] for o in state["instances"][0]["objects"] if o["changed"]][:2]))

    # O utilizador trabalha: pinta, move tudo, junta um objeto seu, agrupa e apaga.
    label, rotated, narrow, wall = s.id_of("Cozinha"), s.id_of("Rodado 12"), s.id_of("Estreito"), s.id_of(index=1)
    s.js(NODE + f"""
        const red = FillDescriptor.createSolid(Colour.createRGBA8({{r: 255, g: 0, b: 0, alpha: 255}}), BlendMode.Normal);
        const pick = n => Selection.create(doc, n);
        doc.executeCommand(DocumentCommand.createFormatText(pick(find('{label}')), StoryDelta.createBrushFill(red)));
        doc.executeCommand(DocumentCommand.createTransform(pick(all[0].node), at(10, 5)));
        doc.executeCommand(DocumentCommand.createTransform(pick(find('{rotated}')), at(3, 0)));
        doc.executeCommand(DocumentCommand.createDeleteSelection(pick(find('{narrow}'))));
        doc.executeCommand(DocumentCommand.createSetOpacity(pick(find('{wall}')), 0.5));
        const builder = CurveBuilder.create(); builder.beginXY(50, 50); builder.lineToXY(900, 400);
        const poly = PolyCurve.create(); poly.addCurve(builder.createCurve());
        const add = AddChildNodesCommandBuilder.create(); add.setInsertionTarget(all[0].node);
        const mine = PolyCurveNodeDefinition.create(poly, FillDescriptor.createNone(), red, LineStyleDescriptor.createDefault(9), FillDescriptor.createNone());
        mine.userDescription = 'MANUAL'; add.addNode(mine);
        doc.executeCommand(add.createCommand(false, NodeChildType.Main));""")
    changed = {o["source_object_id"]: sorted(o["changed"]) for o in s.state()["instances"][0]["objects"]}
    check("alterações locais detetadas", changed.get(label) == ["fill"] and changed.get(wall) == ["opacity"]
          and changed.get(rotated) == ["transform"] and narrow not in changed, json.dumps(list(changed.values())))
    boxes = s.js(NODE + f"const b = find('{rotated}').spreadBaseBox, k = doc.dpi / 25.4; return [b.x / k, b.y / k];")

    # A origem muda: texto, geometria, um objeto novo no meio e um rodado que mudou de sítio.
    before = {o["source_object_id"] for o in s.state()["instances"][0]["objects"]}
    second = [samples.HATCH, samples.WALL.replace("300 250 l 100 250", "300 270 l 100 270"),
              "0 0.5 0.5 RG 3 w 120 120 m 280 120 l S", samples.DOOR, samples.label("Sala de estar"),
              SHAPES.replace("600 300 cm", "620 310 cm")]
    s.publish(*second)
    plan = s.sync()
    operations = {o["object_id"]: o for o in plan["instances"][0]["operations"]}
    check("plano só com o que mudou", plan["conflicts"] == [] and sorted(o["op"] for o in operations.values())
          == ["create", "update", "update", "update"], ", ".join(o["op"] for o in operations.values()))
    result = s.js(NODE + f"""
        const box = n => {{ const b = n.spreadBaseBox, k = doc.dpi / 25.4; return [b.x / k, b.y / k, b.width / k, b.height / k]; }};
        return {{ text: find('{label}').text, ids: all[0].objects.map(o => o.tag.id), opacity: find('{wall}').globalOpacity,
            wall: box(find('{wall}')), rotated: box(find('{rotated}')),
            manual: all[0].node.children.toArray().filter(n => n.userDescription === 'MANUAL').length,
            fill: find('{label}').storyInterface.story.getGlyphAtts(0).brushFill.fill.colour.rgba8 }};""")
    check("texto atualizado, cor do utilizador mantida", result["text"] == "Sala de estar" and result["fill"]["r"] == 255)
    check("geometria nova no sítio onde o utilizador a pôs",
          abs(result["wall"][0] - (100 / 72 * 25.4 + 10)) < 0.6 and abs(result["wall"][3] - 170 / 72 * 25.4) < 0.6
          and abs(result["opacity"] - 0.5) < 0.01, f"caixa {[round(v, 2) for v in result['wall']]}")
    moved = [b - a for a, b in zip(boxes, result["rotated"])]
    check("deslocamento da origem soma-se ao do utilizador", abs(moved[0] - 20 / 72 * 25.4) < 0.1 and abs(moved[1] + 10 / 72 * 25.4) < 0.1,
          f"{[round(v, 2) for v in moved]} mm")
    check("objeto manual e apagado respeitados", result["manual"] == 1 and narrow not in result["ids"])
    source = [o["source_object_id"] for o in s.project.objects(s.layout) if o["source_object_id"] != narrow]
    check("objeto novo na ordem certa", result["ids"] == source and len(set(source) - before) == 1)
    check("segunda sincronização sem nada a fazer", s.plan()["instances"] == [])

    # A origem traz a parede para a frente da porta e o último objeto para o fundo.
    shuffled = [SHAPES, second[0], *second[2:5], second[1]]
    s.publish(*shuffled)
    s.sync()
    ids = [o["source_object_id"] for o in s.state()["instances"][0]["objects"]]
    check("nova ordem da origem", ids == [o["source_object_id"] for o in s.project.objects(s.layout)
          if o["source_object_id"] != narrow and o["status"] != "removed"] and s.plan()["instances"] == [])
    s.publish(*second)
    s.sync()

    # Conflito, decisão e reposição.
    s.js(NODE + f"doc.executeCommand(DocumentCommand.createSetText(wholeText(doc, find('{label}')), 'Living'));")
    third = [p.replace("Sala de estar", "Quarto") for p in second]
    s.publish(*third)
    plan = s.sync()
    instance = s.state()["instances"][0]["destination_instance_id"]
    check("conflito não altera nada", [c["property"] for c in plan["conflicts"]] == ["text.content"]
          and s.js(NODE + f"return find('{label}').text;") == "Living")
    planning.resolve_conflict(s.project, instance, label, "source")
    s.sync()
    check("aceitar a origem", s.js(NODE + f"return find('{label}').text;") == "Quarto" and s.plan()["instances"] == [])
    planning.reset_override(s.project, instance, label)
    planning.reset_override(s.project, instance, rotated)
    planning.reset_override(s.project, instance, wall)
    planning.restore_deleted(s.project, instance, narrow)
    s.sync()
    changed = {o["source_object_id"]: sorted(o["changed"]) for o in s.state()["instances"][0]["objects"]}
    check("repor cor, posição, opacidade e apagado", not any(changed.get(i, ["?"]) for i in (label, rotated, wall, narrow)),
          str({i: changed.get(i, "?") for i in (label, rotated, wall, narrow)}))

    # Tudo ou nada, e anular.
    count = s.js("return Document.current.history.position;")
    s.publish(*[p.replace("Quarto", "Hall") for p in third])
    plan = s.plan()
    broken = json.loads(json.dumps(plan))
    broken["instances"][0]["operations"].append(
        {"op": "create", "object_id": "x", "hash": "x", "after": None, "source": {"type": "path", "commands": [["?"]], "fill": None, "stroke": None}})
    try:
        s.apply(broken)
        check("falha a meio", False, "devia ter falhado")
    except RuntimeError:
        check("falha a meio repõe o documento", s.js(NODE + f"return find('{label}').text;") == "Quarto"
              and s.js("return Document.current.history.position;") == count)
    plan = s.sync()
    s.js("Document.current.undo(); return null;")
    recovered = s.sync()
    changed = [o["changed"] for o in s.state()["instances"][0]["objects"] if o["changed"]]
    check("anular não estraga a sincronização seguinte",
          s.js(NODE + f"return find('{label}').text;") == "Hall" and s.plan()["instances"] == [],
          str(changed))
    check("anular não cria edições locais falsas", changed == [])
    children = "return G.findContainers(Document.current)[0].node.children.toArray().length;"
    total = s.js(children)
    s.publish("1 0 0 RG 2 w 20 20 m 60 20 l S", *[p.replace("Quarto", "Hall") for p in third])
    s.sync()
    s.js("Document.current.undo(); return null;")
    s.state()
    undone = s.js(children)
    s.sync()
    check("anular uma criação não deixa restos", (undone, s.js(children)) == (total, total + 1), f"{total} -> {undone} -> {s.js(children)}")

    # Cópia manual (Ctrl+J) e cópia do ficheiro.
    s.js(NODE + "all[0].node.duplicate();")
    plan = s.plan()
    check("cópia por registar é bloqueada", plan["instances"] == [] and "Registar" in " ".join(plan["warnings"]))
    s.js(NODE + "G.registerCopies(doc, [all[1]]);")
    copies = s.state()["instances"]
    s.publish(*[p.replace("Quarto", "Hall 2") for p in third])
    plan = s.sync()
    check("cópia registada sincroniza em separado", len(plan["instances"]) == 2
          and len({c["destination_instance_id"] for c in copies}) == 2 and s.plan()["instances"] == [])


USER = """
const messages = [];
Application.alert = text => messages.push(text);
Application.confirm = text => { messages.push(text); return ANSWERS.length ? ANSWERS.shift() : true; };
Application.chooseFile = () => PROJECT + '\\\\graphicsync.manifest.json';
Object.defineProperty(Application, 'userDesktopPath', { value: '', configurable: true }); // sem pasta de trabalho
// CHOICE: início das opções a escolher, uma por lista; null cancela a janela.
Dialog.create = () => ({ addColumn: () => ({ addGroup: () => ({
    addStaticText: (label, text) => { messages.push(text); return {}; },
    addComboBox: (label, items) => ({ selectedIndex: Math.max(0, items.findIndex(i => (CHOICE ?? []).some(c => i.startsWith(c)))) }) }) }),
    runModal: () => CHOICE ? DialogResult.Ok : DialogResult.Cancel });
G.main();
return messages;"""


def texts(session):
    """Palavras e linhas juntas num só texto, e a formatação de cada um quando o conteúdo muda."""
    s, check = session, session.check
    s.js(NEW_DOCUMENT)
    big = words("Aa ", "Bb", size=40, y=450)
    note = [words("Aa ", "C", size=9, y=300 - 11 * i) for i in range(3)]
    data = s.publish(big, samples.HATCH, *note)
    s.sync(place=[s.layout])
    read = NODE + """const info = id => { const n = find(id), story = n.storyInterface.story, a = story.getGlyphAtts(0);
        return [n.text, a.height, story.getParagraphAtts(0).absoluteLeading, a.brushFill.fill.colour.rgba8.r]; };"""
    title, label = s.id_of("Aa Bb"), s.id_of("Aa C\nAa C\nAa C")
    height, leading = s.js(read + f"return info('{label}');")[1:3]
    k = 300 / 72
    check("palavras e linhas num só texto", len(s.state()["instances"][0]["objects"]) == 3
          and abs(height - 9 * k) < 0.1 and abs(leading - 11 * k) < 0.1, f"altura {height:.2f}, entrelinha {leading:.2f}")
    check("aspeto igual ao PDF", (d := image_difference(data, s.image())) < 0.002, f"{d:.2%}")
    s.js(NODE + f"""const red = FillDescriptor.createSolid(Colour.createRGBA8({{r: 255, g: 0, b: 0, alpha: 255}}), BlendMode.Normal);
        doc.executeCommand(DocumentCommand.createFormatText(Selection.create(doc, find('{title}')), StoryDelta.createBrushFill(red)));""")
    data = s.publish(big, samples.HATCH, *(words("Aa ", "B", size=9, y=300 - 13 * i) for i in range(4)))
    plan = s.sync()
    found = s.js(read + f"return info('{label}');")
    check("etiqueta atualizada no mesmo texto", [o["op"] for o in plan["instances"][0]["operations"]] == ["update"]
          and found[0] == "\n".join(["Aa B"] * 4) and abs(found[2] - 13 * k) < 0.1, str(found))
    check("não herda a formatação de outro texto", abs(found[1] - 9 * k) < 0.1 and found[3] == 0
          and s.js(read + f"return info('{title}');")[3] == 255)
    check("nada fica por aplicar", s.plan()["instances"] == [])


def moved(session):
    """A folha inteira rodada, ampliada e deslocada pelo utilizador: o que vem depois tem de a acompanhar."""
    s, check = session, session.check
    s.js(NEW_DOCUMENT)
    s.publish(*FIRST)
    s.sync(place=[s.layout])
    turn = NODE + """const c = G.findContainers(doc)[0], there = Transform.createTranslate(700, 90)
        .multiply(Transform.createRotate(0.4)).multiply(Transform.createScale(1.7, 1.7));
        const turn = t => doc.executeCommand(DocumentCommand.createTransform(Selection.create(doc, c.node), t));"""
    s.js(turn + "turn(there); return null;")
    data = s.publish(*FIRST[:3], samples.label("Cozinha", x=165, y=180), SHAPES, samples.label("Novo", x=300, y=120))
    plan = s.sync()
    s.js(turn + """G.setBackground(doc, c, { width_mm: 297, height_mm: 210 }, true); turn(there.inverted); return null;""")
    check("folha deslocada: novos e alterados no sítio", (d := image_difference(data, s.image())) < 0.0003,
          f"{d:.2%}; {[o['op'] for o in plan['instances'][0]['operations']]}")
    box = s.js(turn + """const b = G.backgroundOf(c.node).getSpreadBaseBox(), e = doc.currentSpread.getSpreadExtents();
        return [b.x, b.y, b.width - e.width, b.height - e.height].map(Math.round);""")
    check("folha deslocada: o fundo cobre a folha", all(abs(v) <= 1 for v in box), str(box))
    check("folha deslocada: nada fica por aplicar", s.plan()["instances"] == [])


def views(session):
    """Um grupo por vista do Archicad: aspeto, objetos novos no grupo certo, ordem, nomes e respeito pelo que o utilizador fez."""
    s, check = session, session.check
    s.js(NEW_DOCUMENT)
    border, stamp = "0 G 1 w 20 20 800 555 re S", samples.label("Carimbo", x=640, y=40)
    left, right = [samples.HATCH, samples.WALL, samples.DOOR, samples.label("Cozinha")], [SHAPES]
    frames = [{"guid": "vista-a", "name": "Planta", "bounds_mm": [30, 60, 142, 180]},
              {"guid": "vista-b", "name": "Corte A", "bounds_mm": [144, 20, 262, 120]}]

    def publish(*parts):
        data = s.publish(*parts)
        project = s.project
        view_module.update_layout(project, project.layout(s.layout), frames)
        project.save()
        return data

    def tree():
        """Nomes dos grupos e, em cada um, quantos objetos tem; os soltos contam-se um a um."""
        return s.js(NODE + """return all[0].node.children.toArray().map(n =>
            n.hasKey('graphicsync.object') ? 1 : [n.userDescription, n.children.toArray().filter(c => c.hasKey('graphicsync.object')).length]);""")

    def same(data, name):
        check(name, (d := image_difference(data, s.image())) < 0.0003, f"{d:.2%}; {tree()}")

    data = publish(border, *left, *right, stamp)
    s.sync(place=[s.layout])
    same(data, "vistas: aspeto igual ao PDF")
    check("vistas: um grupo para cada uma, o resto solto", tree() == [1, ["Planta", 4], ["Corte A", 5], 1], str(tree()))

    shift = NODE + """const group = [...G.viewGroups(all[0].node).values()].find(g => g.node.userDescription === 'Corte A').node;
        const shift = t => doc.executeCommand(DocumentCommand.createTransform(Selection.create(doc, group), t));
        const there = at(30, 60).multiply(Transform.createScale(1.5, 1.5));"""
    s.js(shift + "shift(there); return null;")
    line = "0 0.5 0 RG 3 w %d %d m %d %d l S"
    changed = [border, line % (110, 110, 180, 130), *left[:3], samples.label("Cozinha", x=160, y=180), line % (120, 230, 280, 240),
               line % (430, 480, 690, 490), SHAPES.replace("600 300 cm", "605 305 cm"), line % (430, 300, 690, 290), stamp, line % (650, 30, 700, 30)]
    data = publish(*changed)
    s.sync()
    s.js(shift + "shift(there.inverted); return null;")
    same(data, "vista deslocada: novos e alterados acompanham-na")
    check("vistas: cada objeto novo no seu grupo", tree() == [1, ["Planta", 6], ["Corte A", 7], 1, 1], str(tree()))
    check("vistas: nada fica por aplicar", s.plan()["instances"] == [])

    data = publish(border, *changed[7:10], *changed[1:7], *changed[10:])
    s.sync()
    same(data, "vistas trocadas de ordem")
    check("vistas: os grupos trocam inteiros", tree() == [1, ["Corte A", 7], ["Planta", 6], 1, 1] and s.plan()["instances"] == [], str(tree()))

    frames[1]["name"] = "Corte B"
    s.js(NODE + """const g = G.viewGroups(all[0].node).get('vista-a').node;
        doc.executeCommand(DocumentCommand.createSetDescription(Selection.create(doc, g), 'Minha planta')); return null;""")
    publish(border, *changed[7:10], *changed[1:7], *changed[10:], line % (650, 25, 700, 25))
    s.sync()
    check("vistas: nome novo do Archicad, sem mudar o do utilizador", tree() == [1, ["Corte B", 7], ["Minha planta", 6], 1, 1, 1], str(tree()))

    s.js(NODE + """const g = G.viewGroups(all[0].node).get('vista-a').node;
        doc.executeCommand(DocumentCommand.createMoveNodes(Selection.create(doc, g.children.toArray()), g, NodeMoveType.After, NodeChildType.Main));
        doc.executeCommand(DocumentCommand.createDeleteSelection(Selection.create(doc, g))); return null;""")
    data = publish(border, *changed[7:10], *changed[1:7], line % (120, 120, 280, 120), *changed[10:], line % (650, 25, 700, 25))
    s.sync()
    same(data, "vista desagrupada pelo utilizador continua a atualizar")
    check("vistas: não se volta a agrupar", tree() == [1, ["Corte B", 7], *[1] * 10] and s.plan()["instances"] == [], str(tree()))

    # O título do desenho é pintado no fim da folha, mas anda com a vista.
    s.js(NEW_DOCUMENT.replace("graphicsync-teste", "graphicsync-teste-real"))
    title = ["0 G 0.5 w 85 54 m 402 54 l S", samples.label("Minha vista", x=200, y=58, size=9)]
    frames[0]["name"] = "Minha vista"
    data = publish(border, *left, *right, stamp, *title)
    s.sync(place=[s.layout])
    same(data, "título no grupo: aspeto igual ao PDF")
    check("título no grupo da vista", tree() == [1, ["Minha vista", 6], ["Corte B", 5], 1], str(tree()))
    data = publish(border, *left, *right, stamp, title[0], samples.label("Minha vista 1:50", x=200, y=58, size=9))
    s.sync()
    same(data, "título alterado")
    check("título continua no grupo", tree() == [1, ["Minha vista", 6], ["Corte B", 5], 1] and s.plan()["instances"] == [], str(tree()))
    # Um desenho novo no Layout, numa folha já colocada.
    sheet_parts = [border, *left, *right, stamp, title[0], samples.label("Minha vista 1:50", x=200, y=58, size=9)]
    frames.append({"guid": "vista-c", "name": "Pormenor", "bounds_mm": [144, 130, 262, 180]})
    detail = [f"{colour} rg {450 + 30 * i} {100 + 12 * i} 60 40 re f" for i, colour in enumerate(("1 0 0", "0 1 0", "0 0 1"))]
    data = publish(*sheet_parts, *detail)
    s.sync()
    same(data, "vista nova: aspeto igual ao PDF")
    check("vista nova: inteira no seu grupo", tree()[-1] == ["Pormenor", 3] and s.plan()["instances"] == [], str(tree()))
    # As vistas que o utilizador juntou num grupo dele não saem de lá quando a ordem muda.
    s.js(NODE + """const g = addNodes(doc, [ContainerNodeDefinition.create('GRUPO')], all[0].node)[0], views = G.viewGroups(all[0].node);
        for (const id of ['vista-b', 'vista-c'])
            doc.executeCommand(DocumentCommand.createMoveNodes(Selection.create(doc, views.get(id).node), g, NodeMoveType.Inside, NodeChildType.Main));""")
    publish(border, *detail, *left, *right, *sheet_parts[-3:])
    s.sync()
    held = s.js(NODE + "return all[0].node.children.toArray().filter(n => n.userDescription === 'GRUPO').map(n => n.children.toArray().length);")
    check("vistas agrupadas pelo utilizador ficam juntas", held == [2] and s.plan()["instances"] == [], str(held))


def guards(session):
    """O que protege o trabalho do utilizador em casos menos comuns."""
    s, check = session, session.check
    mine = """const builder = CurveBuilder.create(); builder.beginXY(50, 50); builder.lineToXY(900, 400);
        const poly = PolyCurve.create(); poly.addCurve(builder.createCurve());
        const red = FillDescriptor.createSolid(Colour.createRGBA8({r: 255, g: 0, b: 0, alpha: 255}), BlendMode.Normal);
        const put = (target, name) => { const add = AddChildNodesCommandBuilder.create(); add.setInsertionTarget(target);
            const line = PolyCurveNodeDefinition.create(poly, FillDescriptor.createNone(), red, LineStyleDescriptor.createDefault(9), FillDescriptor.createNone());
            line.userDescription = name; add.addNode(line); doc.executeCommand(add.createCommand(false, NodeChildType.Main)); };
        const names = () => { const found = []; const visit = n => { if (/^MEU/.test(n.userDescription)) found.push(n.userDescription);
            n.children?.toArray().forEach(visit); }; doc.spreads.toArray().forEach(visit); return found.join(); };"""
    square = "0.2 0.4 0.8 rg 100 400 80 60 re f"
    s.js(NEW_DOCUMENT)
    s.publish(samples.HATCH, samples.WALL, samples.label("Cozinha"), square)
    s.sync(place=[s.layout])
    wall, label = s.id_of(index=1), s.id_of("Cozinha")

    # Uma textura dentro de uma forma que o Archicad apaga; outra que passa de um contorno para dois sobrepostos.
    s.js(NODE + mine + f"put(find('{wall}'), 'MEU 1'); put(find('{wall}'), 'MEU 2');")
    data = s.publish(samples.HATCH, samples.label("Cozinha"), "0.2 0.4 0.8 rg 100 400 80 60 re 120 410 40 30 re f")
    s.sync()
    check("o que está dentro de um desenho apagado fica", s.js(NODE + mine + "return names();") == "MEU 1,MEU 2", str(s.warnings))
    s.js(NODE + "for (const n of all[0].node.children.toArray()) if (/^MEU/.test(n.userDescription))"
                " doc.executeCommand(DocumentCommand.createDeleteSelection(Selection.create(doc, n)));")
    difference = image_difference(data, s.image())
    check("contornos sobrepostos não abrem buracos", difference < 0.0005, f"{difference:.3%}")

    # Uma palavra a vermelho no meio de um texto que muda no Archicad: decide o utilizador.
    s.js(NODE + mine + f"""const n = find('{label}'), r = n.storyInterface.storyRange; r.begin = 2; r.end = 5;
        const pick = Selection.create(doc, n); pick.addSubSelectionForNode(n, TextSelection.create([r]));
        doc.executeCommand(DocumentCommand.createFormatText(pick, StoryDelta.createBrushFill(red)));""")
    s.publish(samples.HATCH, samples.label("Sala"), "0.2 0.4 0.8 rg 100 400 80 60 re 120 410 40 30 re f")
    plan = s.plan()
    check("formatação parcial é uma decisão", [c["property"] for c in plan["conflicts"]] == ["text.content"], str(plan["conflicts"])[:200])
    planning.resolve_conflict(s.project, s.state()["instances"][0]["destination_instance_id"], label, "source")
    s.sync()
    check("e aceita-se a do Archicad", s.js(NODE + f"return find('{label}').text;") == "Sala" and not s.plan()["instances"])

    # A palavra a vermelho, e no Archicad só muda a cor ou o tamanho do texto.
    red_word = NODE + mine + f"""const n = find('{label}'), r = n.storyInterface.storyRange; r.begin = 1; r.end = 3;
        const pick = Selection.create(doc, n); pick.addSubSelectionForNode(n, TextSelection.create([r]));
        doc.executeCommand(DocumentCommand.createFormatText(pick, StoryDelta.createBrushFill(red)));"""
    s.js(red_word)
    rest = [samples.HATCH, "0.2 0.4 0.8 rg 100 400 80 60 re 120 410 40 30 re f"]
    s.publish(rest[0], samples.label("Sala").replace("0 0 0 rg", "0 0 1 rg"), rest[1])
    plan = s.plan()
    check("cor de uma palavra e cor nova no Archicad é uma decisão", "fill" in [c["property"] for c in plan["conflicts"]], str(plan["conflicts"])[:200])
    s.publish(rest[0], samples.label("Sala"), rest[1])
    check("e desaparece se o Archicad voltar atrás", not s.plan()["conflicts"])
    s.js("const doc = Document.current; doc.undo();")

    # Outra página ativa, e um erro a meio: não muda nada e volta-se à mesma página.
    s.js("""const doc = Document.current; doc.executeCommand(DocumentCommand.createAddPages(0, true, 1));
        doc.executeCommand(DocumentCommand.createSetCurrentSpread(doc.spreads.toArray()[1]));""")
    s.publish(samples.HATCH, samples.WALL, samples.label("Quarto"), square)
    plan, before = s.plan(), json.dumps(s.state()["instances"])
    broken = json.loads(json.dumps(plan))
    broken["instances"][0]["operations"].append({"op": "create", "object_id": "x", "hash": "x", "after": None,
                                                 "source": {"type": "text"}})
    failed = s.js(f"try {{ G.applyPlan(Document.current, {json.dumps(broken)}, 'C:'); return 'passou'; }} catch (error) {{ return 'falhou'; }}")
    check("erro a meio não deixa nada", failed == "falhou" and json.dumps(s.state()["instances"]) == before)
    s.apply(plan)
    planning.confirm_plan(s.project, s.state())
    check("atualizar com outra página ativa", s.plan()["instances"] == [] and s.js(
        "const doc = Document.current; return doc.currentSpread.isSameNode(doc.spreads.toArray()[1]);"))
    s.js("const doc = Document.current; const [c] = G.findContainers(doc);"
         "G.setBackground(doc, c, { width_mm: 297, height_mm: 210 }, true);")
    check("fundo com outra página ativa", s.js(NODE + "return !!G.backgroundOf(all[0].node);"))

    # Anular em parte e trabalhar a seguir: pergunta antes de anular o trabalho.
    s.publish(samples.HATCH, samples.WALL, samples.label("Sótão"), square, "0 0 1 RG 2 w 120 120 m 280 120 l S")
    s.apply(s.plan())
    s.js("const doc = Document.current; doc.undo(); doc.undo();")
    s.js(NODE + mine + "put(doc.currentSpread, 'MEU 3');")
    answer = s.js(NODE + mine + """const confirm = Application.confirm; let asked = 0;
        Object.defineProperty(Application, 'confirm', { configurable: true, value: () => { asked += 1; return false; } });
        let error = ''; try { G.finishUndo(doc); } catch (e) { error = e.message; }
        Object.defineProperty(Application, 'confirm', { configurable: true, value: confirm }); return [asked, error, names()];""")
    check("trabalho feito depois de anular não se perde sem perguntar", answer[0] == 1 and "MEU 3" in answer[2], str(answer))
    s.js("G.finishUndo(Document.current, false);")
    check("anulado até ao fim", not s.js("return G.readState(Document.current).instances[0].objects.some(o => Object.keys(o.changed).length);"))

    # Ctrl+A apanha os objetos e não a camada: é a folha que se moveu.
    base = [samples.HATCH, samples.WALL, samples.label("Sótão"), square, "0 0 1 RG 2 w 120 120 m 280 120 l S"]
    s.publish(*base)
    s.sync()
    s.js(NODE + """doc.executeCommand(DocumentCommand.createSetCurrentSpread(doc.spreads.toArray()[0]));
        doc.executeCommand(DocumentCommand.createSelectAll(false)); doc.executeCommand(DocumentCommand.createTransform(doc.selection, at(10, -5)));""")
    check("Ctrl+A e arrastar não altera cada objeto", not any(o["changed"] for o in s.state()["instances"][0]["objects"]))
    data = s.publish(*base[:2], samples.label("Sótão novo", x=170, y=180), *base[3:4], "1 0 0 RG 3 w 400 200 m 500 260 l S", samples.label("Nota", x=420, y=300))
    plan = s.sync()
    check("e o que é apagado no Archicad sai", not plan["conflicts"] and s.plan()["instances"] == [], str(plan["conflicts"])[:200])
    check("nem depois", not any(o["changed"] for o in s.state()["instances"][0]["objects"]))
    s.js(NODE + """const layer = all[0].node; G.setBackground(doc, all[0], { width_mm: 297, height_mm: 210 }, true);
        const pick = Selection.create(doc, layer); doc.executeCommand(DocumentCommand.createTransform(pick, at(-10, 5)));""")
    difference = image_difference(data, s.image())
    check("o que é novo aparece junto do resto, com o Fundo", difference < 0.0005, f"{difference:.3%}")

    # Mudar o dpi do documento para metade é isto: a camada a 50 %, com o que está dentro na escala antiga.
    line = "0 0.5 0 RG 3 w 400 100 m 500 160 l S"
    width = "const all = G.findContainers(Document.current); return [all[0].node.transformInterface.transform.data[0], ...all[0].objects.slice(-1).map(o => { const c = o.node.curvesInterface.polyCurve.curves.toArray()[0]; return Math.abs(c.getPoint(c.pointCount - 1).x - c.getPoint(0).x); })];"
    s.js(NODE + """const tag = JSON.parse(all[0].node.getValueForKey('graphicsync.instance'));
        doc.executeCommand(DocumentCommand.createSetTagValueForKey(Selection.create(doc, all[0].node), 'graphicsync.instance', JSON.stringify({ ...tag, dpi: 600 })));""")
    s.publish(*base, line)
    s.sync()
    check("o que é novo usa o dpi com que a folha foi colocada", abs(s.js(width)[1] - 100 / 72 * 600) < 1, str(s.js(width)))

    # Um objeto do Archicad dentro de outro deixa de se atualizar: tem de se dizer.
    s.js(NODE + """const [a, b] = all[0].objects.map(o => o.node);
        doc.executeCommand(DocumentCommand.createMoveNodes(Selection.create(doc, b), a, NodeMoveType.Inside, NodeChildType.Main));""")
    check("objeto posto dentro de outro é contado", s.js("return G.strayObjects(Document.current);") == 1)
    s.js("Document.current.undo();")

    # Muitos objetos: poucos passos no histórico, que só guarda 1024.
    many = [f"0 G 1 w {50 + i % 40 * 15} {100 + i // 40 * 12} m {60 + i % 40 * 15} {100 + i // 40 * 12} l S" for i in range(600)]
    s.publish(*many)
    s.sync()
    moved = [line.replace("0 G", "1 0 0 RG") for line in reversed(many)]
    s.publish(*moved)
    start = s.js("return Document.current.history.position;")
    s.sync()
    steps = s.js("return Document.current.history.position;") - start
    check("poucos passos no histórico", 0 < steps < 30 and s.plan()["instances"] == [], f"{steps} passos")

    # Grupo do utilizador: a ordem nova do Archicad não lhe tira objetos.
    s.js(NODE + """const g = addNodes(doc, [ContainerNodeDefinition.create('GRUPO')], all[0].node)[0], pick = all[0].objects.slice(3, 6).map(o => o.node);
        moveNode = (node, target, type) => doc.executeCommand(DocumentCommand.createMoveNodes(Selection.create(doc, node), target, type, NodeChildType.Main));
        moveNode(g, pick[2], NodeMoveType.After); pick.forEach(node => moveNode(node, g, NodeMoveType.Inside));""".replace("moveNode = (", "const moveNode = ("))
    s.publish(*reversed(moved))
    plan = s.sync()
    held = s.js(NODE + "return all[0].node.children.toArray().filter(n => n.userDescription === 'GRUPO').map(n => n.children.toArray().length);")
    check("grupo do utilizador fica inteiro", held == [3] and plan["instances"][0]["order"] and s.plan()["instances"] == [], str(held))


def exchange(session):
    """O script inteiro, com o motor a correr ao lado. Só as janelas são simuladas."""
    s, check = session, session.check
    s.js(NEW_DOCUMENT)
    s.publish(*FIRST)
    engine = subprocess.Popen([sys.executable, "-B", "-m", "graphicsync.cli", "run", str(s.root)],
                              cwd=HERE.parents[1] / "engine", stdout=subprocess.DEVNULL)

    def user(choice, *answers):
        time.sleep(0.3)
        return s.js(f"const CHOICE = {json.dumps(choice)}, ANSWERS = {json.dumps(answers)}, PROJECT = {json.dumps(s.windows)};{USER}")

    try:
        said = user(["Planta", "Neste documento"])
        check("colocar pela janela", "Feito" in said[-1] and len(s.project.manifest["instances"]) == 1, said[-1])
        said = user(["Fechar"])
        check("nada para atualizar", said == ["Está tudo em dia."], str(said))
        tag = s.js(NODE + "return doc && G.findContainers(doc)[0].tag.project;")
        check("o documento lembra-se da pasta", tag == s.windows, tag)
        look = NODE + """const c = G.findContainers(doc)[0], b = G.backgroundOf(c.node), kids = c.node.children.toArray();
            return [!!b, !!b?.isVisible, b ? b.isEditable : null, kids[0].hasKey('graphicsync.background')];"""
        before = s.js(look)
        said = user(["Pôr o fundo"])
        shown = s.js(look)
        check("pôr o fundo branco, no fundo e trancado", not before[0] and shown == [True, True, False, True], f"{before} {shown} {said[-1]}")
        user(["Tirar o fundo"])
        hidden = s.js(look)
        user(["Pôr o fundo"])
        check("tirar e voltar a pôr usa a mesma camada", hidden[:2] == [True, False] and s.js(look) == shown
              and s.plan()["instances"] == [], str(hidden))
        # Só se exporta o PDF por cima: é o motor que dá pela mudança.
        s.pdf.write_bytes(sheet(*[p.replace("Cozinha", "Sala") for p in FIRST]))
        said = user(["Ver primeiro"])
        refused = user(["Atualizar"])
        check("não corre sobre a imagem", "volte ao separador" in refused[-1], refused[-1])
        opened = s.js("""const d = Document.current, name = d.title; const image = !d.path || /preview/.test(d.path);
            if (image) d.close();
            const mine = [...Document.all].find(x => x.path && x.title.startsWith('graphicsync-teste'));
            if (Document.current.title !== mine.title) { const p = mine.path; mine.save(); mine.close(); Document.load(p); }
            return [name, image, Document.current.title];""")
        check("ver as alterações numa imagem", opened[1] and "1 alterados" in said[-1] and opened[2].startswith("graphicsync-teste"),
              f"{opened}; {said[-1].splitlines()[-1]}")
        said = user(None)
        check("cancelar não altera", s.plan()["instances"] != [] and "1 alterados" in said[0], said[0])
        said = user(["Atualizar"])
        check("sincronizar pela janela", "Feito" in said[-1] and s.plan()["instances"] == [], said[-1])
        backups = list((s.root / ".graphicsync" / "backups" / "affinity").glob("*"))
        note = "" if backups else "sem cópia: neste sistema o motor não vê o caminho do Affinity"
        check("cópia de segurança do .af", backups or sys.platform != "win32", note)
        s.js("""const d = Document.current; d.save();
            d.saveAs(Application.userDesktopPath + '\\\\graphicsync-teste-copia.af'); return null;""")
        said = user(["Fechar"], False, True)
        ids = {i["destination_instance_id"] for i in s.project.manifest["instances"]}
        check("Guardar Como tratado como cópia", len(ids) == 2 and any("MESMO documento" in m for m in said), said[-1])
        s.js("const d = Document.current; d.save(); d.close(); return null;")
        size = s.js("""const d = G.newDocument({ width_mm: 1189, height_mm: 841 }), box = d.currentSpread.getSpreadExtents();
            const found = [d.path || '', d.dpi, box.width / d.dpi * 25.4, box.height / d.dpi * 25.4];
            d.saveAs(DESKTOP + '\\\\graphicsync-teste-a0.af'); return found;""".replace("DESKTOP", json.dumps(s.windows.rsplit("\\", 2)[0])))
        check("documento novo com o tamanho da folha", size[:2] == ["", 300] and abs(size[2] - 1189) < 0.2
              and abs(size[3] - 841) < 0.2, str(size))
        said = user(["Planta", "Num documento novo", "Branco"])
        fresh = s.js(look)
        s.js("const d = Document.current; d.saveAs(DESKTOP + '\\\\graphicsync-teste-branco.af'); return null;".replace(
            "DESKTOP", json.dumps(s.windows.rsplit("\\", 2)[0])))
        check("documento novo com a camada Fundo", "Feito" in said[-1] and fresh == [True, True, False, True], f"{fresh} {said[-1]}")
    finally:
        engine.terminate()
        engine.wait()
    s.js("Document.load(" + json.dumps(s.windows.rsplit("\\", 2)[0] + "\\graphicsync-teste.af") + "); return null;")
    started = time.monotonic()
    said = user(["Fechar"])
    waited = time.monotonic() - started
    check("motor fechado: diz-se depressa", "não está aberto" in said[-1] and waited < 60, f"{waited:.0f} s; {said[-1]}")


def inks(path):
    """Tintas usadas num PDF: conjunto de (c, m, y, k) em percentagem, ou o operador se a cor não for CMYK."""
    import pikepdf
    found = set()

    def walk(owner):
        for item in pikepdf.parse_content_stream(owner):
            name = str(item.operator)
            if name in ("k", "K"):
                found.add(tuple(round(float(x) * 100) for x in item.operands))
            elif name in ("rg", "RG", "g", "G"):
                found.add(name)
        for form in (owner.get("/Resources", {}).get("/XObject", {}) or {}).values():
            if form.get("/Subtype") == "/Form":
                walk(form)
    with pikepdf.open(path) as pdf:
        for page in pdf.pages:
            walk(page)
    return found


def press(session):
    """Documentos CMYK para a gráfica: o preto do Archicad sai só com tinta preta."""
    s, check = session, session.check
    parts = [samples.HATCH, samples.WALL, samples.label("Cozinha"), "0.5 g 400 300 60 40 re f", "1 0 0 rg 300 300 60 40 re f",
             "1 1 1 rg 0 0 0 RG 0.3 w 500 300 60 40 re B"]
    data = s.publish(*parts)
    formats = "const { RasterFormat } = require('affinity:raster'); "

    def exported(name):
        s.js("const { FileExportOptions, FileExportArea } = require('/document.js'); Document.current.export("
             + json.dumps(f"{s.windows}\\{name}") + ", FileExportOptions.createWithPresetName('PDF/X-4'), FileExportArea.createForWholeDocument()); return null;")
        return inks(s.root / name)

    def only_black(found):
        return bool(found) and all(isinstance(i, tuple) and (i[:3] == (0, 0, 0) or i[0] < 5 < i[1]) for i in found)  # o vermelho fica

    new = NEW_DOCUMENT.replace("const doc =", formats + "options.rasterFormat = RasterFormat.CMYKA8; const doc =")
    s.js(new.replace("graphicsync-teste", "graphicsync-teste-cmyk"))
    s.sync(place=[s.layout])
    check("colocar em CMYK", s.plan()["instances"] == [] and not any(o["changed"] for o in s.state()["instances"][0]["objects"]))
    found = exported("a.pdf")
    check("no PDF da gráfica o preto é só preto", only_black(found) and (0, 0, 0, 100) in found, str(found))
    difference = image_difference(data, s.image())
    check("e o aspeto é o do PDF", difference < 0.001, f"{difference:.3%}")
    s.js(NODE + "const p = doc.path; doc.save(); doc.close(); Document.load(p); return null;")
    check("guardar e reabrir não altera nada", not any(o["changed"] for o in s.state()["instances"][0]["objects"]))

    # O utilizador muda o preto da parede para um preto de quatro tintas: em RGB é a mesma cor.
    s.js(NODE + """const o = all[0].objects.find(o => !o.node.isTextNode && o.tag.applied.stroke !== 'nenhum').node;
        doc.executeCommand(DocumentCommand.createSetPenFill(Selection.create(doc, o), FillDescriptor.createSolid(
            Colour.createCMYKA8({ c: 150, m: 100, y: 100, k: 255, alpha: 255 }), BlendMode.Normal)));""")
    check("preto de quatro tintas posto pelo utilizador é dele", [list(o["changed"]) for o in s.state()["instances"][0]["objects"]].count(["stroke"]) == 1)
    s.js("Document.current.undo(); return null;")
    parts[2], parts[3] = samples.label("Cozinha").replace("0 0 0 rg", "0.2 0.2 0.2 rg"), "0 g 400 300 60 40 re f"
    data = s.publish(*parts, "0 0 0 RG 1 w 420 400 m 500 460 l S")
    plan = s.sync()
    found = exported("b.pdf")
    check("atualizar em CMYK", not plan["conflicts"] and s.plan()["instances"] == [] and only_black(found) and (0, 0, 0, 80) in found, str(found))
    check("nada por acertar", s.js("return G.wrongInks(Document.current).length;") == 0)

    # Imagens: noutro formato que não o do documento, não se viam.
    for kind in ("CMYKA8", "RGBA16"):
        s.js(CLOSE_TESTS)
        s.js(NEW_DOCUMENT.replace("const doc =", f"{formats}options.rasterFormat = RasterFormat.{kind}; const doc =")
             .replace("graphicsync-teste", f"graphicsync-teste-imagem-{kind}"))
        picture = samples.graphics("\n".join([samples.HATCH, "q 160 0 0 80 420 300 cm /Img Do Q", samples.WALL]))
        s.pdf.write_bytes(picture)
        import_pdf(s.root, s.pdf)
        s.sync(place=[s.layout])
        check(f"imagem em {kind}", image_difference(picture, s.image()) < 0.0005 and s.plan()["instances"] == [])
        s.js(NODE + """const { node } = all[0].objects.find(o => o.node.brushFillInterface.currentDescriptor.fill?.bitmap), now = node.brushFillInterface.currentDescriptor;
            const old = Bitmap.create(now.fill.bitmap.width, now.fill.bitmap.height, RasterFormat.RGBA8);
            now.fill.bitmap.copyTo(old, { x: 0, y: 0, width: old.width, height: old.height }, 0, 0);
            doc.executeCommand(DocumentCommand.createSetBrushFill(Selection.create(doc, node), pictureFill(old, now.transform)));""")
        lost = image_difference(picture, s.image())
        fixed = s.js("return G.fixInks(Document.current);")
        difference = image_difference(picture, s.image())
        check("a que não se via volta a ver-se", lost > 0.01 and fixed == 1 and difference < 0.0005 and s.plan()["instances"] == []
              and s.js("return G.wrongInks(Document.current).length;") == 0, f"{lost:.3%} {difference:.3%}")
    s.publish(*parts, "0 0 0 RG 1 w 420 400 m 500 460 l S")

    # Documento RGB com folhas, convertido depois.
    s.js(CLOSE_TESTS)
    s.js(NEW_DOCUMENT.replace("graphicsync-teste", "graphicsync-teste-rgb"))
    s.sync(place=[s.layout])
    s.js(formats + "Document.current.format = RasterFormat.CMYKA8; return null;")
    check("converter para CMYK não conta como alteração", not any(o["changed"] for o in s.state()["instances"][0]["objects"]))
    check("mas o preto sai em quatro tintas", any(i[0] > 50 and i[3] > 50 for i in exported("c.pdf")))
    s.js(NODE + """const o = all[0].objects.find(o => o.node.isTextNode).node;
        doc.executeCommand(DocumentCommand.createFormatText(Selection.create(doc, o), StoryDelta.createBrushFill(FillDescriptor.createSolid(
            Colour.createRGBA8({ r: 255, g: 0, b: 0, alpha: 255 }), BlendMode.Normal))));""")
    before = s.js("return Document.current.history.position;")
    fixed, steps = s.js("return [G.fixInks(Document.current), Document.current.history.position];")
    found = exported("d.pdf")
    changed = [list(o["changed"]) for o in s.state()["instances"][0]["objects"] if o["changed"]]
    check("acertar os pretos", fixed == 5 and only_black(found) and changed == [["fill"]], f"{fixed} objetos, {found}, {changed}")
    s.js("Document.current.undo(); return null;")
    check("num só Ctrl+Z", s.js("return G.wrongInks(Document.current)[0].objects.length;") == fixed, f"{before} {steps}")
    s.js("return G.fixInks(Document.current);")
    check("sem nada por aplicar", s.plan()["instances"] == [])
    difference = image_difference(data, s.image())
    check("nem mudança de aspeto", difference < 0.003, f"{difference:.3%}")


def pictures(session):
    """Imagem e gradiente: aspeto, troca no mesmo nó e posição do utilizador mantida."""
    s, check = session, session.check
    s.js(NEW_DOCUMENT)
    parts = [samples.HATCH, "q 160 0 0 80 420 300 cm /Img Do Q", samples.WALL, "q 420 100 160 100 re W n 1 0 0 1 420 0 cm /S1 sh Q",
             "/Pattern cs /P1 scn 620 100 150 100 re f"]

    def publish(*extra, image=None):
        data = samples.graphics("\n".join([*parts, *extra]))
        if image:
            data = data.replace(b"\xff\x00\x00\x00\xff\x00", image)
        s.pdf.write_bytes(data)
        import_pdf(s.root, s.pdf)
        return data

    data = publish()
    s.sync(place=[s.layout])
    shot = s.image()
    check("imagem, gradiente e trama iguais ao PDF", (d := image_difference(data, shot)) < 0.01, f"{d:.2%} de píxeis diferentes")
    picture = next(o["source_object_id"] for o in s.project.objects(s.layout) if o["object_type"] == "image")
    s.js(NODE + f"doc.executeCommand(DocumentCommand.createTransform(Selection.create(doc, find('{picture}')), at(0, 30)));")
    publish(image=b"\x00\x00\xff\xff\xff\x00")
    plan = s.sync()
    operations = [o for i in plan["instances"] for o in i["operations"]]
    box = s.js(NODE + f"const b = find('{picture}').spreadBaseBox, k = doc.dpi / 25.4; return [b.x / k, b.y / k];")
    check("imagem trocada no mesmo objeto, onde o utilizador a pôs", [(o["op"], o["object_id"]) for o in operations] == [("update", picture)]
          and abs(box[1] - ((595.276 - 380) / 72 * 25.4 + 30)) < 0.2 and s.plan()["instances"] == [], str([round(v, 1) for v in box]))
    from PIL import Image
    import io
    image = Image.open(io.BytesIO(s.image())).convert("RGB")
    k = image.width / 297
    left = image.getpixel((round((box[0] + 5) * k), round((box[1] + 14) * k)))
    check("a imagem nova é a que se vê", left[2] > 200 and left[0] < 60, str(left))


def stress(session, count=3000):
    session.js(NEW_DOCUMENT.replace("graphicsync-teste", "graphicsync-teste-grande"))
    lines = [f"0 G 0.3 w {20 + i % 100 * 8} {20 + i // 100 * 17} m {26 + i % 100 * 8} {30 + i // 100 * 17} l S" for i in range(count)]
    session.publish(*lines)
    start = time.time()
    session.sync(place=[session.layout])
    placed = time.time() - start
    start = time.time()
    empty = session.plan()["instances"] == []
    session.check(f"{count} objetos", empty, f"colocar {placed:.1f} s, verificar {time.time() - start:.1f} s")


def real(session, pdf, revision):
    """Layout publicado pelo Archicad: tempo, aspeto e atualização com um objeto movido à mão."""
    s, check = session, session.check

    def timed(action):
        start = time.time()
        return action(), time.time() - start

    data = pdf.read_bytes()
    page = NEW_DOCUMENT.replace("graphicsync-teste", "graphicsync-teste-real")
    s.js(page.replace("width = 297", "width = 420").replace("height = 210", "height = 297"))
    _, took = timed(lambda: (s.pdf.write_bytes(data), import_pdf(s.root, s.pdf)))
    print(f"       motor: {took:.1f} s, {len(s.project.objects(s.layout))} objetos", flush=True)
    _, took = timed(lambda: s.sync(place=[s.layout]))
    print(f"       colocar: {took:.1f} s", flush=True)
    for warning in s.warnings or []:
        print(f"       aviso: {warning}")
    plan, took = timed(s.plan)
    check("Layout real colocado", plan["instances"] == [], f"verificar {took:.1f} s")
    shot = s.image()
    (s.root.parent / "affinity.jpg").write_bytes(shot)
    check("aspeto do Layout real", (d := image_difference(data, shot)) < 0.02, f"{d:.2%} de píxeis diferentes")

    if not revision:
        return
    texts = [o["source_object_id"] for o in s.project.objects(s.layout) if o["source_properties"]["type"] == "text"
             and not planning.needs_fallback(o["source_properties"])]
    s.js(f"""{NODE} doc.executeCommand(DocumentCommand.createTransform(Selection.create(doc, find('{texts[-1]}')), at(0, 5))); return 0;""")
    s.pdf.write_bytes(revision.read_bytes())
    import_pdf(s.root, s.pdf)
    plan, took = timed(s.sync)
    count = Counter(o["op"] for i in plan["instances"] for o in i["operations"])
    check("atualização aplicada sem conflitos", not plan["conflicts"], f"{dict(count)}, {took:.1f} s")
    check("nada fica por aplicar", s.plan()["instances"] == [])
    shot = s.image()
    (s.root.parent / "affinity-2.jpg").write_bytes(shot)
    check("aspeto depois da atualização", (d := image_difference(s.pdf.read_bytes(), shot)) < 0.02, f"{d:.2%} de píxeis diferentes")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", action="store_true", help="deixa os documentos de teste abertos")
    parser.add_argument("--only", choices=("cycle", "texts", "moved", "views", "guards", "exchange", "pictures", "press", "pages", "stress"))
    parser.add_argument("--pdf", type=Path, help="testa só este PDF, publicado pelo Archicad (uma página)")
    parser.add_argument("--revision", type=Path, help="com --pdf: o mesmo Layout publicado depois de uma alteração")
    parser.add_argument("--desktop", type=Path, default=Path.home() / "Desktop",
                        help="Área de Trabalho do Affinity, vista daqui (em Wine fica dentro do prefixo)")
    args = parser.parse_args()
    failures = 0
    tests = [("cycle", run), ("texts", texts), ("moved", moved), ("views", views), ("guards", guards), ("exchange", exchange), ("pictures", pictures), ("press", press), ("pages", pages), ("stress", stress)]
    if args.pdf:
        tests = [("real", lambda s: real(s, args.pdf, args.revision))]
    for name, test in tests:
        if args.only not in (None, name):
            continue
        with tempfile.TemporaryDirectory(prefix="graphicsync-teste-", dir=args.desktop) as folder:
            session = Session(folder)
            session.js(CLOSE_TESTS)
            try:
                test(session)
            finally:
                if not args.keep:
                    session.js(CLOSE_TESTS)
            failures += session.failures
    print("tudo certo" if not failures else f"{failures} falha(s)")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
