'use strict';

// Graphic Sync para o Affinity (SDK 3.3.4). Instalação e uso: README.md nesta pasta.
//
// Lê o documento, pede um plano ao motor (a janela Graphic Sync), mostra-o, aplica-o e confirma.
// Só toca em objetos com a marca deste projeto; nunca decide nada: quem decide é o motor.
// Formatos trocados: ../specs/affinity-exchange.md

const { Application } = require('/application.js');
const { Colour, ColourType } = require('/colours.js');
const { AddChildNodesCommandBuilder, CompoundCommandBuilder, DocumentCommand, NodeChildType, NodeMoveType } = require('/commands.js');
const { BlendMode } = require('/common.js');
const { Dialog, DialogResult, SpatialAnchor } = require('/dialog.js');
const { Document, NewDocumentOptions } = require('/document.js');
const { Environment } = require('/environment.js');
const { BitmapFill, FillDescriptor, RasterExtendType, RasterResamplerType } = require('/fills.js');
const { Font, FontFamily } = require('/fonts.js');
const { File, FileSystemApi } = require('/fs.js');
const { CurveBuilder, PolyCurve, Transform } = require('/geometry.js');
const { LineCap, LineJoin, LineStyle, LineStyleDescriptor, LineType } = require('/linestyle.js');
const { ArtTextNodeDefinition, ContainerNodeDefinition, PolyCurveNodeDefinition } = require('/nodes.js');
const { Bitmap } = require('/rasterobject.js');
const { Selection, TextSelection } = require('/selections.js');
const { StoryBuilder } = require('/storybuilder.js');
const { FontWidth, GlyphAttDoubleType, StoryDelta } = require('/storydelta.js');
const { ParagraphAttDoubleType, ParagraphLeadingType } = require('/storydelta.js');
const { WindingOrder } = require('affinity:geometry');
const { RasterFormat } = require('affinity:raster');
const { Timer } = require('/timers.js');
const { UnitType } = require('/units.js');

const TAG_INSTANCE = 'graphicsync.instance';
const TAG_OBJECT = 'graphicsync.object';
const TAG_PENDING = 'graphicsync.pending'; // só existe enquanto uma sincronização está a meio
const TAG_VIEW = 'graphicsync.view'; // grupo com os objetos de uma vista do Archicad
const TAG_BACKGROUND = 'graphicsync.background'; // camada do utilizador: o motor não a conhece
const EXCHANGE_VERSION = '1';
const ENGINE_START_MS = 6000; // o motor dá sinal de vida de 2 em 2 segundos
const ENGINE_LOST_MS = 30000;
const MIN_LINE_MM = 0.02; // o PDF usa 0 para "o mais fino possível"; no Affinity 0 é invisível

// --- cálculo puro (testado em Node) ----------------------------------------------------

/** Matrizes 2x3 por linhas: x' = m0 x + m1 y + m2, y' = m3 x + m4 y + m5. */
function multiply(a, b) {
    return [
        a[0] * b[0] + a[1] * b[3], a[0] * b[1] + a[1] * b[4], a[0] * b[2] + a[1] * b[5] + a[2],
        a[3] * b[0] + a[4] * b[3], a[3] * b[1] + a[4] * b[4], a[3] * b[2] + a[4] * b[5] + a[5]];
}

function hash(text) {
    let a = 0xdeadbeef, b = 0x41c6ce57;
    for (let i = 0; i < text.length; i++) {
        const c = text.charCodeAt(i);
        a = Math.imul(a ^ c, 2654435761);
        b = Math.imul(b ^ c, 1597334677);
    }
    a = Math.imul(a ^ (a >>> 16), 2246822507) ^ Math.imul(b ^ (b >>> 13), 3266489909);
    b = Math.imul(b ^ (b >>> 16), 2246822507) ^ Math.imul(a ^ (a >>> 13), 3266489909);
    return (4294967296 * (2097151 & b) + (a >>> 0)).toString(16);
}

/** Igualdade com tolerância numérica: guardar e reabrir pode mexer no último dígito. */
function same(a, b) {
    if (typeof a === 'number' && typeof b === 'number')
        return Math.abs(a - b) <= Math.max(1e-3, Math.abs(a) * 1e-6);
    if (a && b && typeof a === 'object' && typeof b === 'object') {
        const keys = Object.keys(a);
        return keys.length === Object.keys(b).length && keys.every(k => k in b && same(a[k], b[k]));
    }
    return a === b;
}

/** Propriedades que o utilizador mudou desde a última escrita do Graphic Sync. */
function changedProperties(applied, current) {
    const changed = {};
    for (const key of Object.keys(applied))
        if (!same(applied[key], current[key]))
            changed[key] = current[key] ?? null;
    return changed;
}

/** Peso e inclinação a partir do nome PostScript do PDF ("Arial-BoldItalicMT"). */
function fontTraits(name) {
    const style = name.slice(Math.max(name.indexOf('-'), name.indexOf(',')) + 1).toLowerCase();
    const styled = /[-,]/.test(name) ? style : name.toLowerCase();
    const weights = [[/thin|hairline/, 100], [/extra ?light|ultra ?light/, 200], [/light/, 300], [/medium/, 500],
        [/semi ?bold|demi/, 600], [/extra ?bold|ultra ?bold/, 800], [/black|heavy/, 900], [/bold/, 700]];
    const found = weights.find(([pattern]) => pattern.test(styled));
    return { weight: found ? found[1] : 400, italic: /italic|oblique/.test(styled) };
}

/** Nomes de família a tentar, do mais para o menos fiável. */
function familyCandidates(font, family) {
    const base = font.split(/[-,]/)[0];
    const plain = base.replace(/(PS)?MT$/, '');
    const known = { Helvetica: 'Arial', Times: 'Times New Roman', Courier: 'Courier New' };
    return [...new Set([family, base, plain, known[plain]].filter(Boolean))];
}

const normalName = name => name.toLowerCase().replace(/[^a-z0-9]/g, '');

/**
 * Movimentos mínimos para pôr `current` pela ordem `wanted`: [id, vizinho, antes?], por esta ordem.
 * Fica quieta a maior sequência já ordenada; o que não está em `wanted` não conta.
 */
function orderMoves(current, wanted) {
    const rank = new Map(wanted.map((id, i) => [id, i]));
    const ranks = current.filter(id => rank.has(id)).map(id => rank.get(id));
    const tails = [], before = [];
    ranks.forEach((value, i) => {
        let low = 0, high = tails.length;
        while (low < high) {
            const middle = (low + high) >> 1;
            if (ranks[tails[middle]] < value) low = middle + 1; else high = middle;
        }
        before[i] = low ? tails[low - 1] : -1;
        tails[low] = i;
    });
    const still = new Set();
    for (let i = tails.length ? tails[tails.length - 1] : -1; i >= 0; i = before[i])
        still.add(wanted[ranks[i]]);
    const first = wanted.find(id => still.has(id));
    const moves = [];
    wanted.forEach((id, i) => {
        if (!still.has(id))
            moves.push(i ? [id, wanted[i - 1], false] : [id, first, true]);
    });
    return moves;
}

/** Reordenar por níveis: primeiro a folha (cada grupo conta como um só), depois o interior de cada grupo. */
function orderSteps(current, wanted, groupOf) {
    const outer = ids => [...new Set(ids.map(id => groupOf(id) ?? id))], here = new Set(current);
    const known = wanted.filter(id => here.has(id)), steps = [[outer(current), outer(known)]];
    for (const group of new Set(current.map(groupOf).filter(Boolean)))
        steps.push([current.filter(id => groupOf(id) === group), known.filter(id => groupOf(id) === group)]);
    return steps;
}

const IDENTITY = [1, 0, 0, 0, 1, 0];

function invert(m) {
    const size = m[0] * m[4] - m[1] * m[3], [a, b, c, d] = [m[4] / size, -m[1] / size, -m[3] / size, m[0] / size];
    return [a, b, -(a * m[2] + b * m[5]), c, d, -(c * m[2] + d * m[5])];
}

/**
 * O que o utilizador fez à folha inteira pelos objetos dela: Ctrl+A seleciona os objetos e não a camada (TESTED no 3.3.4).
 * `pairs`: [matriz escrita pelo Graphic Sync, matriz atual]. null se menos de 90 % se moveram em conjunto.
 */
function commonShift(pairs) {
    if (pairs.length < 3)
        return null;
    const count = new Map();
    let best = null;
    for (const [applied, current] of pairs) {
        const shift = multiply(current, invert(applied)), key = shift.map(v => v.toFixed(1)).join();
        const entry = count.get(key) ?? { shift, times: 0 };
        count.set(key, entry);
        if ((entry.times += 1) > (best?.times ?? 0))
            best = entry;
    }
    const { shift } = best, fits = pairs.filter(([applied, current]) => same(multiply(shift, applied), current)).length;
    return !same(shift, IDENTITY) && fits >= pairs.length * 0.9 ? shift : null;
}

const randomId = () => 'inst-' + Array.from({ length: 16 }, () => Math.floor(Math.random() * 16).toString(16)).join('');

// --- marcas ----------------------------------------------------------------------------

function readTag(node, key) {
    if (!node.hasKey(key))
        return null;
    try {
        return JSON.parse(node.getValueForKey(key));
    } catch {
        return null;
    }
}

const tagCommand = (doc, node, key, value) =>
    DocumentCommand.createSetTagValueForKey(Selection.create(doc, node), key, JSON.stringify(value));

/** Executa muitos comandos como um só passo do histórico. */
function executeAll(doc, commands) {
    if (!commands.length)
        return;
    const builder = CompoundCommandBuilder.create();
    commands.forEach((command, i) => builder.addCommand(command, i === 0));
    doc.executeCommand(builder.createCommand());
}

// --- leitura ---------------------------------------------------------------------------

