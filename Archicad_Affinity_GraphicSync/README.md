# Archicad–Affinity Graphic Sync

**Versão:** 0.15.0 — motor, script do Affinity e Add-On escritos  
**Data:** 24-12-2026  
**Alvo inicial:** Windows 11 · Archicad 30 · Affinity (app unificada, com scripting; testado no 3.3.4.5118). O Affinity Designer 2 não é o alvo: a documentação de scripting descreve a app nova.

## Objetivo

Criar um sistema de sincronização 2D inspirado nos princípios públicos do Datasmith Direct Link: identidade estável, hierarquia, comparação de revisões, atualização seletiva e preservação de overrides locais.

O Archicad é a fonte do conteúdo técnico. O Affinity é o destino de composição e pós-produção. O sistema só atualiza objetos/grupos que consegue identificar com segurança.

## Regra de origem confirmada

Cada tipo/versão de planta que o utilizador pretende gerir separadamente terá o seu próprio **Layout no Archicad**. Cada Layout é uma origem distinta. Se o utilizador duplicar no Affinity uma instância de um Layout, a duplicação continua ligada ao mesmo Layout de origem, mas recebe um `destination_instance_id` e overrides independentes.

Exemplo: `Layout — Planta Técnica` e `Layout — Planta Humanizada` são duas origens diferentes se forem dois Layouts diferentes no Archicad. Se `Layout — Planta Técnica` for duplicado no Affinity, ambas as cópias continuam ligadas a esse mesmo Layout técnico.

## Decisões para o MVP

- Unidade de sincronização inicial: **Layout completo**.
- Um PDF por Layout através do Publisher, em staging.
- O motor cria um manifesto e calcula diferenças.
- Vetor editável é o objetivo principal; PDF ligado/híbrido é fallback quando a conversão não for fiável, com colocação inicial manual (o SDK 3.3.4 não expõe colocação de PDF/SVG).
- Sincronização manual e explícita; não prometer background/live sync.
- Duplicação no Affinity cria uma nova instância ligada, não uma cópia sem identidade.
- Objetos individuais dentro do Layout são identificados e reconciliados quando possível, mas sincronização seletiva por Drawing só entra numa fase posterior.

## Estado de maturidade

| Parte | Estado |
|---|---|
| Motor (`engine/`) | Funciona; testado em Windows e Linux, e com PDFs reais do Archicad 30 |
| Script do Affinity (`affinity/`) | Funciona no Affinity 3.3.4 real, em Linux/Wine, com uma planta A3 real; por testar em Windows |
| Add-On (`addon/`) | Registado na Graphisoft. Publicou 22 Layouts no Archicad 30 com licença educacional (Linux/Wine), e o motor leu-os todos; por testar em Windows |

Ainda não foi usado num projeto real. Começar com cópias.

Fotografias, logótipos e gradientes entram como imagem. Só os modos de fusão ficam no PDF; o motor avisa quantos são.

## Começar

0. Experimentar em Windows, passo a passo: `docs/11_TESTAR_NO_WINDOWS.md`.
1. Motor: `engine/README.md`. Script: `affinity/README.md`. Add-On: `addon/README.md`.
2. Sem o Add-On já se pode usar: publicar cada Layout num PDF de uma página e adicioná-lo na janela do Graphic Sync, que depois o vigia.

## Ordem de leitura

1. `AGENT_GUIDE.md`
2. `docs/01_VISAO_E_REQUISITOS.md`
3. `docs/02_ARQUITETURA_TECNICA.md`
4. `docs/03_PIPELINE_ARCHICAD.md`
5. `docs/04_PIPELINE_AFFINITY_E_LAYERS.md`
6. `docs/09_ARQUITETURA_INSPIRADA_DATASMITH.md`
7. `docs/10_MODELO_DE_DADOS_E_INSTANCIAS.md`
8. `docs/05_ROADMAP_FASE_A_FASE.md`
9. `specs/manifest.schema.json` e `specs/job-contract.md`

## Estrutura

- `docs/`: requisitos, arquitetura, pipelines, roadmap, testes e decisões.
- `engine/`: motor e linha de comandos.
- `affinity/`: script do Affinity e testes no Affinity real.
- `addon/`: Add-On do Archicad 30, compilado no GitHub Actions.
- `spikes/affinity/`: script de teste das capacidades do Affinity e instruções.
- `research/`: fontes e perguntas abertas.
- `specs/`: contratos de dados (`job-contract.md`, `affinity-exchange.md`) e schema JSON.
- `tools/validate_manifest.py`: valida um manifesto (schema + regras entre entidades).
- `AGENT_GUIDE.md`: instruções de controlo do agente/programador.
- `CHANGELOG.md`: histórico do dossier.

## Regra de segurança

Nunca substituir conteúdo manual nem aplicar uma correspondência ambígua. Antes de qualquer escrita no documento Affinity, criar backup, apresentar o plano de alterações e confirmar que os IDs geridos existem. Em caso de dúvida, parar sem modificar o documento.
