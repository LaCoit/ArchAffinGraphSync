# 05 — Roadmap fase a fase

Cada fase termina com evidência, testes reproduzíveis e decisão. Não avançar por expectativa.

## Estado em 24-12-2026

| Fase | Estado |
|---|---|
| 0 Ambiente | Affinity 3.3.4.5118 e DevKit 30.3000 fixados. Falta carregar o Add-On num Archicad |
| 1 Publisher | Código escrito e compilado; **por testar no Archicad** |
| 2 Contrato e manifesto | Feito |
| 3 PDF e identidade | Feito com PDFs sintéticos; **falta um PDF real do Archicad** |
| 4 Capacidades do Affinity | Passou, em Wine |
| 5 e 6 Uma instância, cópias ligadas | Passou no Affinity real, em Wine |
| 7 Robustez | Parcial: cópias de segurança, recuperação, conflitos por linha de comandos |
| 8 Drawings | Por fazer |
| 9 Distribuição | Registo na Graphisoft e pacote para Windows feitos. Código com licença MIT. O programa é um único `.exe`, sem instalador |

## Fase 0 — Baseline e ambiente

Fixar build Archicad 30, versão Affinity/SDK, DevKit, sistema operativo, projeto PLN de teste e documento Affinity. Criar backup policy e testdata.  
**Aceitação:** exemplo oficial Add-On compila/carrega; script mínimo Affinity corre; versões registadas.

## Fase 1 — Publisher e identidade de Layout

Criar Publisher Set dedicado; enumerar itens; resolver `source_layout_guid` vs `publisher_item_guid`; publicar dois Layouts separados; alterar um e confirmar que só esse muda de hash normalizado.  
**Bloqueio:** se não for possível mapear com segurança item Publisher para Layout, usar Publisher Set por Layout como fallback e documentar.

## Fase 2 — Contrato e manifesto

Implementar schema `destination_documents[]`, `layouts[]`, `objects[]`, `instances[]`, `overrides[]`; SHA-256; validação; migração/versionamento.  
**Aceitação:** exemplo válido passa `tools/validate_manifest.py`; duplicação cria instância nova que referencia o mesmo Layout; instâncias não partilham overrides.

## Fase 3 — PDF parser e identidade de objetos

Provar enumeração/ordem de pintura, texto, paths, fills, clipping, transparência, fontes e imagens. Criar matching entre revisões; matching ambíguo fica unresolved.  
**Aceitação:** comparação visual contra PDF; nenhum objeto ambíguo é atualizado automaticamente.

## Fase 4 — Affinity capability spike (gate obrigatório)

**Executar logo após a Fase 0.** Não depende do Archicad nem do parser e pode invalidar a arquitetura; a numeração mantém-se para não quebrar referências. Script e instruções: `spikes/affinity/README.md`.

Testar documento ativo, criação de nós nativos, grupos, IDs persistentes em tags, duplicação, z-order, substituição, overrides, Undo/Redo, guardar/reabrir.  
**Aceitação:** prova de que IDs e relação de instância sobrevivem a guardar/fechar/reabrir. Se falhar, parar e rever arquitetura antes de escrever o adapter completo.

## Fase 5 — Reconciliação de uma instância

Um Layout → uma instância. Preview, backup, aplicação, verificação e rollback.  
**Aceitação:** alterações de origem atualizam conteúdo gerido e preservam camadas manuais.

## Fase 6 — Duplicação ligada e overrides independentes

Duplicar instância no Affinity; manter `source_layout_guid`; gerar novo `destination_instance_id`; editar estilo/visibilidade/texto numa cópia; sincronizar alteração de origem.  
**Aceitação:** ambas atualizam geometria de origem; overrides permanecem independentes; tombstone numa não afeta a outra.

## Fase 7 — Robustez e UX

Relatório de alterações/conflitos, recuperação após crash, logs, documentos grandes, paths portáveis, reinstalação e compatibilidade.  
**Aceitação:** testes de regressão e recuperação.

## Fase 8 — Drawings individuais (opcional/post-MVP)

Investigar GUID, bounds, escala, rotação, clipping e exportação por Drawing. Só implementar se API e precisão forem comprovadas.

## Fase 9 — Distribuição

Instalador, assinatura, licenças de dependências, matriz de versões e documentação. Confirmar requisitos Graphisoft para distribuição.

## Ordem de prioridade

Não começar por sincronização por Drawing nem por UI sofisticada. Primeiro provar: capability spike Affinity (Fase 4) → Publisher → PDF por Layout → manifesto → parser → uma instância Affinity → duplicação ligada.