/** `into.push(...items)` rebenta a pilha do Affinity com listas muito grandes; isto não. */
function append(into, items) {
    for (const item of items)
        into.push(item);
}

const matrixOf = transform => Array.from({ length: 6 }, (_, i) => transform.data[i]);

function readFill(descriptor) {
    const colour = descriptor?.fill?.colour;
    if (!colour)
        return descriptor?.fill ? `tipo ${descriptor.fillType?.key ?? descriptor.fillType?.value ?? '?'}` : 'nenhum';
    const { r, g, b, alpha } = colour.rgba8;
    if (colour.type.value !== ColourType.CMYK.value)
        return [r, g, b, alpha];
    const { c, m, y, k } = colour.cmyka8; // preto só com tinta preta e preto de quatro tintas são iguais em RGB
    return [r, g, b, alpha, c, m, y, k];
}

/** Uma imagem num formato que não é o do documento (CMYK, 16 bits) não se vê, embora saia no PDF (TESTED no 3.3.4). */
function inFormat(bitmap, format) {
    if (bitmap.format.value === format.value)
        return bitmap;
    const { width, height } = bitmap, converted = Bitmap.create(width, height, format);
    bitmap.copyTo(converted, { x: 0, y: 0, width, height }, 0, 0);
    return converted;
}

const pictureFill = (bitmap, place) =>
    FillDescriptor.create(BitmapFill.create(bitmap, RasterExtendType.Zero, RasterResamplerType.Bicubic, false), true, place, BlendMode.Normal, false);

const isPress = doc => doc.format?.value === RasterFormat.CMYKA8.value;

function asTransform(matrix) {
    const transform = Transform.createIdentity();
    matrix.forEach((value, i) => { transform.data[i] = value; });
    return transform;
}

/** Os valores a guardar na marca, como se a folha estivesse no sítio. */
const withoutShift = (values, shift) => shift ? { ...values, transform: multiply(invert(shift), values.transform) } : values;

function readGeometry(node) {
    const curves = node.curvesInterface;
    const parts = [];
    for (const curve of curves.polyCurve.curves.toArray()) {
        const points = [];
        for (let i = 0; i < curve.pointCount; i++) {
            const point = curve.getPoint(i);
            points.push(point.x.toFixed(1), point.y.toFixed(1));
        }
        parts.push(`${curve.isClosed}:${points.join()}`);
    }
    return hash(parts.join('|'));
}

const readFont = atts => ({ family: atts.font.familyName, weight: atts.font.weight, italic: atts.font.isItalic, height: atts.height });

/** O que não vem do Archicad, mas se perde se o texto for escrito por cima: expoentes, sublinhados, espaçamento. */
const readDetails = atts => [atts.superSubType, atts.underlineType, atts.strikeoutType, atts.characterSpacing, atts.baselineAdvance]
    .map(value => value?.value ?? value ?? null);

function readNode(node) {
    const values = {
        transform: matrixOf(node.transformInterface.transform),
        visibility: node.isVisible, opacity: node.globalOpacity };
    if (node.isTextNode) {
        const story = node.storyInterface.story;
        const atts = story.isEmpty ? null : story.getGlyphAtts(0);
        values['text.content'] = node.text;
        values.fill = atts ? readFill(atts.brushFill) : 'nenhum';
        values.font = atts ? readFont(atts) : null;
        // Uma palavra a negrito ou de outra cor conta como texto alterado: escrever por cima apagava-a.
        for (let at = atts ? story.getGlyphAttsRunEnd(0, story.length) : Infinity; at < node.text.length;) {
            const other = story.getGlyphAtts(at), end = story.getGlyphAttsRunEnd(at, story.length);
            const fill = same(readFill(other.brushFill), readFill(atts.brushFill)), font = same(readFont(other), readFont(atts));
            if (!fill)
                values.fill = 'vários'; // se a cor mudar no Archicad, também é uma decisão
            if (!font)
                values.font = 'vários';
            if (!fill || !font || !same(readDetails(other), readDetails(atts)))
                values['text.content'] = `${node.text}\n[com formatação própria]`;
            at = end > at ? end : Infinity;
        }
        return values;
    }
    const line = node.lineStyleInterface.lineStyle;
    const pen = readFill(node.lineStyleInterface.penFillDescriptor);
    values.geometry = node.curvesInterface ? readGeometry(node) : 'convertido';
    values.fill = readFill(node.brushFillInterface.currentDescriptor);
    values.stroke = Array.isArray(pen) || pen.startsWith('tipo')
        ? { colour: pen, weight: line.weight, cap: line.cap.value, join: line.join.value, type: line.type.value,
            dash: Array.from(line.dashPattern ?? []) }
        : 'nenhum';
    return values;
}

/** Filhos marcados, por ordem de pintura, mesmo dentro de grupos feitos pelo utilizador. */
function managedNodes(container) {
    const found = [];
    const visit = parent => {
        for (const child of parent.children.toArray()) {
            const tag = readTag(child, TAG_OBJECT);
            if (tag)
                found.push({ node: child, tag });
            else if (!child.hasKey(TAG_INSTANCE) && child.children)
                visit(child);
        }
    };
    visit(container);
    return found;
}

/** Grupos das vistas desta folha: id da vista -> { node, name, holds: ids dos objetos que tem dentro }. */
function viewGroups(container) {
    const groups = new Map();
    const visit = parent => {
        for (const child of parent.children.toArray()) {
            if (child.hasKey(TAG_OBJECT) || child.hasKey(TAG_INSTANCE) || !child.children)
                continue;
            const tag = readTag(child, TAG_VIEW);
            if (tag && !groups.has(tag.id))
                groups.set(tag.id, { node: child, name: tag.name, holds: new Set(managedNodes(child).map(o => o.tag.id)) });
            visit(child);
        }
    };
    visit(container);
    return groups;
}

function findTagged(doc, key) {
    const found = [];
    const visit = parent => {
        for (const node of parent.children.toArray()) {
            const tag = readTag(node, key);
            if (tag)
                found.push({ node, tag });
            if (node.children)
                visit(node);
        }
    };
    for (const spread of doc.spreads.toArray())
        visit(spread);
    return found;
}

const findContainers = doc =>
    findTagged(doc, TAG_INSTANCE).map(({ node, tag }) => ({ node, tag, objects: managedNodes(node) }));

/** Objetos do Archicad que o utilizador tirou da camada da folha. */
function strayObjects(doc) {
    let count = 0;
    const visit = parent => {
        for (const node of parent.children?.toArray() ?? []) {
            count += node.hasKey(TAG_OBJECT);
            visit(node);
        }
    };
    doc.spreads.toArray().forEach(visit);
    return count - findContainers(doc).reduce((sum, c) => sum + c.objects.length, 0); // também os postos dentro de outro
}

/** Deslocamento comum (ver commonShift) de cada vista, e o do que está solto na folha com os grupos das vistas. */
function userShifts(container, objects, matrices = objects.map(o => matrixOf(o.node.transformInterface.transform))) {
    const unit = new Map(), pairs = new Map([[null, []]]);
    for (const [id, { node, holds }] of viewGroups(container)) {
        pairs.set(id, []);
        pairs.get(null).push([IDENTITY, matrixOf(node.transformInterface.transform)]);
        holds.forEach(object => unit.set(object, id));
    }
    objects.forEach(({ tag }, i) => pairs.get(unit.get(tag.id) ?? null).push([tag.applied?.transform ?? IDENTITY, matrices[i]]));
    const found = new Map([...pairs].map(([id, list]) => [id, commonShift(list)]));
    return { ofView: id => found.get(id) ?? null, of: object => found.get(unit.get(object) ?? null) ?? null };
}

function readObjects(container, objects) {
    const current = objects.map(o => readNode(o.node)), shifts = userShifts(container, objects, current.map(c => c.transform));
    return objects.map(({ tag }, i) => {
        const changed = changedProperties(tag.applied, current[i]), shift = shifts.of(tag.id);
        if (changed.transform && shift && same(multiply(shift, tag.applied.transform), current[i].transform))
            delete changed.transform; // mexeu-se a folha, não este objeto
        return { source_object_id: tag.id, applied_hash: tag.hash, changed };
    });
}

function readState(doc, containers = findContainers(doc)) {
    return {
        state_version: EXCHANGE_VERSION, affinity_version: Application.shortVersion,
        document: { persistent_uuid: doc.persistentUuid, title: doc.title, path: doc.path || null },
        instances: containers.map(({ node, tag, objects }) => ({
            destination_instance_id: tag.id, source_layout_guid: tag.layout, created_from_instance_id: tag.from ?? null,
            last_sync_id: tag.sync, name: node.userDescription || 'Graphic Sync',
            objects: readObjects(node, objects),
        })),
    };
}

// --- construção de objetos ---------------------------------------------------------------

class Factory {
    /** `images`: pasta das imagens do Layout que está a ser aplicado. */
    constructor(doc, images = '') {
        this.doc = doc;
        this.images = images;
        this.bitmaps = new Map();
        this.useSheet(null);
        this.warnings = new Set();
        this.none = FillDescriptor.createNone();
        this.press = isPress(doc);
        this.families = null;
        this.fonts = new Map();
    }

    /** Mudar o dpi do documento reduz a camada, não o que está dentro dela: vale o dpi com que a folha foi colocada (TESTED no 3.3.4). */
    useSheet(container) {
        this.dpi = (container && readTag(container, TAG_INSTANCE)?.dpi) || this.doc.dpi;
        this.scale = this.dpi / 25.4;
    }

    fill(source) {
        if (!source)
            return this.none;
        if (source.image)
            return this.picture(source);
        const [r, g, b, alpha] = source.rgba;
        // Em RGB, o preto ia para a gráfica com as quatro tintas (C72 M68 Y67 K88, TESTED no 3.3.4) e as linhas finas esborratavam.
        if (this.press && r === g && g === b)
            return FillDescriptor.createSolid(Colour.createCMYKA8({ c: 0, m: 0, y: 0, k: 255 - r, alpha }), BlendMode.Normal);
        return FillDescriptor.createSolid(Colour.createRGBA8({ r, g, b, alpha }), BlendMode.Normal);
    }

