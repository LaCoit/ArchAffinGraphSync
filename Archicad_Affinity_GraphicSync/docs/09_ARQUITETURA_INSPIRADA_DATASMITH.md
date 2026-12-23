# 09 — Arquitetura inspirada no Datasmith Direct Link

## 1. Princípios transferíveis

A documentação pública do Datasmith descreve hierarquia, referências, sincronização incremental, múltiplas ligações e overrides acompanhados durante reimportação. O Graphic Sync adapta estes princípios a uma cena 2D. Não copia código proprietário nem assume equivalência de APIs.

## 2. Estados separados

- Source Snapshot: estado publicado de cada Layout e objetos extraídos.
- Destination State: instâncias colocadas no Affinity.
- Override Ledger: alterações locais por instância, objeto e propriedade.

## 3. Relação de origem

Um Layout Archicad (`source_layout_guid`) pode ter N instâncias Affinity. Duplicar uma instância mantém a mesma origem e cria novo ID de destino. Layouts diferentes são origens diferentes. Ver `docs/10_MODELO_DE_DADOS_E_INSTANCIAS.md`.

## 4. Overrides e conflitos

Rastrear visibility, text, fill, stroke, transform, geometry, z-order, mask e outras propriedades; eliminações são tombstones (secção 5), não overrides. Se origem e destino alterarem a mesma propriedade desde a base, criar conflito; não escolher silenciosamente. Opções: Source, Local ou Duplicate as Independent, após preview.

## 5. Tombstones

Uma eliminação local é registada em `instances[].deleted_object_ids`, identificada por `destination_instance_id` e `source_object_id`. A sincronização não recria o objeto nessa instância até Restore explícito. Outras instâncias da mesma origem não são afetadas.

## 6. Identidade

Preferir IDs/metadados nativos. Em PDF, construir assinatura e matching persistente; não prometer GUID por primitiva. Matching ambíguo fica unresolved e exige intervenção.

## 7. Operações de produto

Synchronize, Reset Override, Restore Deleted, Keep Local, Resolve Conflict, Detach Instance e Duplicate Linked Instance. Cada ação deve ser suportada pelo SDK e ter teste de regressão antes de aparecer como funcionalidade.

## 8. Limites

O MVP sincroniza Layout completo. A sincronização individual de Drawing depende de prova de bounds/transformações na API. O Affinity scripting SDK tem limitações e está sujeito à versão; a implementação fica condicionada ao capability spike.
