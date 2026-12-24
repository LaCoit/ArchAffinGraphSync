'use strict';

// Graphic Sync: capability spike do Affinity (Fase 4). Escrito para o SDK 3.3.4.
//
// Se o documento ativo não tiver marcas deste teste, cria um documento NOVO e testa nele.
// Se tiver, só lê: serve para verificar guardar/reabrir, duplicação manual e Guardar Como.
// Nunca escreve num documento do utilizador. Instruções: README.md nesta pasta.

const { Application } = require('/application.js');
const { SVG11 } = require('/colours.js');
const { BlendMode } = require('/common.js');
const { AddChildNodesCommandBuilder, CompoundCommandBuilder, DocumentCommand, NodeChildType, NodeMoveType } = require('/commands.js');
const { Document, DocumentPreset } = require('/document.js');
const { FillDescriptor } = require('/fills.js');
const { Curve, PolyCurve, Rectangle } = require('/geometry.js');
const { LineStyleDescriptor } = require('/linestyle.js');
const { ArtTextNodeDefinition, ContainerNodeDefinition, PolyCurveNodeDefinition } = require('/nodes.js');
const { Selection, TextSelection } = require('/selections.js');
const { StoryBuilder } = require('/storybuilder.js');

const KEY_INSTANCE = 'graphicsync.instance_id';
const KEY_OBJECT = 'graphicsync.object_id';
const KEY_DOCUMENT = 'graphicsync.document_uuid';
const ID_A = 'SPIKE-INST-A';
const ID_B = 'SPIKE-INST-B';

function setTag(doc, node, key, value) {
    const selection = Selection.create(doc, node);
    doc.executeCommand(DocumentCommand.createSetTagValueForKey(selection, key, value));
}

function getTag(node, key) {
    return node.hasKey(key) ? node.getValueForKey(key) : null;
}

function add(doc, definition, parent = null) {
    const builder = AddChildNodesCommandBuilder.create();
    if (parent)
        builder.setInsertionTarget(parent);
    builder.addNode(definition);
    const command = builder.createCommand(false, NodeChildType.Main);
    doc.executeCommand(command);
    const node = command.newNodes[0];
    if (!node)
        throw new Error('o comando não devolveu o nó criado');
    return node;
}

function boxDefinition(x, y, colour, name) {
    const poly = PolyCurve.create();
    poly.addCurve(Curve.createRectangle(new Rectangle(x, y, 300, 200)));
    const none = FillDescriptor.createNone();
    const definition = PolyCurveNodeDefinition.create(
        poly, FillDescriptor.createSolid(colour, BlendMode.Normal), none, LineStyleDescriptor.createDefault(1), none);
    definition.userDescription = name;
    return definition;
}

function textDefinition(doc, x, y, text) {
    const story = StoryBuilder.create().setToArtisticTextDefaultStyle(doc.dpi, doc.format).addText(text);
    return ArtTextNodeDefinition.createFromStoryBuilder({ x, y }, story);
}

const childrenOf = node => node.children.toArray();
const objectIds = node => childrenOf(node).map(child => getTag(child, KEY_OBJECT));

function childWithId(node, id) {
    const child = childrenOf(node).find(c => getTag(c, KEY_OBJECT) === id);
    if (!child)
        throw new Error(`objeto ${id} não encontrado`);
    return child;
}

function expect(condition, message) {
    if (!condition)
        throw new Error(message);
}

function managedNodes(doc) {
    return doc.layers.all.toArray().filter(node => node.hasKey(KEY_INSTANCE));
}