    /** Imagem como preenchimento: assim pode ser trocada no mesmo nó (createReplaceBitmap não o faz, TESTED no 3.3.4). */
    picture({ image, box: [x0, y0, x1, y1] }) {
        const path = join(this.images, image), k = this.scale;
        if (!this.bitmaps.has(path)) {
            try {
                this.bitmaps.set(path, inFormat(Bitmap.loadFromFile(path), this.doc.format));
            } catch (error) {
                throw new Error(`não foi possível abrir a imagem ${path} (${error.message || error})`);
            }
        }
        // A imagem ocupa de -1 a 1 nos dois eixos (TESTED no 3.3.4).
        const place = Transform.createTranslate((x0 + x1) / 2 * k, (y0 + y1) / 2 * k)
            .multiply(Transform.createScale((x1 - x0) / 2 * k, (y1 - y0) / 2 * k));
        return pictureFill(this.bitmaps.get(path), place);
    }

    line(stroke) {
        const width = Math.max(stroke?.width_mm ?? 0, MIN_LINE_MM);
        const dash = stroke?.dash_mm ?? [];
        return LineStyleDescriptor.create(LineStyle.create({
            cap: { butt: LineCap.Butt, round: LineCap.Round, square: LineCap.Square }[stroke?.cap] ?? LineCap.Butt,
            join: { miter: LineJoin.Miter, round: LineJoin.Round, bevel: LineJoin.Bevel }[stroke?.join] ?? LineJoin.Miter,
            type: dash.length ? LineType.Dash : LineType.Solid,
            weight: width * this.scale, miterLimit: 10, balancedDashes: false, resIndependent: false,
            // No Affinity o tracejado mede-se em larguras de traço, não em mm.
            dashPattern: (dash.length % 2 ? [...dash, ...dash] : dash).map(v => v / width),
            dashPhase: (stroke?.dash_phase_mm ?? 0) / width,
        }), { isBehind: false, isScale: true });
    }

    curves(commands) {
        const k = this.scale, poly = PolyCurve.create();
        let builder = null;
        const finish = () => {
            if (builder)
                poly.addCurve(builder.createCurve());
            builder = null;
        };
        let start = null;
        for (const [op, ...values] of commands) {
            const v = values.map(value => value * k);
            if (op === 'M') {
                finish();
                start = v;
                builder = CurveBuilder.create();
                builder.beginXY(...v);
                continue;
            }
            if (!builder) { // desenhar depois de fechar recomeça no ponto inicial
                builder = CurveBuilder.create();
                builder.beginXY(...start);
            }
            if (op === 'L')
                builder.lineToXY(...v);
            else if (op === 'C')
                builder.addBezierXY(...v);
            else if (op === 'Z') {
                builder.close();
                finish();
            } else
                throw new Error(`comando de curva desconhecido: ${op}`);
        }
        finish();
        return poly;
    }

    font(source) {
        const key = `${source.font}|${source.family}`;
        if (!this.fonts.has(key)) {
            this.families ??= new Map(FontFamily.all.map(family => [normalName(family.name), family.name]));
            const { weight, italic } = fontTraits(source.font);
            const names = familyCandidates(source.font, source.family);
            const name = names.map(n => this.families.get(normalName(n))).find(Boolean);
            if (!name)
                this.warnings.add(`A fonte "${source.family || source.font}" não está instalada; foi usada a Arial.`);
            this.fonts.set(key, Font.create(name ?? 'Arial', weight, italic, FontWidth.Normal));
        }
        return this.fonts.get(key);
    }

    /** Posição, rotação e largura do texto, que é sempre criado na origem. */
    placement({ x, y, angle, x_scale }) {
        return Transform.createTranslate(x * this.scale, y * this.scale)
            .multiply(Transform.createRotate(angle * Math.PI / 180))
            .multiply(Transform.createScale(x_scale || 1, 1));
    }

    definition(source) {
        if (source.type !== 'text')
            return PolyCurveNodeDefinition.create(this.curves(source.commands), this.fill(source.fill),
                source.stroke ? this.fill(source.stroke) : this.none, this.line(source.stroke), this.none);
        const story = StoryBuilder.create().setToArtisticTextDefaultStyle(this.doc.dpi, this.doc.format);
        const atts = story.glyphAtts;
        atts.height = source.size_mm * this.scale;
        atts.font = this.font(source);
        atts.brushFill = this.fill(source.fill);
        story.setGlyphAtts(atts);
        if (source.leading_mm) {
            const paragraph = story.paragraphAtts;
            paragraph.leadingType = ParagraphLeadingType.ExactlyAbsolute;
            paragraph.absoluteLeading = source.leading_mm * this.scale;
            story.setParagraphAtts(paragraph);
        }
        source.text.split('\n').forEach((line, i) => (i ? story.addParagraphBreak() : story).addText(line));
        const definition = ArtTextNodeDefinition.createFromStoryBuilder({ x: 0, y: 0 }, story);
        definition.transform = this.placement(source);
        return definition;
    }
}

function windingCommands(doc, node, rule, count = node.curvesInterface.polyCurve.curveCount, before = 'evenodd') {
    return count > 1 && rule && rule !== before
        ? [DocumentCommand.createSetWindingMode(Selection.create(doc, node), rule === 'nonzero' ? WindingOrder.NonZero : WindingOrder.OddEven)] : [];
}

/** Os comandos só valem na página que estiver ativa (TESTED no 3.3.4): passa para a do nó. */
function goToSpreadOf(doc, node) {
    let top = node;
    while (top.parent && !doc.spreads.toArray().some(spread => spread.isSameNode(top)))
        top = top.parent;
    if (!doc.currentSpread.isSameNode(top) && doc.spreads.toArray().some(spread => spread.isSameNode(top)))
        doc.executeCommand(DocumentCommand.createSetCurrentSpread(top));
}

/** Faz o trabalho e volta à página em que o utilizador estava. */
function keepingSpread(doc, work) {
    const spread = doc.currentSpread;
    try {
        return work();
    } finally {
        if (!doc.currentSpread.isSameNode(spread))
            doc.executeCommand(DocumentCommand.createSetCurrentSpread(spread));
    }
}

/** Sem intervalo, createSetText acrescenta ao texto em vez de o substituir (TESTED no 3.3.4). */
function wholeText(doc, node) {
    const { story, storyRange } = node.storyInterface, selection = Selection.create(doc, node);
    storyRange.begin = 0;
    storyRange.end = story.length;
    selection.addSubSelectionForNode(node, TextSelection.create([storyRange]));
    return selection;
}

function addNodes(doc, definitions, target) {
    const builder = AddChildNodesCommandBuilder.create();
    builder.setInsertionTarget(target);
    definitions.forEach(definition => builder.addNode(definition));
    const before = target.children.toArray().length;
    doc.executeCommand(builder.createCommand(false, NodeChildType.Main));
    // `command.newNodes` vem pela ordem inversa (TESTED no 3.3.4); os filhos estão pela ordem de pintura.
    const nodes = target.children.toArray().slice(before);
    if (nodes.length !== definitions.length)
        throw new Error(`o Affinity criou ${nodes.length} de ${definitions.length} objetos`);
    return nodes;
}

// --- progresso ---------------------------------------------------------------------------------

/** A folha em que se vai, para a janela do programa: o Affinity não deixa um script desenhar uma barra sem parar. */
let running = { sheet: 1, total: 1, name: '' };

function progress(project, step, more = {}) {
    try {
        writeJson(join(project, 'affinity\\progress.json'), { time_ms: Date.now(), ...running, step, ...more });
    } catch { // é só informação: nunca pode estragar a importação
    }
}

// --- aplicação do plano --------------------------------------------------------------------

function updateCommands(factory, node, operation, applied, shift) {
    const { doc } = factory, selection = Selection.create(doc, node), commands = [];
    const { set, reset = [] } = operation, isText = node.isTextNode;
    const geometry = set.geometry, matrix = node.transformInterface.transform;
    // createTransform trabalha na página inteira; `outer` é o que o utilizador fez à folha ou ao grupo (TESTED no 3.3.4).
    const outer = node.transformInterface.domainTransform, whole = outer.multiply(matrix);
    if (reset.includes('transform')) {
        const base = isText ? factory.placement(geometry ?? operation.current_geometry) : Transform.createIdentity();
        commands.push(DocumentCommand.createTransform(selection, outer.multiply(asTransform(shift ?? IDENTITY)).multiply(base).multiply(whole.inverted)));
    } else if (geometry && isText) {
        // Soma o deslocamento da origem ao que o utilizador tiver feito.
        const delta = factory.placement(operation.previous_geometry).inverted.multiply(factory.placement(geometry));
        applied.transform = multiply(applied.transform, matrixOf(delta));
        commands.push(DocumentCommand.createTransform(selection, whole.multiply(delta).multiply(whole.inverted)));
    }
    if (geometry && !isText) {
        commands.push(DocumentCommand.createSetCurves(node.curvesInterface, factory.curves(geometry.commands)));
        append(commands, windingCommands(doc, node, operation.rule, geometry.commands.filter(([op]) => op === 'M').length, null));
    }
    if ('text.content' in set) {
        // O texto novo herda a última formatação aplicada no Affinity, mesmo a de outro texto (TESTED
        // no 3.3.4): repõe-se a que este tinha.
        const { story } = node.storyInterface;
        const own = story.isEmpty ? null : StoryDelta.createFromAtts(story.getGlyphAtts(0), story.getParagraphAtts(0));
        commands.push(DocumentCommand.createSetText(wholeText(doc, node), set['text.content']));
        if (own)
            commands.push(DocumentCommand.createFormatText(selection, own));
    }
    if ('fill' in set) {
        commands.push(isText
            ? DocumentCommand.createFormatText(selection, StoryDelta.createBrushFill(factory.fill(set.fill)))
            : DocumentCommand.createSetBrushFill(selection, factory.fill(set.fill)));
        if (!isText)
            append(commands, windingCommands(doc, node, set.fill?.rule, undefined, null));
    }
    if ('stroke' in set) {
        commands.push(DocumentCommand.createSetLineStyleDescriptor(selection, factory.line(set.stroke)));
        commands.push(DocumentCommand.createSetPenFill(selection, set.stroke ? factory.fill(set.stroke) : factory.none));
    }
    if (set.leading) {
        for (const delta of [StoryDelta.createLeadingType(ParagraphLeadingType.ExactlyAbsolute),
            StoryDelta.createParagraphDouble(ParagraphAttDoubleType.AbsoluteLeading, set.leading * factory.scale)])
            commands.push(DocumentCommand.createFormatText(selection, delta));
    }
    if (set.font) {
        const font = factory.font(set.font);
        for (const delta of [StoryDelta.createFamilyName(font.familyName), StoryDelta.createWeight(font.weight),
            StoryDelta.createItalic(font.isItalic),
            StoryDelta.createGlyphDouble(GlyphAttDoubleType.Height, set.font.size_mm * factory.scale)])
            commands.push(DocumentCommand.createFormatText(selection, delta));
    }
    if (reset.includes('visibility'))
        commands.push(DocumentCommand.createSetVisibility(selection, true));
    if (reset.includes('opacity'))
        commands.push(DocumentCommand.createSetOpacity(selection, 1));
    return commands;
}

