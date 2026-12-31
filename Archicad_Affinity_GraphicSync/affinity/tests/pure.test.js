'use strict';
// node --test affinity/tests/pure.test.js — só o cálculo; o resto precisa do Affinity (run_in_affinity.py).

const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const test = require('node:test');

const source = readFileSync(join(__dirname, '..', 'graphicsync.js'), 'utf8');
const loaded = { exports: {} };
new Function('module', 'require', 'GRAPHICSYNC_TEST', source)(loaded, () => ({}), true);
const { changedProperties, describePlan, familyCandidates, fontTraits, hash, hubFolder, multiply, orderMoves, same, commonShift, invert, orderSteps, sheetNames } = loaded.exports;

test('multiplicar matrizes aplica primeiro a da direita', () => {
    assert.deepEqual(multiply([1, 0, 10, 0, 1, 5], [2, 0, 0, 0, 2, 0]), [2, 0, 10, 0, 2, 5]);
    assert.deepEqual(multiply([2, 0, 0, 0, 2, 0], [1, 0, 10, 0, 1, 5]), [2, 0, 20, 0, 2, 10]);
});

test('ruído numérico de guardar e reabrir não é alteração', () => {
    const applied = { transform: [1, 0, 625.0039370078, 0, 1, 1771.98425], fill: [0, 0, 0, 255], text: 'Sala' };
    assert.deepEqual(changedProperties(applied, { ...applied, transform: [1, 0, 625.0039372, 0, 1, 1771.98426] }), {});
    assert.deepEqual(changedProperties(applied, { ...applied, fill: null }), { fill: null });
    assert.deepEqual(changedProperties(applied, { ...applied, transform: [1, 0, 625.1, 0, 1, 1771.98425] }),
        { transform: [1, 0, 625.1, 0, 1, 1771.98425] });
    assert.equal(same([1, 2], [1, 2, 3]), false);
    assert.equal(same(null, {}), false);
});

test('pasta de trabalho, com pastas antigas autorizadas', () => {
    const hub = 'C:\\Users\\Ana\\GraphicSync', old = 'D:\\Obras\\Casa\\GraphicSync';
    const holding = place => folder => folder === place;
    assert.equal(hubFolder('C:\\Users\\Ana\\OneDrive\\Desktop', [old, `${hub}\\`], holding(hub)), hub);
    assert.equal(hubFolder('C:\\Users\\Ana\\Desktop', [old], () => false), hub); // por autorizar: é esta que se pede
    assert.equal(hubFolder('D:\\Desktop', [old, `${hub}\\`], holding(hub)), hub);
    assert.equal(hubFolder('', [], () => false), null);
});

test('tipos de letra do PDF', () => {
    assert.deepEqual(fontTraits('Arial-BoldItalicMT'), { weight: 700, italic: true });
    assert.deepEqual(fontTraits('Calibri,Bold'), { weight: 700, italic: false });
    assert.deepEqual(fontTraits('OpenSans-SemiBold'), { weight: 600, italic: false });
    assert.deepEqual(fontTraits('BoldFamily-Regular'), { weight: 400, italic: false });
    assert.deepEqual(familyCandidates('ArialMT', 'Arial'), ['Arial', 'ArialMT']);
    assert.ok(familyCandidates('TimesNewRomanPSMT').includes('TimesNewRoman'));
});

test('hash estável e sensível', () => {
    assert.equal(hash('abc'), hash('abc'));
    assert.notEqual(hash('abc'), hash('abd'));
});

function applyMoves(list, moves) {
    const result = [...list];
    for (const [id, neighbour, isBefore] of moves) {
        result.splice(result.indexOf(id), 1);
        result.splice(result.indexOf(neighbour) + (isBefore ? 0 : 1), 0, id);
    }
    return result;
}

test('reordenar: ordem certa com o mínimo de movimentos', () => {
    assert.deepEqual(orderMoves(['a', 'b', 'c'], ['a', 'b', 'c']), []);
    assert.equal(orderMoves(['a', 'b', 'c', 'd'], ['d', 'a', 'b', 'c']).length, 1);
    assert.equal(orderMoves(['a', 'b', 'c', 'd'], ['b', 'c', 'd', 'a']).length, 1);
    let seed = 7;
    const random = n => (seed = seed * 48271 % 2147483647) % n;
    for (let round = 0; round < 500; round++) {
        const current = Array.from({ length: 1 + random(12) }, (_, i) => `n${i}`);
        const wanted = current.filter(() => random(5) > 0);
        for (let i = wanted.length - 1; i > 0; i--) {
            const j = random(i + 1);
            [wanted[i], wanted[j]] = [wanted[j], wanted[i]];
        }
        const result = applyMoves(current, orderMoves(current, wanted));
        assert.deepEqual(result.filter(id => wanted.includes(id)), wanted);
        assert.equal(result.length, current.length);
    }
});

