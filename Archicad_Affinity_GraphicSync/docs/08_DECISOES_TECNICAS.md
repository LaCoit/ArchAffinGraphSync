# 08 — Registo de decisões técnicas (ADR)

## ADR-001 — Projeto independente
**Estado:** aceite. Projeto autónomo, sem misturar plugins anteriores.

## ADR-002 — Fonte de verdade
**Estado:** aceite. Archicad controla conteúdo técnico; Affinity controla pós-produção/overrides.

## ADR-003 — Acionamento
**Estado:** aceite para MVP. Sync manual e explícito.

## ADR-004 — Unidade MVP
**Estado:** corrigido e aceite. Um Layout Archicad por origem; sincronização inicial por Layout completo. Drawings individuais são pós-MVP.

## ADR-005 — Publisher
**Estado:** hipótese forte, requer spike. Usar Publisher API; resolver separadamente GUID do Layout e GUID do item Publisher.

## ADR-006 — Formato de origem
**Estado:** PDF como primeira via de publicação; DWG/DXF pode ser avaliado, sem assumir equivalência.

## ADR-007 — Vetorização
**Estado:** hipótese. PDFium → SVG para subset suportado; PDF ligado/híbrido como fallback. Fidelidade deve ser medida.

## ADR-008 — Affinity SDK
**Estado:** gate de capacidade obrigatório. Não assumir IDs persistentes, manipulação completa de grupos, z-order, background ou plugin nativo.

## ADR-009 — Preservação
**Estado:** inegociável. Só modificar conteúdo identificado como gerido; backup e preview obrigatórios.

## ADR-010 — Modos
**Estado:** objetivo do produto. Prancha completa no MVP; desenhos individuais posteriores.

## ADR-011 — Reconciliação inspirada no Datasmith
**Estado:** aceite como direção. Source Snapshot, Destination State, Override Ledger, tombstones, conflitos explícitos e reset/restore.

## ADR-012 — Layout → múltiplas instâncias ligadas
**Estado:** aceite; substitui qualquer interpretação anterior incompleta. Cada instância Affinity referencia `source_layout_guid`; duplicar gera novo `destination_instance_id`, preservando origem e criando overrides independentes. Layouts distintos no Archicad são fontes distintas.

## ADR-013 — Identidade de objetos
**Estado:** hipótese a validar. `source_object_id` é scoped por Layout. PDF não garante ID nativo por primitiva; matching ambíguo bloqueia atualização automática.