const moveCommand = (doc, node, target, type) =>
    DocumentCommand.createMoveNodes(Selection.create(doc, node), target, type, NodeChildType.Main);

/** O nó que está diretamente na folha ou no grupo da vista: um grupo feito pelo utilizador conta inteiro. */
function unitOf(node, container) {
    let unit = node;
    for (let up = node.parent; up && !up.isSameNode(container) && !up.hasKey(TAG_VIEW); up = up.parent)
        unit = up;
    return unit;
}

/**
 * Cria os objetos na folha ou no grupo da sua vista. O motor garante que cada vista ocupa um troço seguido da ordem de
 * pintura: agrupar não muda o que se vê. Sem `entry.views`, ou numa folha colocada antes de haver grupos, fica tudo solto.
 */
function createObjects(factory, entry, container, nodes, created, shifts) {
    const { doc } = factory, fresh = entry.action === 'create';
    const views = fresh || readTag(container, TAG_INSTANCE)?.views ? entry.views ?? [] : [];
    const viewOf = new Map(views.flatMap(view => view.objects.map(id => [id, view])));
    const existing = managedNodes(container).filter(o => nodes.has(o.tag.id)), groups = viewGroups(container), known = new Set(existing.map(o => o.tag.id));
    const first = existing[0]?.node, winding = [], tags = [];

    // O vizinho pode estar dentro do grupo de outra vista: nesse caso conta o grupo, não o objeto.
    const beside = (id, own) => {
        const view = viewOf.get(id), group = view && view !== own && groups.get(view.id);
        return group?.holds.has(id) ? group.node : unitOf(nodes.get(id).node, container);
    };
    const settle = (node, operation, own) => {
        const target = operation.after ? beside(operation.after, own) : first && beside(existing[0].tag.id, own);
        return target ? [moveCommand(doc, node, target, operation.after ? NodeMoveType.After : NodeMoveType.Before)] : [];
    };

    for (let start = 0, end; start < created.length; start = end) {
        const view = viewOf.get(created[start].object_id), joins = view && groups.has(view.id);
        for (end = start + 1; end < created.length && viewOf.get(created[end].object_id) === view;)
            end += 1;
        const run = created.slice(start, end);
        // Uma vista cujos objetos já existem fora de um grupo foi desagrupada pelo utilizador: não se volta a agrupar.
        if (view && !groups.has(view.id) && !view.objects.some(id => known.has(id))) {
            const [node] = addNodes(doc, [ContainerNodeDefinition.create(view.name)], container);
            if (!fresh)
                executeAll(doc, settle(node, run[0], view));
            // Já: é pela marca que os objetos seguintes sabem que não devem sair do grupo.
            executeAll(doc, [tagCommand(doc, node, TAG_VIEW, { id: view.id, name: view.name })]);
            groups.set(view.id, { node, name: view.name, holds: new Set() });
        }
        const group = view && groups.get(view.id), inside = group && [...group.holds];
        if (group && !fresh && !inside.length) // ficou vazio: volta ao lugar que a vista tem agora
            executeAll(doc, settle(group.node, run[0], view));
        // Aos bocados, para se ver que avança; ficam pela mesma ordem.
        const added = [];
        for (let at = 0; at < run.length; at += factory.chunk) {
            const part = run.slice(at, at + factory.chunk);
            append(added, addNodes(doc, part.map(o => factory.definition(o.source)), group ? group.node : container));
            factory.advance(part.length);
        }
        // Nascem na posição da página; se a folha ou a vista foi movida, vão ter com ela.
        const shift = joins ? shifts.ofView(view.id) : shifts.ofView(null);
        const outer = added[0].transformInterface.domainTransform.multiply(asTransform(shift ?? IDENTITY));
        if (matrixOf(outer).some((v, i) => v !== (i % 4 ? 0 : 1)))
            doc.executeCommand(DocumentCommand.createTransform(Selection.create(doc, added), outer));
        run.forEach((operation, i) => {
            nodes.set(operation.object_id, { node: added[i] });
            if (operation.source.type !== 'text')
                append(winding, windingCommands(doc, added[i], operation.source.fill?.rule));
        });
        if (!fresh)
            executeAll(doc, run.flatMap((operation, i) => {
                if (!group)
                    return settle(added[i], operation, null);
                if (operation.after && viewOf.get(operation.after) === view)
                    return [moveCommand(doc, added[i], unitOf(nodes.get(operation.after).node, container), NodeMoveType.After)];
                return inside.length ? [moveCommand(doc, added[i], unitOf(nodes.get(inside[0]).node, container), NodeMoveType.Before)] : [];
            }));
        run.forEach((operation, i) => {
            group?.holds.add(operation.object_id);
            tags.push(tagCommand(doc, added[i], TAG_OBJECT, { id: operation.object_id, hash: operation.hash, applied: withoutShift(readNode(added[i]), shift) }));
        });
    }
    executeAll(doc, winding);
    return tags;
}

/** Encontra a folha de um plano, ou cria-a, e marca-a como estando a meio. */
function openInstance(doc, plan, entry, containers) {
    let container, nodes = new Map();
    if (entry.action === 'create') {
        [container] = addNodes(doc, [ContainerNodeDefinition.create(entry.name)], doc.currentSpread);
    } else {
        const found = containers.filter(c => c.tag.id === entry.destination_instance_id);
        const ids = found.length === 1 ? found[0].objects.map(o => o.tag.id) : [];
        if (found.length !== 1 || (found[0].tag.sync ?? null) !== entry.base_sync_id || !same(ids, entry.base_object_ids))
            throw new Error(`"${entry.name}" mudou desde que o plano foi feito; sincronize de novo`);
        container = found[0].node;
        nodes = new Map(found[0].objects.map(o => [o.tag.id, o]));
    }
    goToSpreadOf(doc, container);
    doc.executeCommand(tagCommand(doc, container, TAG_PENDING, { sync: plan.sync_id, created: entry.action === 'create' }));
    return { container, nodes };
}

