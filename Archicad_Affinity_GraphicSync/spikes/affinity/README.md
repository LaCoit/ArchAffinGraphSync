# Teste de capacidades do Affinity (Fase 4)

Responde à pergunta que decide a arquitetura: os IDs do Graphic Sync sobrevivem a guardar, reabrir e duplicar? **Sim.**

**Estado:** TESTED no Affinity 3.3.4.5118 em Linux/Wine, em 23 e 24-12-2026. Falta repetir em Windows.

| Passo | Resultado |
|---|---|
| A. Criar documento, camadas, curvas, texto, IDs, ordem, substituir, anular/refazer | 9 de 9 |
| B. Guardar, fechar, reabrir | UUID e IDs mantêm-se |
| C. Duplicar com Ctrl+J | A cópia traz o ID do original |
| D. Copiar e colar pelo teclado | Sem resultado: não chegou a colar em Wine |
| E. Guardar Como | O UUID do documento é **o mesmo** |

## Repetir em Windows

Colar `graphicsync-spike.js` no Editor de scripts e executar. O script cria um documento novo e trabalha apenas nele. Depois guardar, fechar, reabrir e executar outra vez: com o documento de teste ativo, só lê. O teste completo do produto é `affinity/tests/run_in_affinity.py`.
