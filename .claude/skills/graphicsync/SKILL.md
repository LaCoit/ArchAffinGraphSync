---
name: graphicsync
description: Consultar e gerir a sincronização de Layouts do Archicad para o Affinity com o comando graphicsync. Usar quando o utilizador perguntar o que mudou numa planta ou prancha, o que falta sincronizar, que conflitos há entre o Archicad e o Affinity, ou pedir para comparar dois PDFs do mesmo Layout, importar um PDF, resolver um conflito ou repor um objeto.
---

# Graphic Sync

O motor compara PDFs de Layouts do Archicad e diz ao Affinity o que atualizar. Este comando lê o estado e regista decisões; **nunca altera o documento Affinity**. Quem aplica é o utilizador, no Affinity, com o script Graphic Sync.

## Correr

A partir de `Archicad_Affinity_GraphicSync/engine`: `python -m graphicsync.cli COMANDO --json` (ou `graphicsync COMANDO --json`, se estiver instalado). Precisa de `pypdfium2` e `pikepdf`.

`PROJETO` é a pasta `GraphicSync` ao lado do `.pln`, a que tem o `graphicsync.manifest.json`. Se não a souberes, pergunta.

## Só leem

| Pergunta | Comando |
|---|---|
| Que Layouts há? O que está por atualizar? Há conflitos? | `status PROJETO --json` |
| O que mudou desde a última sincronização? | `changes PROJETO --images PASTA --json` |
| Que diferenças há entre dois PDFs? | `compare ANTIGO.pdf NOVO.pdf --image dif.png --json` |

Para explicar o que mudou, pede a imagem e olha para ela: verde `+` novo, laranja `~` alterado, vermelho `-` apagado, roxo `!` conflito. Mostra-a também ao utilizador.

Resposta de `changes` (por instância) e de `compare`:

- `counts`: `new`, `changed`, `removed`, `conflict`.
- `objects`: até 200, textos primeiro. `text` e `previous_text` nos textos; `properties` diz o que mudou; `bounds_mm` é a posição na folha (esquerda, topo, direita, fundo).
- `not_listed`: quantos ficaram de fora da lista.

`changes` usa o que o motor registou na última sincronização. O que o utilizador fez no Affinity depois disso só se conhece na sincronização seguinte.

## Alteram o estado do projeto: só a pedido do utilizador

| Comando | Efeito |
|---|---|
| `import PROJETO planta.pdf --name NOME` | Regista um PDF como versão atual do Layout `NOME`. Outro nome cria outro Layout |
| `resolve PROJETO INSTÂNCIA OBJETO --keep local` ou `source` | Num conflito, fica a versão do Affinity ou a do Archicad |
| `reset PROJETO INSTÂNCIA OBJETO [--property P]` | Desfaz a alteração local na próxima sincronização |
| `restore PROJETO INSTÂNCIA OBJETO` | Traz de volta um objeto apagado no Affinity |
| `detach PROJETO INSTÂNCIA` | Deixa de atualizar essa instância |
| `accept-ambiguous PROJETO LAYOUT` | Aceita o PDF atual onde não se sabe que objeto é qual |
| `rollback PROJETO` | Repõe o manifesto anterior |

Num conflito, mostra as duas versões e pergunta qual fica; não escolhas por ele.

## Erros

Com `--json`, um erro sai como `{"error": {"code", "message"}}` e código de saída 2. `project_busy`: outro comando está a usar o projeto; esperar e repetir. Nunca editar o manifesto à mão.

Não correr `run` (é o serviço que fica à espera do Affinity), a não ser que o utilizador peça.