/** `project`: a pasta tal como o Affinity a vê; numa unidade de rede o motor pode vê-la com outro nome. Devolve as marcas. */
function applyInstance(factory, plan, entry, { container, nodes }, project) {
    const { doc } = factory, operations = kind => entry.operations.filter(o => o.op === kind);
    goToSpreadOf(doc, container);
    factory.useSheet(container);
    const shifts = userShifts(container, managedNodes(container));

    // 1. Apagar. O que o utilizador tiver posto dentro (uma textura recortada pela forma) sai primeiro.
    const gone = new Set(operations('delete').map(o => o.object_id));
    const removed = [...gone].map(id => nodes.get(id).node);
    const rescued = removed.flatMap(node => node.children.toArray().reverse().map(child => [child, node]));
    executeAll(doc, rescued.map(([child, node]) => moveCommand(doc, child, node, NodeMoveType.After)));
    if (rescued.length)
        factory.warnings.add(`${entry.name}: ${rescued.length} objeto(s) seus estavam dentro de desenhos apagados no Archicad; ficaram soltos na folha`);
    if (removed.length)
        doc.executeCommand(DocumentCommand.createDeleteSelection(Selection.create(doc, removed)));

    // 2. Atualizar no mesmo nó: efeitos, máscaras e posição na pilha continuam a ser os do utilizador.
    // Vai tudo num só passo do histórico, que no Affinity só guarda 1024.
    const tags = [], updates = operations('update').map(operation => {
        const { node, tag } = nodes.get(operation.object_id), applied = { ...tag.applied };
        return { operation, node, tag, applied, commands: updateCommands(factory, node, operation, applied, shifts.of(tag.id)) };
    });
    executeAll(doc, updates.flatMap(u => u.commands));
    for (const { operation, node, tag, applied } of updates) {
        const current = withoutShift(readNode(node), shifts.of(tag.id));
        for (const name of [...Object.keys(operation.set), ...(operation.reset ?? [])])
            if (name in current && !(name === 'geometry' && node.isTextNode))
                applied[name] = current[name];
        tags.push(tagCommand(doc, node, TAG_OBJECT, { id: tag.id, hash: operation.hash, applied }));
    }

    // 3. Ordem dos que já existiam.
    if (entry.order) {
        // O que o utilizador agrupou fica onde ele o pôs.
        const grouped = node => {
            for (let up = node.parent; up && !up.isSameNode(container); up = up.parent)
                if (!up.hasKey(TAG_VIEW))
                    return true;
            return false;
        };
        const current = [...nodes.keys()].filter(id => !gone.has(id) && !grouped(nodes.get(id).node));
        const units = new Map(); // o grupo de uma vista move-se inteiro; lá dentro ordenam-se os objetos
        for (const [id, { node, holds }] of viewGroups(container))
            holds.forEach(object => units.set(object, { key: `vista ${id}`, node }));
        const byKey = new Map([...units.values()].map(u => [u.key, u.node])), nodeOf = id => byKey.get(id) ?? nodes.get(id).node;
        for (const [ids, wanted] of orderSteps(current, entry.order, id => units.get(id)?.key))
            executeAll(doc, orderMoves(ids, wanted).map(([id, neighbour, isBefore]) =>
                moveCommand(doc, nodeOf(id), nodeOf(neighbour), isBefore ? NodeMoveType.Before : NodeMoveType.After)));
    }

    // 4. Criar tudo de uma vez e só mover os que não ficam no fim.
    const created = operations('create');
    if (created.length)
        append(tags, createObjects(factory, entry, container, nodes, created, shifts));
    const groups = viewGroups(container);
    for (const view of entry.views ?? []) { // nome novo no Archicad, se o utilizador não lhe tiver dado outro
        const group = groups.get(view.id);
        if (group && group.name !== view.name && group.node.userDescription === group.name)
            tags.push(DocumentCommand.createSetDescription(Selection.create(doc, group.node), view.name),
                tagCommand(doc, group.node, TAG_VIEW, { id: view.id, name: view.name }));
    }

    // 5. As marcas da instância são o último passo: sem elas o motor não confirma nada.
    const previous = readTag(container, TAG_INSTANCE) ?? {}, { page } = entry;
    if (page && !same(page, previous.page)) { // o Layout mudou de formato: o Fundo acompanha-o
        const background = backgroundOf(container);
        if (background)
            tags.push(DocumentCommand.createSetCurves(background.curvesInterface, factory.curves(sheetCurve(page))));
        if (previous.page)
            factory.warnings.add(`${entry.name}: a folha passou a ter ${page.width_mm} × ${page.height_mm} mm no Archicad. `
                + 'A página do documento não muda sozinha: acerte-a em Configuração do documento');
    }
    tags.push(tagCommand(doc, container, TAG_INSTANCE, { ...previous, id: entry.destination_instance_id,
        layout: entry.source_layout_guid, sync: plan.sync_id, project, dpi: factory.dpi, ...(page ? { page } : {}),
        ...(entry.action === 'create' && entry.views ? { views: true } : {}) }));
    tags.push(tagCommand(doc, container, TAG_PENDING, null));
    return tags;
}

// --- fundo da folha ----------------------------------------------------------------------

const backgroundOf = container => container.children.toArray().find(node => readTag(node, TAG_BACKGROUND));

/** Mostra, esconde ou cria o fundo branco de uma folha, por baixo de tudo e trancado para não se agarrar sem querer. */
const sheetCurve = ({ width_mm: w, height_mm: h }) => [['M', 0, 0], ['L', w, 0], ['L', w, h], ['L', 0, h], ['Z']];

function setBackground(doc, { node: container, objects }, sheet, visible) {
    let node = backgroundOf(container);
    if (!node && !visible)
        return;
    touched = true;
    goToSpreadOf(doc, container);
    const factory = new Factory(doc);
    factory.useSheet(container);
    if (!node) {
        [node] = addNodes(doc, [factory.definition({ type: 'path', fill: { rgba: [255, 255, 255, 255] }, stroke: null,
            commands: sheetCurve(sheet) })], container);
        const first = container.children.toArray()[0], selection = Selection.create(doc, node);
        if (objects.length)
            doc.executeCommand(DocumentCommand.createMoveNodes(selection, first, NodeMoveType.Before, NodeChildType.Main));
        executeAll(doc, [DocumentCommand.createSetDescription(selection, 'Fundo'), tagCommand(doc, node, TAG_BACKGROUND, {}),
            DocumentCommand.createSetEditable(selection, false)]);
    }
    if (visible) { // está trancado: não acompanha um Ctrl+A, nem o Layout que mudou de formato
        const selection = Selection.create(doc, node), { transform, domainTransform: outer } = node.transformInterface;
        const wanted = outer.multiply(asTransform(userShifts(container, objects).ofView(null) ?? IDENTITY));
        executeAll(doc, [DocumentCommand.createSetCurves(node.curvesInterface, factory.curves(sheetCurve(sheet))),
            DocumentCommand.createTransform(selection, wanted.multiply(outer.multiply(transform).inverted))]);
    }
    if (node.isVisible !== visible)
        doc.executeCommand(DocumentCommand.createSetVisibility(Selection.create(doc, node), visible));
}

/** Pôr ou tirar o fundo de cada folha do documento. */
function backgroundActions(doc, sheets) {
    return findContainers(doc).flatMap(container => {
        const sheet = sheets.find(s => s.guid === container.tag.layout), visible = !!backgroundOf(container.node)?.isVisible;
        return sheet ? [{ label: `${visible ? 'Tirar' : 'Pôr'} o fundo branco: ${container.node.userDescription || sheetName(sheet)}`, run: () => {
            keepingSpread(doc, () => setBackground(doc, container, sheet, !visible));
            return [visible ? 'Fundo escondido. Se a página continuar branca, ligue o fundo transparente em Configuração do documento.'
                : 'Fundo branco ligado.'];
        } }] : [];
    });
}

/**
 * O que foi escrito para outro formato de documento, sem o que o utilizador mudou: cinzentos e pretos de antes de
 * passar a CMYK (ou a RGB), e imagens que não se veem.
 */
function wrongInks(doc) {
    const press = isPress(doc), wrong = (now, applied) => Array.isArray(now) && now[0] === now[1] && now[1] === now[2]
        && (now.length === 8) !== press && same(now, applied);
    return findContainers(doc).map(({ node: container, objects }) => ({ container, objects: objects.flatMap(({ node, tag }) => {
        const isText = node.isTextNode, story = isText && node.storyInterface.story;
        if (!tag.applied || isText && story.isEmpty)
            return [];
        const brush = isText ? story.getGlyphAtts(0).brushFill : node.brushFillInterface.currentDescriptor, fill = readFill(brush);
        const bitmap = !isText && brush.fill?.bitmap;
        if (bitmap && bitmap.format.value !== doc.format.value && fill === tag.applied.fill)
            return [{ node, tag, picture: true }];
        const pen = isText ? null : readFill(node.lineStyleInterface.penFillDescriptor);
        const found = { fill: wrong(fill, tag.applied.fill) && fill, pen: wrong(pen, tag.applied.stroke?.colour) && pen };
        return (found.fill || found.pen) && !(isText && readNode(node).fill === 'vários') ? [{ node, tag, ...found }] : [];
    }) })).filter(c => c.objects.length);
}

function fixInks(doc, found = wrongInks(doc)) {
    const factory = new Factory(doc);
    touched = true;
    keepingSpread(doc, () => found.forEach(({ container, objects }) => {
        goToSpreadOf(doc, container);
        executeAll(doc, objects.flatMap(({ node, tag, fill, pen, picture }) => {
            const selection = Selection.create(doc, node), applied = { ...tag.applied }, commands = [];
            if (picture) {
                const { fill: { bitmap }, transform } = node.brushFillInterface.currentDescriptor;
                return [DocumentCommand.createSetBrushFill(selection, pictureFill(inFormat(bitmap, doc.format), transform))];
            }
            if (fill) {
                const ink = factory.fill({ rgba: fill });
                applied.fill = readFill(ink);
                commands.push(node.isTextNode ? DocumentCommand.createFormatText(selection, StoryDelta.createBrushFill(ink))
                    : DocumentCommand.createSetBrushFill(selection, ink));
            }
            if (pen) {
                const ink = factory.fill({ rgba: pen });
                applied.stroke = { ...applied.stroke, colour: readFill(ink) };
                commands.push(DocumentCommand.createSetPenFill(selection, ink));
            }
            return [...commands, tagCommand(doc, node, TAG_OBJECT, { ...tag, applied })];
        }));
    }));
    return found.reduce((sum, c) => sum + c.objects.length, 0);
}

/** Verdadeiro se esta execução já mexeu no documento: as mensagens de erro têm de o dizer. */
let touched = false;

function pendingMarks(doc) {
    const found = [];
    const visit = parent => {
        for (const node of parent.children.toArray()) {
            const tag = readTag(node, TAG_PENDING);
            if (tag)
                found.push(tag);
            else if (!node.hasKey(TAG_INSTANCE) && !node.hasKey(TAG_OBJECT) && node.children)
                visit(node);
        }
    };
    doc.spreads.toArray().forEach(visit);
    return found;
}

/**
 * Uma sincronização são vários passos no histórico. Se o utilizador anulou só alguns, anula os que faltam;
 * sem isto, o que já estava escrito parecia trabalho dele. Devolve se teve de o fazer.
 * `ask`: se já não se pode refazer, trabalhou depois de anular, e esse trabalho ia ser anulado também.
 */
