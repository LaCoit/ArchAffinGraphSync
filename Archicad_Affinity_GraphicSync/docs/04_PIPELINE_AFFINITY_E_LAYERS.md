# 04 — Affinity, vetores e preservação da ordem gráfica

## 1. Objetivo

Evitar que a reimportação PDF altere a ordem de empilhamento (por exemplo, texto por baixo de trama) e preservar a edição local. A ordem de pintura original deve ser preservada; nunca reordenar por categoria sem autorização.

## 2. Representações

- **PDF ligado:** fallback de fidelidade visual; não oferece edição interna de cada primitiva. O utilizador coloca-o uma vez à mão; depois o motor substitui o ficheiro no mesmo caminho, o Affinity marca-o "Modified" no Resource Manager e o utilizador atualiza aí.
- **Nós nativos editáveis:** objetivo principal para primitivas suportadas. O Adapter cria curvas, texto e grupos a partir da cena JSON do motor; testar editabilidade, fontes, clipping, transparência e z-order.
- **Híbrido:** nós nativos para objetos suportados e PDF ligado para conteúdo complexo; avisar sobre limitações.

## 3. Estrutura no documento Affinity

Convenção sugerida por instância:

```text
GS — LAYOUT — <source_layout_guid>
  GS — INSTANCE — <destination_instance_id>
    [conteúdo sincronizado]
USER — POST-PRODUCTION
USER — VEGETATION
USER — PEOPLE
USER — DIAGRAMS
USER — GRAPHICS
```

O grupo Layout pode conter várias instâncias. Cada instância é gerida separadamente. A estrutura é uma proposta lógica e depende de o SDK permitir criar, identificar e atualizar esses grupos.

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

### O que o SDK 3.3.4 declara

Fonte: `affinity.d.ts` e JSLib oficiais, lidos em 23-12-2026. É FACT que está declarado; nada foi TESTED.

| # | Operação | API declarada |
|---|---|---|
| 1 | Documento ativo | `Document.current`, `persistentUuid`, `sessionUuid` |
| 2 | Colocar PDF/SVG | **Não encontrada.** `Document.load(path)` só abre um documento |
| 2 | Criar nós | `AddChildNodesCommandBuilder`, `PolyCurveNodeDefinition`, `ArtText`/`FrameTextNodeDefinition`, `ImageNodeDefinition` |
| 3 | Criar grupo | Layer: `ContainerNodeDefinition.create`. Grupo: `DocumentCommand.createGroupNodes` sobre nós já existentes |
| 4 | ID no nó | `createSetTagValueForKeyCommand` (API de baixo nível `affinity:dom`) e `TagInterface.getValueForKey` |
| 5 | Duplicar | `Node.duplicate()` |
| 6 | Z-order | `DocumentCommand.createMoveNodes` (`Before`/`After`/`Inside`) |
| 7 | Substituir conteúdo | `DocumentCommand.createDeleteSelection` + criação de nós, num `CompoundCommandBuilder` |
| 8 | Propriedades | `createSetText`, `createSetBrushFill`, `createSetVisibility`, `createTransform` |
| 9 | Undo e backup | `undo()`, `redo()`, `saveAs()`, API de ficheiros `fs` |
| 10 | Persistência dos IDs após reabrir | Não documentada; só um teste responde |
| – | Religar/atualizar recurso ligado | **Não encontrada** |

Candidato a ID persistente: tag personalizada com chave própria (ex.: `graphicsync.instance_id`) em vez do nome da layer, que o utilizador pode mudar.

O acesso a ficheiros e o scripting dependem de permissões que o utilizador ativa no Affinity.

Se qualquer operação essencial não estiver exposta, documentar o bloqueio e rever a experiência. Não assumir que o SDK beta é equivalente a uma API de plugin nativa ou a automação em background.

## 7. Preservação

- Modificar apenas IDs presentes no manifesto.
- Se instância/grupo não for encontrado, parar.
- Backup antes da escrita.
- Se conversão não suportar um objeto, manter fallback visual e emitir aviso.
- Nunca rasterizar tudo silenciosamente.
