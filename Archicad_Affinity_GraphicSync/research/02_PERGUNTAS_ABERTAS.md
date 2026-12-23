# 02 — Perguntas abertas e riscos

## Archicad / Publisher
1. ~~Quais os campos exatos de `API_PublishPars` no DevKit 30?~~ Respondida: `guid` e `path`.
2. Como enumerar Publisher links e resolver cada um para `source_layout_guid`?
3. `selectedLinks` seleciona layouts de forma determinística? Qual GUID usa?
4. Como publicar sem diálogo e como tratar erros/overwrite?
5. Que metadados de Layout/Drawing estão realmente expostos? Parcial: `API_LayoutInfo` dá dimensões e margens em mm; faltam bounds e recorte dos Drawings.
6. Que normalização do PDF dá o mesmo hash em duas publicações sem alterações?

## PDF / identidade
1. A ordem de enumeração PDFium corresponde à ordem de pintura?
2. Como tratar Form XObjects, clipping, transparência e blend modes?
3. Como manter fontes e subset fonts?
4. Qual matching de objetos é robusto a deslocação/edição/repetição?
5. Como detetar ambiguidade e preservar mapping entre revisões?

## Affinity SDK — bloqueadores
Declarado no SDK 3.3.4 não significa testado; ver tabela em `docs/04`, secção 6.

1. O SDK pode importar/colocar recursos num documento existente? Não foi encontrado comando para PDF/SVG; nós nativos sim.
2. Pode criar grupos e definir/ler IDs persistentes? Declarado (tags); testar.
3. Pode duplicar um grupo e guardar a nova instância ligada ao mesmo Layout?
4. Pode controlar z-order e substituir objetos sem destruir overrides?
5. IDs e metadata sobrevivem a guardar, fechar e reabrir?
6. É possível backup, save e undo/redo por operação? Declarado; testar.
   - A duplicação manual copia as tags?
7. Que operações estão disponíveis na versão exata do SDK instalada?

## Riscos de arquitetura
- A API Publisher pode não expor mapeamento estável item→Layout.
- PDF não fornece GUID nativo por cada objeto gráfico.
- O SDK Affinity pode não permitir a gestão de objetos necessária; capability spike obrigatório.
- Atualizar linked resource não equivale a editar primitivas internas.
- A conversão PDF → nós nativos pode perder características PDF.
- O modo Drawing individual pode não ser viável via API.