function finishUndo(doc, ask = true) {
    let marks = pendingMarks(doc);
    if (!marks.length)
        return false;
    if (ask && !doc.history.canRedo && doc.history.position > 0 && !Application.confirm(
        'A última sincronização foi anulada só em parte, e depois disso o documento mudou.\n\n'
        + 'Para continuar é preciso anular o resto, e o que fez a seguir também se perde.\n\n'
        + 'OK: anular tudo até antes da sincronização.\nCancelar: não mexer. Pode copiar primeiro o seu trabalho para outro documento.',
        'Graphic Sync'))
        throw new Error('a última sincronização está anulada só em parte');
    touched = true;
    while (marks.length) {
        const position = doc.history.position, last = marks;
        if (position > 0)
            doc.undo();
        if (doc.history.position >= position)
            throw new Error('o documento foi guardado a meio de uma anulação; use Refazer até ao fim ou reponha a cópia de segurança');
        marks = pendingMarks(doc);
        if (marks.length < last.length && last.some(m => m.created && !marks.some(n => n.sync === m.sync)))
            doc.undo(); // o contentor vazio, criado no passo anterior à marca
    }
    return true;
}

/** Aplica o plano todo ou nada. `project` é a pasta do projeto vista do Affinity. Devolve avisos. */
function applyPlan(doc, plan, project = plan.project_directory) {
    if (plan.document_uuid !== doc.persistentUuid)
        throw new Error('o plano é de outro documento');
    const factory = new Factory(doc), containers = findContainers(doc);
    const of = plan.instances.reduce((sum, i) => sum + i.operations.filter(o => o.op === 'create' || o.op === 'update').length, 0);
    let done = 0;
    factory.chunk = Math.max(500, Math.ceil(of / 20));
    factory.advance = count => progress(project, 'apply', { done: done += count, of });
    factory.advance(0);
    keepingSpread(doc, () => {
        const before = touched;
        try {
            touched = true;
            // Todas as marcas primeiro e todas tiradas no fim: enquanto houver uma, sabe-se que é preciso anular.
            const opened = plan.instances.map(entry => openInstance(doc, plan, entry, containers));
            const tags = plan.instances.map((entry, i) => {
                factory.images = join(project, entry.images.replace(/\//g, '\\'));
                const tagged = applyInstance(factory, plan, entry, opened[i], project);
                factory.advance(entry.operations.filter(o => o.op === 'update').length);
                return tagged;
            });
            tags.forEach((commands, i) => {
                goToSpreadOf(doc, opened[i].container);
                executeAll(doc, commands);
            });
        } catch (error) {
            // Pela marca e não pela posição: com o histórico cheio, as posições já não são as mesmas.
            finishUndo(doc, false);
            touched = before;
            throw error;
        }
    });
    return [...factory.warnings];
}

/** Dá identidade própria a cópias, que nascem com o ID do original. */
function registerCopies(doc, containers) {
    touched = true;
    keepingSpread(doc, () => {
        for (const { node, tag } of containers) {
            goToSpreadOf(doc, node);
            doc.executeCommand(tagCommand(doc, node, TAG_INSTANCE, { ...tag, id: randomId(), from: tag.id }));
        }
    });
    return containers.length;
}

function selectedContainers(doc) {
    const selected = doc.selection.nodes.toArray();
    const contains = (container, node) => {
        for (let n = node; n; n = n.parent)
            if (n.isSameNode(container))
                return true;
        return false;
    };
    return findContainers(doc).filter(({ node }) => selected.some(s => contains(node, s)));
}

// --- conversa com o motor --------------------------------------------------------------------

const join = (folder, name) => folder.replace(/[\\/]+$/, '') + '\\' + name;

function readJson(path) {
    return JSON.parse(File.readAll(path).toString().replace(/^\uFEFF/, ''));
}

function writeJson(path, value) {
    const temporary = `${path}.tmp`;
    const file = File.create(temporary, 'wb');
    file.writeString(JSON.stringify(value));
    file.close();
    // O motor pode ter o ficheiro aberto por instantes; no Windows isso impede a troca.
    for (let attempt = 1; ; attempt++) {
        try {
            if (FileSystemApi.exists(path))
                FileSystemApi.remove(path);
            FileSystemApi.rename(temporary, path);
            return;
        } catch (error) {
            if (attempt === 40)
                throw error;
            Timer.sleep(50);
        }
    }
}

/** Hora do último sinal de vida do motor, ou 0. */
function lastBeat(project) {
    const path = join(project, 'affinity\\motor.json');
    for (let attempt = 0; attempt < 5 && FileSystemApi.exists(path); attempt++) {
        try {
            return readJson(path).time_ms;
        } catch {
            Timer.sleep(50); // apanhado a meio da escrita
        }
    }
    return 0;
}

/**
 * Entrega um pedido ao motor e espera pela resposta com o mesmo ID. Uma folha grande pode demorar minutos:
 * espera-se enquanto o motor der sinal de vida, e desiste-se depressa se ele não estiver aberto.
 */
function ask(project, request) {
    const id = randomId().slice(5), reply = join(project, 'affinity\\reply.json');
    writeJson(join(project, 'affinity\\request.json'), { request_id: id, ...request });
    let beat = lastBeat(project), limit = Date.now() + ENGINE_START_MS;
    for (; Date.now() < limit; Timer.sleep(200)) {
        let answer = null;
        try {
            if (FileSystemApi.exists(reply))
                answer = readJson(reply);
        } catch {
            continue; // apanhado a meio da troca de ficheiros
        }
        if (answer?.request_id === id)
            return answer;
        const now = lastBeat(project);
        if (now && now !== beat) {
            beat = now;
            limit = Date.now() + ENGINE_LOST_MS;
        }
    }
    throw new Error('o programa Graphic Sync não está aberto. Abra-o e execute o script outra vez');
}

function askOk(project, request) {
    const answer = ask(project, request);
    if (answer.error) {
        const error = new Error(answer.error.message);
        Object.assign(error, { code: answer.error.code, instances: answer.error.instances ?? [] });
        throw error;
    }
    return answer;
}

// --- interface ---------------------------------------------------------------------------------

/** Fora das pastas autorizadas o Affinity lança um erro em vez de responder. */
function reachable(path) {
    try {
        return FileSystemApi.exists(path);
    } catch {
        throw new Error(`o Affinity ainda não tem acesso à pasta\n${path.replace(/[\\/][^\\/]*$/, '')}\n\n`
            + 'Adicione-a em Configurações > Scripts > Acesso ao sistema de arquivos (só uma vez) e execute outra vez');
    }
}

function holdsSheets(folder) {
    try {
        return FileSystemApi.exists(join(folder, 'folhas.json'));
    } catch { // pasta por autorizar
        return false;
    }
}

/**
 * Pasta de trabalho do motor: <utilizador>\GraphicSync, mesmo que a Área de Trabalho esteja no OneDrive. Com ela noutro
 * disco, é a pasta autorizada que tiver as folhas: as dos projetos antigos, ao lado do .pln, têm o mesmo nome e não as têm.
 */
function hubFolder(desktop, roots = [], holds = holdsSheets) {
    const home = /^[a-z]:\\[^\\]+\\[^\\]+/i.exec(desktop);
    const places = [...(home ? [join(home[0], 'GraphicSync')] : []),
        ...roots.filter(root => /[\\/]GraphicSync[\\/]?$/i.test(root)).map(root => root.replace(/[\\/]$/, ''))];
    return places.find(holds) ?? places[0] ?? null;
}

function chooseProject() {
    if (!Application.confirm('Não encontrei nenhuma folha. Abra o programa Graphic Sync, adicione o PDF e execute outra vez.\n\n'
        + 'Se já tem um projeto noutra pasta, carregue em OK para o escolher (graphicsync.manifest.json).', 'Graphic Sync'))
        return null;
    const path = Application.chooseFile();
    if (!path)
        return null;
    if (!/[\\/]graphicsync\.manifest\.json$/i.test(path))
        throw new Error('esse ficheiro não é um graphicsync.manifest.json');
    reachable(path);
    return path.replace(/[\\/][^\\/]*$/, '');
}

/** folhas.json: os projetos que o motor conhece e os que estão abertos no Archicad. */
function catalogue() {
    const hub = hubFolder(Application.userDesktopPath, Environment.fileSystemRoots?.map(String)), path = hub && join(hub, 'folhas.json');
    return path && reachable(path) ? readJson(path) : null;
}

/** Folhas que se podem colocar, cada uma com o seu projeto. null se o utilizador desistir. */
function availableSheets(ask = true) {
    const sheets = catalogue()?.projects.flatMap(p => p.layouts.map(l => ({ ...l, project: p.folder }))) ?? [];
    if (sheets.length || !ask)
        return sheets;
    const project = chooseProject();
    return project && sheetsOf(project);
}

const sheetsOf = project => {
    const path = join(project, 'affinity\\layouts.json');
    return reachable(path) ? readJson(path).layouts.map(l => ({ ...l, project })) : [];
};

/** Projeto a que o documento já está ligado, ou null. */
function linkedProject(containers) {
    const folders = [...new Set(containers.map(c => c.tag.project).filter(Boolean))];
    if (!folders.length)
        return null;
    const found = folders.find(folder => reachable(join(folder, 'graphicsync.manifest.json')));
    // A pasta pode ter mudado de nome: o projeto é o que tiver estas folhas.
    const moved = !found && availableSheets(false).find(s => containers.some(c => c.tag.layout === s.guid));
    if (!found && !moved)
        throw new Error(`a pasta deste projeto já não existe:\n${folders[0]}`);
    return found || moved.project;
}

function describePlan(plan) {
    const lines = [];
    for (const entry of plan.instances) {
        const count = kind => entry.operations.filter(o => o.op === kind).length;
        lines.push(`${entry.name}: ${count('create')} novos, ${count('update')} alterados, ${count('delete')} apagados`
            + (entry.order ? ', nova ordem' : ''));
    }
    const section = (title, items) => {
        if (items.length)
            lines.push('', title, ...items.slice(0, 10).map(i => `• ${i}`), ...(items.length > 10 ? [`… e mais ${items.length - 10}`] : []));
    };
    section(`${plan.conflicts.length} conflito(s). Ficam como estão até decidir na janela Graphic Sync:`,
        plan.conflicts.map(c => `${c.object_name}: ${c.property_name ? `mudou ${c.property_name}` : 'foi apagado no Archicad'}`));
    section('Avisos:', plan.warnings);
    return lines;
}

/** Pede um plano (ou, com `action` = 'preview', as imagens do que ele mudaria). null se o utilizador desistir. */
function requestPlan(doc, project, place, action = 'plan') {
    finishUndo(doc);
    const known = new Set(findContainers(doc).map(c => c.tag.id)), copied = () => findContainers(doc).some(c => !known.has(c.tag.id));
    let change = null, tries = 0;
    for (;;) {
        try {
            return askOk(project, { action, place, document_change: change, state: readState(doc) });
        } catch (error) {
            if (error.code === 'document_path_changed' && !change) {
                if (Application.confirm('Este documento tem outro nome ou outra pasta desde a última sincronização.\n\n'
                    + 'É o MESMO documento, movido ou com nome novo?', 'Graphic Sync')) {
                    change = 'moved';
                    continue;
                }
                if (!Application.confirm('Então é uma CÓPIA, que passa a ser sincronizada em separado?', 'Graphic Sync'))
                    return null;
                change = 'copied';
                registerCopies(doc, findContainers(doc));
                continue;
            }
            const elsewhere = error.code === 'instance_elsewhere'
                && findContainers(doc).filter(c => error.instances.includes(c.tag.id));
            if (elsewhere?.length && (tries += 1) < 20) {
                if (!Application.confirm(`${sentence(error.message)}\n\nPassa a ser sincronizada em separado?`, 'Graphic Sync'))
                    return null;
                registerCopies(doc, elsewhere);
                continue;
            }
            while (doc.history.canUndo && copied()) // o motor não chegou a conhecê-las: voltam a ter o ID do original
                doc.undo();
            throw error;
        }
    }
}

/** Aplica um plano já aceite pelo utilizador e regista-o no motor. Devolve o que lhe dizer. */
function carryOut(doc, project, plan) {
    const warnings = applyPlan(doc, plan, project);
    progress(project, 'confirm');
    try {
        askOk(project, { action: 'confirm', state: readState(doc) });
    } catch (error) {
        warnings.push(`O documento foi atualizado, mas o motor não o registou (${error.message}). Fica registado na próxima vez.`);
    }
    const folder = join(project, 'Ficheiros Affinity');
    return [doc.path || !FileSystemApi.exists(folder) ? 'Feito. Guarde o documento.' : `Feito. Guarde o documento, por exemplo em\n${folder}`, ...warnings];
}

function newDocument(sheet, press = false) {
    const options = NewDocumentOptions.createDefault();
    if (press)
        options.rasterFormat = RasterFormat.CMYKA8; // com o perfil CMYK escolhido nas configurações do Affinity
    options.dpi = 300;
    options.units = UnitType.Millimetre;
    options.width = sheet.width_mm;
    options.height = sheet.height_mm;
    options.marginsEnabled = false;
    options.isTransparentBackground = true; // o branco é a camada Fundo, que se pode esconder
    return Document.create(options);
}

const engineAlive = project => {
    try {
        return Date.now() - lastBeat(project) <= ENGINE_LOST_MS;
    } catch { // pasta por autorizar
        return false;
    }
};

/** Coloca uma folha na página ativa. null se o utilizador desistir. */
function place(doc, sheet, background) {
    const answer = requestPlan(doc, sheet.project, [sheet.guid])?.plan;
    if (!answer)
        return null;
    // O plano também traz o que mudou nas folhas já colocadas; aqui só se pediu para colocar.
    const plan = { ...answer, instances: answer.instances.filter(i => i.action === 'create') };
    const lines = carryOut(doc, sheet.project, plan);
    const ids = plan.instances.map(i => i.destination_instance_id);
    try {
        findContainers(doc).filter(c => ids.includes(c.tag.id) && c.tag.layout === sheet.guid)
            .forEach(c => keepingSpread(doc, () => setBackground(doc, c, sheet, background)));
    } catch (error) {
        lines.push(`A folha foi colocada, mas sem o fundo (${error.message}).`);
    }
    return [...lines, ...plan.warnings];
}

const emptyPage = doc => !doc.currentSpread.children.toArray().length;

/** Deixa ativa uma página vazia com o tamanho da folha: a atual, se `reuse` e estiver vazia, ou uma nova no fim. */
function pageFor(doc, sheet, reuse) {
    if (!reuse || !emptyPage(doc)) {
        const before = doc.spreads.toArray().length;
        doc.addPages(doc.pageCount - 1, true, 1);
        if (doc.spreads.toArray().length === before) {
            doc.undo();
            throw new Error('este documento tem páginas lado a lado; escolha "Por cima, nesta página"');
        }
        doc.executeCommand(DocumentCommand.createSetCurrentSpread(doc.spreads.toArray().at(-1)));
    }
    const [width, height] = [sheet.width_mm, sheet.height_mm].map(mm => mm * doc.dpi / 25.4);
    const box = doc.currentSpread.getSpreadExtents(false, false, false);
    if (Math.abs(box.width - width) > 1 || Math.abs(box.height - height) > 1)
        doc.setSpreadSizeWithAnchor(doc.currentSpread, width, height, SpatialAnchor.TopLeft);
}

/**
 * Coloca várias folhas, uma a uma: se uma falhar, as outras ficam. `doc` null: documento novo.
 * `background` sem valor: branco numa página só dela, para não tapar o que já lá estiver.
 */
function placeSheets(doc, sheets, { newPage = true, background, press = false } = {}) {
    for (const sheet of sheets) {
        reachable(join(sheet.project, 'graphicsync.manifest.json')); // um projeto do Add-On fica ao lado do .pln
        if (!engineAlive(sheet.project)) // antes de criar um documento que ficaria vazio
            throw new Error('o programa Graphic Sync não está aberto. Abra-o e execute o script outra vez');
    }
    const target = doc ?? newDocument(sheets[0], press), lines = new Set(), failed = [];
    let placed = 0;
    for (const [i, sheet] of sheets.entries()) {
        const before = target.history.position;
        const dropPage = () => { // a página que se criou para uma folha que não entrou
            while (newPage && emptyPage(target) && target.history.position > before && target.history.canUndo)
                target.undo();
        };
        running = { sheet: i + 1, total: sheets.length, name: sheetName(sheet) };
        progress(sheet.project, 'plan');
        try {
            if (newPage)
                pageFor(target, sheet, !i || emptyPage(target));
            const answer = place(target, sheet, background ?? (newPage || !doc && !i));
            if (!answer) {
                dropPage();
                break;
            }
            answer.forEach(line => lines.add(line));
            placed++;
        } catch (error) {
            dropPage();
            if (sheets.length === 1) {
                progress(sheet.project, 'failed');
                throw error;
            }
            failed.push(`${sheetName(sheet)}: ${error.message}`);
            if (!error.code) { // não veio do motor: as seguintes falhavam da mesma maneira
                failed.push(...sheets.slice(i + 1).map(s => `${sheetName(s)}: não se tentou`));
                break;
            }
        }
    }
    progress(sheets[0].project, placed ? 'done' : 'failed', { placed });
    if (sheets.length === 1)
        return placed ? [...lines] : null;
    return [`${placed} de ${sheets.length} folha(s) colocada(s).`, ...(failed.length ? ['Ficaram de fora:', ...failed] : []), ...lines];
}

/** Abre, em separadores próprios, a folha com as alterações marcadas. O documento não muda. */
function showChanges(doc, project) {
    const answer = requestPlan(doc, project, [], 'preview');
    if (!answer)
        return null;
    for (const { file } of answer.previews)
        Document.load(join(project, file.replace(/\//g, '\\')));
    return [...(answer.previews.length
        ? ['O documento não foi alterado. Veja as imagens que se abriram, volte a este documento e execute outra vez.', '',
            ...answer.previews.map(p => `${p.name}: ${p.summary}`)]
        : ['Não há nada para atualizar.']), ...answer.warnings];
}

const sheetName = sheet => `${sheet.id ? `${sheet.id} ` : ''}${sheet.name}`;

/** Com vários projetos, cada folha diz de qual é. */
function sheetNames(sheets) {
    const several = new Set(sheets.map(s => s.project)).size > 1;
    return sheets.map(s => (several ? `${s.project.split(/[\\/]/).pop()}: ` : '') + sheetName(s));
}

/** Uma janela com texto e listas de escolha. Devolve os índices escolhidos, ou null se for cancelada. */
function choose(lines, choices) {
    const dialog = Dialog.create('Graphic Sync'), group = dialog.addColumn().addGroup('');
    dialog.initialWidth = 520; // os nomes das folhas não cabem na largura normal
    for (const line of lines)
        group.addStaticText('', line).isFullWidth = true;
    const combos = choices.map(({ label, options }) => {
        const combo = group.addComboBox(label, options, 0);
        combo.isFullWidth = true;
        return combo;
    });
    return dialog.runModal().equals(DialogResult.Ok) ? combos.map(c => c.selectedIndex) : null;
}

const folderName = folder => folder.split(/[\\/]/).filter(Boolean).pop();
const samePlace = (a, b) => a.replace(/\//g, '\\').toLowerCase() === b.replace(/\//g, '\\').toLowerCase();

/** `open`: os projetos abertos no Archicad que já têm folhas; `all`: todos os que as têm; `waiting`: abertos ainda sem folhas. */
function projectChoices(data) {
    const all = data.projects.filter(p => p.layouts.length)
        .map(p => ({ folder: p.folder, name: p.name ?? folderName(p.folder), current: !!p.current,
            sheets: p.layouts.map(l => ({ ...l, project: p.folder })) }));
    return { all, open: all.filter(p => p.current), waiting: data.waiting ?? [], filtered: !!data.filtered };
}

/** Qual é o projeto em que se está a trabalhar. null se o utilizador desistir. `every`: pedido de ver todos. */
function pickProject({ all, open, waiting, filtered }, every = false) {
    if (!every && filtered && open.length === 1 && !waiting.length)
        return open[0];
    if (!filtered && all.length === 1)
        return all[0];
    const listed = !every && open.length ? open : all, more = listed !== all;
    const lines = waiting.length ? [`Aberto no Archicad e ainda sem folhas: ${waiting.join(', ')}.`,
        'Envie-as em Graphic Sync > Enviar folhas para o Affinity, ou escolha outro projeto.'] : [];
    const first = lines.length ? ['(escolha um projeto)'] : [];
    const options = [...first, ...listed.map(p => p.name), ...(more ? ['Mostrar todos os projetos...'] : [])];
    const chosen = choose(lines, [{ label: 'Projeto:', options }]);
    if (!chosen)
        return null;
    const index = chosen[0] - first.length;
    if (index < 0)
        return pickProject({ all, open, waiting, filtered }, every);
    return index < listed.length ? listed[index] : pickProject({ all, open, waiting, filtered }, true);
}

/** Folhas com visto. Devolve { sheets, newPage, background, press, here }, { other: true } ou null. */
function sheetDialog(doc, project, { mustBeHere = false, canSwitch = false } = {}) {
    const dialog = Dialog.create('Graphic Sync'), { sheets } = project;
    // Em largura inteira, senão o Affinity corta os nomes (TESTED no 3.3.4). Muitas folhas: duas colunas, com as opções à parte.
    const columns = sheets.length > 12 ? 2 : 1, rows = Math.ceil(sheets.length / columns), ticks = [];
    dialog.initialWidth = columns > 1 ? 960 : 520;
    const wide = item => {
        item.isFullWidth = true;
        return item;
    };
    let group = null;
    for (let i = 0; i < columns; i++) {
        group = dialog.addColumn().addGroup(i ? ' ' : `Folhas de ${project.name}`);
        for (const sheet of sheets.slice(i * rows, (i + 1) * rows))
            ticks.push(wide(group.addCheckBox(sheetName(sheet), sheets.length === 1)));
    }
    if (columns > 1)
        group = dialog.addColumn().addGroup('');
    const tickAll = sheets.length > 1 ? wide(group.addCheckBox(`Todas as ${sheets.length} folhas`, false)) : null;
    const other = canSwitch ? wide(group.addCheckBox('Outro projeto...', false)) : null;
    const list = (label, options) => wide(group.addComboBox(label, options, 0));
    const where = mustBeHere ? null : list('Onde:',
        ['Documento novo, RGB (ecrã)', 'Documento novo, CMYK (impressão)', ...(doc ? ['Neste documento'] : [])]);
    const how = list('Cada folha:', ['Numa página nova', 'Por cima, nesta página']);
    const fill = list('Fundo:', ['Automático', 'Branco', 'Transparente']);
    if (!dialog.runModal().equals(DialogResult.Ok))
        return null;
    if (other?.value)
        return { other: true };
    const picked = sheets.filter((sheet, i) => tickAll?.value || ticks[i].value);
    if (!picked.length) {
        Application.alert('Ponha o visto em pelo menos uma folha.', 'Graphic Sync');
        return sheetDialog(doc, project, { mustBeHere, canSwitch });
    }
    return { sheets: picked, newPage: how.selectedIndex === 0, background: [undefined, true, false][fill.selectedIndex],
        here: mustBeHere || where.selectedIndex === 2, press: where?.selectedIndex === 1 };
}

/** Documento sem nada do Graphic Sync: escolher o projeto e as folhas, e colocá-las. */
function firstPlacement(doc) {
    let data = catalogue(), project = null;
    let choices = data && projectChoices(data);
    if (choices?.filtered && !choices.all.some(p => engineAlive(p.folder))) // o que está aberto no Archicad é o motor que o diz
        throw new Error('o programa Graphic Sync não está aberto. Abra-o e execute o script outra vez');
    if (!choices?.all.length) {
        const folder = chooseProject();
        if (!folder)
            return null;
        project = { folder, name: folderName(folder), sheets: sheetsOf(folder) };
    }
    for (let every = false; ; every = true) {
        const found = project ?? pickProject(choices, every);
        if (!found)
            return null;
        if (!found.sheets.length)
            throw new Error('esse projeto ainda não tem folhas. Adicione o PDF no programa Graphic Sync');
        const chosen = sheetDialog(doc, found, { canSwitch: !project && choices.all.length > 1 });
        if (!chosen?.other)
            return chosen && placeSheets(chosen.here ? doc : null, chosen.sheets, chosen);
    }
}

/** Documento já ligado: vê logo o que mudou e propõe atualizar. */
function update(doc, project) {
    const plan = requestPlan(doc, project, [])?.plan;
    if (!plan)
        return null;
    const changes = plan.instances.length > 0, actions = [];
    if (changes)
        actions.push({ label: 'Atualizar', run: () => {
            running = { sheet: 1, total: 1, name: 'Atualização' };
            try {
                const lines = carryOut(doc, project, plan);
                progress(project, 'done');
                return lines;
            } catch (error) {
                progress(project, 'failed');
                throw error;
            }
        } });
    if (changes || plan.conflicts.length)
        actions.push({ label: 'Ver primeiro o que muda (imagem)', run: () => showChanges(doc, project) });
    const inks = wrongInks(doc), wrong = inks.flatMap(c => c.objects), hidden = wrong.filter(o => o.picture).length, black = wrong.length - hidden;
    if (wrong.length)
        actions.push({ label: isPress(doc) ? 'Acertar para impressão (pretos e imagens)' : 'Acertar pretos e imagens',
            run: () => [`${fixInks(doc, inks)} objeto(s) acertados. Guarde o documento.`] });
    if (!actions.length)
        actions.push({ label: 'Fechar', run: () => null });
    const data = catalogue(), choices = data && projectChoices(data);
    const mine = choices?.all.find(p => samePlace(p.folder, project))
        ?? { folder: project, name: folderName(project), sheets: sheetsOf(project) };
    const here = { ...mine, sheets: mine.sheets.map(s => ({ ...s, project })) };
    const elsewhere = choices?.filtered && !mine.current;
    if (here.sheets.length)
        actions.push({ label: `Colocar folhas de ${here.name}...`, run: () => {
            const chosen = sheetDialog(doc, here, { mustBeHere: true });
            return chosen && placeSheets(doc, chosen.sheets, chosen);
        } });
    if (choices && (elsewhere || choices.all.some(p => !samePlace(p.folder, project))))
        actions.push({ label: 'Colocar folhas de outro projeto, num documento novo...', run: () => firstPlacement(null) });
    actions.push(...backgroundActions(doc, sheetsOf(project)));
    const ids = findContainers(doc).map(c => c.tag.id);
    if (new Set(ids).size < ids.length)
        actions.push({ label: 'Registar cópia (da seleção)', run: () => {
            const containers = selectedContainers(doc);
            if (!containers.length)
                throw new Error('selecione primeiro a cópia, no painel Camadas');
            return [`${registerCopies(doc, containers)} cópia(s) registada(s). Já podem ser atualizadas em separado.`];
        } });
    const stray = strayObjects(doc), quiet = !changes && !plan.conflicts.length && !plan.warnings.length;
    const chosen = choose([...(elsewhere ? [`Este documento é do projeto ${mine.name}; no Archicad está aberto outro `
        + `(${[...choices.open.map(p => p.name), ...choices.waiting].join(', ')}).`] : []), ...(quiet ? ['Está tudo em dia.'] : changes ? [] : ['Não há nada para atualizar.']), ...describePlan(plan).filter(Boolean),
        ...(black && isPress(doc) ? [`${black} objeto(s) têm o preto em quatro tintas: na impressão, as linhas finas e o texto podem sair esborratados.`] : []),
        ...(hidden ? [`${hidden} imagem(ns) do Archicad não se veem, porque o documento tem outro formato de cor.`] : []),
        ...(stray ? [`${stray} objeto(s) do Archicad estão fora da camada da folha: não são atualizados.`] : [])],
        [{ label: 'Ação:', options: actions.map(a => a.label) }]);
    return chosen && actions[chosen[0]].run();
}

const sentence = text => `${text[0].toUpperCase()}${text.slice(1)}${/[.!?]$/.test(text) ? '' : '.'}`;

function main() {
    touched = false;
    try {
        const doc = Document.current;
        if (doc && /[\\/]affinity[\\/]preview[\\/]/i.test(doc.path || ''))
            throw new Error('esta é a imagem das alterações; volte ao separador do seu documento e tente de novo');
        const project = doc && linkedProject(findContainers(doc));
        const lines = project ? update(doc, project) : firstPlacement(doc);
        if (lines)
            Application.alert(lines.join('\n'), 'Graphic Sync');
    } catch (error) {
        console.error(error.stack || String(error));
        Application.alert(`${touched ? 'Não ficou tudo feito. Se precisar, use Ctrl+Z.' : 'Nada foi alterado no documento.'}\n\n${sentence(error.message || String(error))}`, 'Graphic Sync');
    }
}

// A Biblioteca de scripts corre o ficheiro de cima a baixo; os testes declaram GRAPHICSYNC_TEST e chamam as peças.
if (typeof GRAPHICSYNC_TEST === 'undefined')
    main();
else
    module.exports = { main, applyPlan, backgroundOf, pageFor, placeSheets, pickProject, projectChoices, requestPlan, sheetDialog, isPress, commonShift, changedProperties, describePlan, familyCandidates, findContainers, finishUndo, fixInks, fontTraits, hash,
        hubFolder, invert, multiply, newDocument, orderMoves, orderSteps, readState, registerCopies, same, setBackground, sheetNames, strayObjects, viewGroups, wrongInks };
