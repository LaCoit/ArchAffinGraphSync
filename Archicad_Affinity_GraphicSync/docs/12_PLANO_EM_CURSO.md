# Plano em curso

Ponto de retoma. Atualizar no fim de cada passo, com commit e push. Ramo: `exe`.

Pedido (27-12-2026): menos ficheiros e menos passos. Ordem aprovada pelo utilizador.

| Fase | O quê | Estado |
|---|---|---|
| 0 | Testar no Affinity se um script pequeno pode carregar o código atual da pasta `<utilizador>/GraphicSync` (acaba com apagar e importar de novo) | feito: `require(caminho)` funciona e não guarda cache; `eval` e `Function` são bloqueados (TESTED, Affinity 3.3.4 em Wine) |
| 1 | `GraphicSync.exe` único, sem instalador, com o script e o Add-On dentro; botões para guardar o script e instalar o Add-On | feito na 0.10.0 (instalar pelo botão só foi testado com um Archicad simulado) |
| 2 | Painel no Archicad: escolher qualquer Publisher Set existente (o nome fixo travou o utilizador no primeiro uso) e as folhas, com caixas de seleção; ligar o motor se estiver fechado; explicar que um `.pla` tem de ser guardado como `.pln` | feito na 0.10.0 e testado no Archicad 30 em Wine |
| 3 | Atualizações a partir das Releases do GitHub, só quando o utilizador aceita | escrita (`update.py`); falta CI verde e publicar a Release `v0.11.0` |
| 4 | Estrutura de pastas por projeto (PDF, Affinity...), sem misturar projetos; é o utilizador que guarda o `.af` na pasta Affinity. Resolver também a autorização por projeto no Affinity: o Add-On escreve ao lado do `.pln`, e cada projeto pede uma pasta nova | escrita (tudo em `<utilizador>/GraphicSync`); falta testar no Archicad |

Testes do utilizador por fazer: `13_TESTES_POR_FAZER.md`.

Enviar um pacote ao utilizador no fim de cada fase.

## Notas
- 0.9.0 funcionou no Windows do utilizador (teste curto). O Add-On também abre lá; recusou um `.pla`.
