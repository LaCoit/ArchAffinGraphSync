# Changelog

## 0.1 — 23-12-2026
- Dossier inicial do Graphic Sync.

## 0.2 — 23-12-2026
- Adicionada arquitetura de reconciliação 2D inspirada nos princípios públicos Datasmith.
- Introduzidos snapshots, overrides, tombstones e instâncias duplicadas.

## 0.3 — 23-12-2026
- Corrigida a relação de dados: `source_layout_guid` é a origem; `destination_instance_id` é cada utilização no Affinity.
- Uma duplicação Affinity mantém a mesma origem e recebe overrides independentes.
- Clarificado que cada tipo de planta que necessita de origem independente deve ser um Layout próprio no Archicad.
- Corrigido o manifesto: substituída a estrutura ambígua `resources` + `instances.source_object_id` por `layouts`, `objects`, `instances` e `overrides`.
- Corrigido o contrato Add-On→Engine para distinguir GUID do Layout e GUID do item Publisher.
- Limitado o MVP à sincronização por Layout; Drawings individuais passam a fase posterior.
- Adicionado capability spike obrigatório para provar IDs persistentes, duplicação, z-order, substituição e preservação de overrides no Affinity SDK.
- Atualizados roadmap, testes, decisões e instruções do agente.
