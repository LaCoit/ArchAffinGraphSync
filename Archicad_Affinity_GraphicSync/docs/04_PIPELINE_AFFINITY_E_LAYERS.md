# 04 — Affinity, vetores e preservação da ordem gráfica

## 1. Objetivo

Evitar que a reimportação PDF altere a ordem de empilhamento (por exemplo, texto por baixo de trama) e preservar a edição local. A ordem de pintura original deve ser preservada; nunca reordenar por categoria sem autorização.

## 2. Representações

- **PDF ligado:** fallback de fidelidade visual; não oferece edição interna de cada primitiva. O utilizador coloca-o uma vez à mão; depois o motor substitui o ficheiro no mesmo caminho, o Affinity marca-o "Modified" no Resource Manager e o utilizador atualiza aí.
- **Nós nativos editáveis:** objetivo principal para primitivas suportadas. O Adapter cria curvas, texto e grupos a partir da cena JSON do motor; testar editabilidade, fontes, clipping, transparência e z-order.
- **Híbrido:** nós nativos para objetos suportados e PDF ligado para conteúdo complexo; avisar sobre limitações.

## 3. Estrutura no documento Affinity

Cada instância é uma camada com o nome do Layout, no topo da página. O utilizador pode mudar o nome, agrupar, mover a camada e pôr lá dentro objetos seus: a identidade está nas marcas dos nós (`specs/affinity-exchange.md`), nunca em nomes.

## 4. Duplicação ligada

Duplicar uma instância deve criar novo `destination_instance_id` e manter o mesmo `source_layout_guid`. A cópia recebe overrides independentes. Se o Affinity não permitir atribuir/persistir identidade de instância de forma fiável, a duplicação ligada não está validada e não pode ser declarada funcional.

## 5. Z-order

- Preservar sequência efetiva de pintura do PDF.
- Preservar grupos, clipping, transformações e estados gráficos sempre que extraíveis.
- Não mover texto para cima automaticamente.
- Qualquer opção de correção de ordem deve ser opt-in, mostrar preview e poder ser revertida.

## 6. Affinity SDK: gate de capacidade

Antes de implementar o adapter, provar individualmente:
1. detetar documento ativo;
2. importar/colocar recurso;
3. criar grupo;
4. atribuir e recuperar ID persistente;
5. duplicar instância e persistir relação com origem;
6. alterar z-order;
7. substituir conteúdo de grupo;
8. ler/alterar propriedade sem apagar overrides;
9. executar Undo/Redo e backup;
10. guardar e reabrir documento mantendo IDs.

### Resultados no Affinity 3.3.4.5118

TESTED em Linux/Wine, 23 e 24-12-2026; por repetir em Windows. Os comandos são de `DocumentCommand`.

| # | Operação | Resultado |
|---|---|---|
| 1 | Documento ativo | `Document.current`, `persistentUuid`, `path` |
| 2 | Colocar PDF/SVG ou religar recursos | Não existe na API |
| 2 | Criar curvas e texto | `AddChildNodesCommandBuilder`. `newNodes` vem pela ordem inversa: ler os filhos |
| 3 | Camada e grupo | Funciona |
| 4 | ID no nó | `createSetTagValueForKey`, `hasKey`, `getValueForKey` |
| 5 | Duplicar | A cópia, por script ou Ctrl+J, traz o ID do original |
| 6 | Ordem | `createMoveNodes`; o filho 0 é o do fundo |
| 7 | Atualizar | No mesmo nó: `createSetCurves`, `createSetText`, `createFormatText` |
| 8 | Alterações locais | Mover ou escalar só muda a transformação do nó, não a geometria |
| 9 | Anular | Cada comando é um passo; `history.position` permite repor tudo |
| 10 | Guardar e reabrir | IDs e UUID mantêm-se. Guardar Como mantém **o mesmo UUID** |

Particularidades que já causaram erros:
- `createSetText` numa seleção só com o nó **acrescenta** texto. Para substituir, a seleção tem de incluir o intervalo todo.
- `createSetText` dá ao texto novo a última formatação aplicada no Affinity, mesmo a de outro texto: guardar a do próprio e repô-la.
- Um texto artístico aceita várias linhas com `ParagraphLeadingType.ExactlyAbsolute`; a primeira linha de base não se move com a entrelinha.
- O padrão de tracejado mede-se em larguras de linha; a altura do texto, em píxeis do documento.
- Um script da Biblioteca corre de cima a baixo; `module.exports.main` não é chamado.
- Perguntar por um ficheiro fora das pastas autorizadas dá erro, não "não existe".

## 7. Preservação

- Modificar apenas IDs presentes no manifesto.
- Se instância/grupo não for encontrado, parar.
- Backup antes da escrita.
- Se conversão não suportar um objeto, manter fallback visual e emitir aviso.
- Nunca rasterizar tudo silenciosamente.