function runWriteTests() {
    const lines = [];
    const test = (name, body) => {
        try {
            const detail = body();
            lines.push(`OK     ${name}${detail ? `: ${detail}` : ''}`);
        } catch (e) {
            lines.push(`FALHA  ${name}: ${e.message || e}`);
        }
    };

    const presets = DocumentPreset.all;
    const preset = presets.find(p => p.name.includes('A4')) || presets[0];
    const doc = Document.createFromPreset(preset, true);
    let a, b, replaced = false;

    test('1 UUID do documento', () => {
        expect(doc.persistentUuid, 'vazio');
        return doc.persistentUuid;
    });
    test('2 criar layer, curva e texto', () => {
        a = add(doc, ContainerNodeDefinition.create('GS TESTE A'));
        const hatch = add(doc, boxDefinition(100, 100, SVG11.lightgrey, 'trama'), a);
        const text = add(doc, textDefinition(doc, 150, 220, 'Cozinha'), a);
        setTag(doc, hatch, KEY_OBJECT, 'trama');
        setTag(doc, text, KEY_OBJECT, 'texto');
        expect(childrenOf(a).length === 2, `esperados 2 filhos, há ${childrenOf(a).length}`);
        return `ordem ${objectIds(a).join(' > ')}`;
    });
    test('3 gravar e ler ID no nó', () => {
        setTag(doc, a, KEY_INSTANCE, ID_A);
        setTag(doc, a, KEY_DOCUMENT, doc.persistentUuid);
        expect(getTag(a, KEY_INSTANCE) === ID_A, `lido ${getTag(a, KEY_INSTANCE)}`);
    });
    test('4 duplicar por script', () => {
        b = a.duplicate();
        expect(b && childrenOf(b).length === childrenOf(a).length, 'cópia incompleta');
        const copied = getTag(b, KEY_INSTANCE);
        setTag(doc, b, KEY_INSTANCE, ID_B);
        expect(getTag(b, KEY_INSTANCE) === ID_B, 'a cópia não aceitou ID novo');
        expect(getTag(a, KEY_INSTANCE) === ID_A, 'o ID do original mudou');
        return copied === ID_A ? 'a cópia traz o ID do original' : `ID na cópia: ${copied}`;
    });
    test('5 alterar texto só na cópia', () => {
        const text = childWithId(b, 'texto');
        // Sem o intervalo do texto todo, createSetText acrescenta em vez de substituir.
        const range = text.storyInterface.storyRange;
        range.end = text.storyInterface.story.length;
        const selection = Selection.create(doc, text);
        selection.addSubSelectionForNode(text, TextSelection.create([range]));
        doc.executeCommand(DocumentCommand.createSetText(selection, 'Kitchen'));
        expect(childWithId(b, 'texto').text === 'Kitchen', `na cópia ficou "${childWithId(b, 'texto').text}"`);
        expect(childWithId(a, 'texto').text === 'Cozinha', 'o original mudou');
    });
    test('6 mudar a ordem', () => {
        const before = objectIds(a);
        const [first, second] = childrenOf(a);
        doc.executeCommand(DocumentCommand.createMoveNodes(
            Selection.create(doc, first), second, NodeMoveType.After, NodeChildType.Main));
        const after = objectIds(a);
        expect(before.join() !== after.join(), 'a ordem não mudou');
        return `${before.join(' > ')} passou a ${after.join(' > ')}`;
    });
    test('7 agrupar', () => {
        const nodes = [
            add(doc, boxDefinition(500, 100, SVG11.red, 'g1')),
            add(doc, boxDefinition(550, 150, SVG11.blue, 'g2'))];
        doc.executeCommand(DocumentCommand.createGroupNodes(Selection.create(doc, nodes)));
        const group = nodes[0].parent;
        expect(group && nodes[1].parent && group.isSameNode(nodes[1].parent), 'os nós não ficaram no mesmo pai');
        expect(group.isGroupNode, 'o pai não é um grupo');
    });
    test('8 substituir conteúdo e preservar o manual', () => {
        const manual = add(doc, boxDefinition(500, 500, SVG11.green, 'MANUAL'));
        const builder = AddChildNodesCommandBuilder.create();
        builder.setInsertionTarget(a);
        builder.addNode(boxDefinition(120, 120, SVG11.orange, 'trama v2'));
        const compound = CompoundCommandBuilder.create()
            .addCommand(DocumentCommand.createDeleteSelection(Selection.create(doc, childWithId(a, 'trama'))), false)
            .addCommand(builder.createCommand(false, NodeChildType.Main), true);
        doc.executeCommand(compound.createCommand());
        expect(!objectIds(a).includes('trama') && childrenOf(a).length === 2, 'conteúdo não substituído');
        expect(getTag(a, KEY_INSTANCE) === ID_A, 'o ID da instância perdeu-se');
        expect(objectIds(b).includes('trama'), 'a cópia foi afetada');
        expect(manual.userDescription === 'MANUAL', 'o objeto manual foi afetado');
        replaced = true;
    });
    test('9 anular e refazer a substituição', () => {
        expect(replaced, 'não executado porque o teste 8 falhou');
        doc.undo();
        expect(objectIds(a).includes('trama'), 'anular não repôs o objeto e o seu ID');
        doc.redo();
        expect(!objectIds(a).includes('trama'), 'refazer não repetiu a substituição');
    });

    lines.push('', 'Falta: guardar este documento, fechar, reabrir e correr o script outra vez.');
    return lines;
}

function runReadTests(doc, nodes) {
    const ids = nodes.map(node => getTag(node, KEY_INSTANCE));
    const repeated = [...new Set(ids.filter((id, i) => ids.indexOf(id) !== i))];
    const storedNode = nodes.find(node => node.hasKey(KEY_DOCUMENT));
    const stored = storedNode ? getTag(storedNode, KEY_DOCUMENT) : null;
    return [
        'Documento de teste encontrado. Só leitura, nada foi alterado.',
        '',
        `Instâncias: ${nodes.length}`,
        ...nodes.map((node, i) => `  ${ids[i]} | objetos: ${objectIds(node).map(id => id ?? '(sem ID)').join(', ')}`),
        `IDs originais presentes: ${[ID_A, ID_B].every(id => ids.includes(id)) ? 'sim' : 'NÃO'}`,
        `IDs repetidos: ${repeated.length ? repeated.join(', ') : 'nenhum'}`,
        `UUID igual ao inicial: ${stored === doc.persistentUuid ? 'sim' : 'NÃO'}`,
        `  inicial ${stored}`,
        `  atual   ${doc.persistentUuid}`,
    ];
}

function main() {
    const current = Document.current;
    const nodes = current ? managedNodes(current) : [];
    const lines = nodes.length ? runReadTests(current, nodes) : runWriteTests();
    const report = [`Affinity ${Application.version} (${Application.platformName})`, '', ...lines].join('\n');
    console.log(report);
    alert(report);
}

module.exports.main = main;