test('reordenar milhares é imediato', () => {
    const ids = Array.from({ length: 20000 }, (_, i) => i);
    const start = Date.now();
    assert.equal(orderMoves(ids, [...ids.slice(1), 0]).length, 1);
    assert.ok(Date.now() - start < 2000);
});

test('resumo mostra conflitos e avisos, sem encher o ecrã', () => {
    const conflicts = Array.from({ length: 12 }, (_, i) => ({ instance_name: 'Planta', property: 'fill', object_id: `o${i}` }));
    const lines = describePlan({ instances: [{ name: 'Planta', operations: [{ op: 'update' }], order: null }], conflicts, warnings: ['x'] });
    assert.equal(lines[0], 'Planta: 0 novos, 1 alterados, 0 apagados');
    assert.ok(lines.includes('… e mais 2'));
    assert.ok(lines.includes('• x'));
});

test('com vários projetos, a lista diz de qual é cada folha', () => {
    const casa = { project: 'C:\\Users\\X\\GraphicSync\\Casa', id: 'A.01', name: 'Planta' };
    assert.deepEqual(sheetNames([casa]), ['A.01 Planta']);
    assert.deepEqual(sheetNames([casa, { ...casa, project: 'C:\\Users\\X\\GraphicSync\\Loja', id: '' }]), ['Casa: A.01 Planta', 'Loja: Planta']);
});

test('só os projetos abertos no Archicad', () => {
    const card = name => ({ guid: name, name });
    const data = { filtered: true, waiting: ['Nova'], projects: [
        { folder: 'C:\\G\\Casa', name: 'Casa', current: true, layouts: [card('a'), card('b')] },
        { folder: 'C:\\G\\Escola', current: false, layouts: [card('c')] },
        { folder: 'C:\\G\\Vazio', current: true, layouts: [] }] };
    const { all, open, waiting, filtered } = loaded.exports.projectChoices(data);
    assert.deepEqual([all.map(p => p.name), open.map(p => p.name), waiting, filtered], [['Casa', 'Escola'], ['Casa'], ['Nova'], true]);
    assert.equal(open[0].sheets[1].project, 'C:\\G\\Casa');
});

test('folha movida pelos objetos, e não objetos movidos um a um', () => {
    const still = [1, 0, 0, 0, 1, 0], text = [1, 0, 300, 0, 1, 80], shift = [2, 0, 40, 0, 2, -7];
    assert.ok(same(multiply(shift, invert(shift)), still));
    const all = [still, text, still, text].map(applied => [applied, multiply(shift, applied)]);
    assert.ok(same(commonShift(all), shift));
    assert.equal(commonShift([]), null);
    assert.equal(commonShift(all.slice(0, 2)), null); // dois objetos não são uma folha
    assert.equal(commonShift([...all, [still, still]]), null); // um em cada cinco ficou no sítio
    assert.equal(commonShift(all.map(([applied]) => [applied, applied])), null);
});

test('reordenar move o grupo de uma vista inteiro', () => {
    const group = id => ({ a: 'A', b: 'A', c: 'B', d: 'B' })[id];
    assert.deepEqual(orderSteps(['x', 'a', 'b', 'c', 'd'], ['c', 'd', 'b', 'a', 'x', 'novo'], group),
        [[['x', 'A', 'B'], ['B', 'A', 'x']], [['a', 'b'], ['b', 'a']], [['c', 'd'], ['c', 'd']]]);
    assert.deepEqual(orderSteps(['a', 'b'], ['b', 'a'], () => undefined), [[['a', 'b'], ['b', 'a']]]);
});

// O pacote é exportado à mão pelo Affinity (README.md): sem isto, ficava para trás quando o script muda.
const { zstdDecompressSync } = require('node:zlib');
test('GraphicSync.afscript tem o carregador atual e só pede acesso a ficheiros', { skip: !zstdDecompressSync && 'precisa de Node 22.15' }, () => {
    const loader = readFileSync(join(__dirname, '..', 'loader.js'), 'utf8');
    const file = readFileSync(join(__dirname, '..', 'GraphicSync.afscript'));
    const start = file.indexOf(Buffer.from('28b52ffd', 'hex')), end = file.indexOf(Buffer.from('ffffffff2346', 'hex'), start);
    const content = zstdDecompressSync(file.subarray(start, end));
    assert.ok(content.includes(JSON.stringify(loader.replace(/\r\n/g, '\n'))), 'exporte de novo o script no Affinity');
    const permissions = content.lastIndexOf('mreP');
    assert.equal(content.readUInt32LE(permissions + 4), 1, 'permissões além dos ficheiros');
});
