# Teste de capacidades do Affinity (Fase 4)

Responde à pergunta que decide a arquitetura: os IDs do Graphic Sync sobrevivem a guardar, reabrir e duplicar?

**Estado:** testado só num simulador simples do SDK. Falta correr no Affinity real.

O script cria um documento novo e trabalha apenas nele. Não usa ficheiros, rede nem IA, por isso não precisa dessas permissões.

## Preparar

1. Confirmar a versão: a app tem de se chamar **Affinity** e ter **Window > Scripting**. Se esse menu não existir (por exemplo, no Designer 2), parar aqui.
2. Em Settings, secção Scripting, ativar **Enable Affinity Scripting**.
3. Em Window > Scripting, abrir o painel **Script Editor**, criar um script vazio e colar todo o conteúdo de `graphicsync-spike.js`.

## Correr

| Passo | O que fazer | O que interessa no relatório |
|---|---|---|
| A | Correr o script | Linhas 1 a 9 com `OK` |
| B | Guardar o documento novo, fechar, reabrir e correr | "IDs originais presentes: sim" |
| C | Selecionar a layer "GS TESTE A", duplicar com Ctrl+J e correr | "IDs repetidos": se aparece `SPIKE-INST-A`, a cópia manual leva o ID |
| D | Apagar essa cópia, duplicar com Ctrl+C / Ctrl+V e correr | O mesmo que em C |
| E | Guardar Como, com outro nome, e correr | "UUID igual ao inicial" |

Nos passos B a E o documento de teste tem de estar ativo; o script só lê. Se criar outro documento em vez de ler, os IDs perderam-se: isso é também um resultado.

Guardar uma captura ou o texto de cada relatório e registar em `docs/07_DIARIO_DE_INVESTIGACAO.md`, com a versão do Affinity indicada na primeira linha.

## Decisão

- **A e B passam:** avançar com IDs em tags e nós nativos.
- **B falha:** a sincronização de instâncias fica bloqueada até haver outra forma de identidade (`docs/02`, secção 5).
- **C ou D mostram ID repetido:** esperado; aplica-se a regra de `docs/10`, secção 10.
- **C ou D sem ID na cópia:** a cópia aparece como conteúdo não gerido; rever essa regra.
