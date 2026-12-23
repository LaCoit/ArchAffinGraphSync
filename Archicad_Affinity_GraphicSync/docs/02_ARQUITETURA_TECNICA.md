# 02 — Arquitetura técnica proposta

## 1. Componentes

1. **Archicad Add-On (C++ / API DevKit 30):** UI, seleção de Layouts, resolução dos GUIDs e chamada ao Publisher.
2. **Graphic Sync Engine (processo externo):** staging, hashes, parser, manifesto, diff, backups, logs e conflitos.
3. **Affinity Adapter (JavaScript SDK):** operações dentro do documento Affinity, apenas dentro do conjunto comprovado pelo SDK da versão instalada.

Não assumir que o Adapter pode instalar um painel, observar eventos permanentemente, criar um plugin nativo ou alterar qualquer estrutura interna. O scripting Affinity é uma integração condicionada por capacidades reais e testes.

## 2. Fluxo de alto nível

```mermaid
flowchart TD
 A[Archicad 30] --> B[Add-On C++]
 B --> C[Selecionar Layouts]
 C --> D[Publisher Set]
 D --> E[PDF por Layout em staging]
 E --> F[Graphic Sync Engine]
 F --> G[Parser e normalizador]
 G --> H[Snapshot + hashes + objetos]
 H --> I[Diff por Layout e objeto]
 I --> J[Preview e confirmação]
 J --> K[Affinity Adapter]
 K --> L[Atualizar instâncias ligadas]
 L --> M[Preservar overrides e conteúdo manual]
```

## 3. Stack para prova de conceito

- Add-On: C++, DevKit 30, CMake, Visual Studio 2022/MSVC v143, conforme exemplos oficiais do DevKit.
- Engine: escolher C++ ou Rust após o spike de parser; não manter duas implementações.
- PDF: PDFium como primeira experiência, não como garantia de extração perfeita. Testar ordem de pintura, texto, clipping, transparência, patterns, imagens e Form XObjects.
- Formato intermédio: cena JSON (paths, texto, fills, traços, grupos, ordem) que o Adapter lê e recria como nós Affinity nativos. O SDK 3.3.4 não tem comando para colocar SVG/PDF num documento aberto; SVG serve só para diagnóstico ou importação manual.
- Affinity: JavaScript SDK oficial, com versão exata fixada na Fase 0. As operações declaradas no SDK estão em `docs/04`, secção 6; declaração não é teste, por isso continuam condicionadas ao spike.

## 4. Modelo de estado

Manter separados:
- **Source Snapshot:** último estado aceite de cada Layout e objetos extraídos.
- **Destination State:** instâncias e objetos presentes no documento Affinity.
- **Override Ledger:** alterações locais por instância/objeto/propriedade.

A relação principal é `Source Layout → N Destination Instances`. O esquema normativo está em `specs/manifest.schema.json`; a explicação está em `docs/10_MODELO_DE_DADOS_E_INSTANCIAS.md`.

## 5. Identidade

- Layout: GUID estável do Layout, resolvido pela API.
- Item Publisher: GUID do link/item Publisher; não presumir igualdade com o GUID do Layout.
- Objeto gráfico: preferir metadados nativos; em PDF usar assinatura e matching entre revisões, reconhecendo que não existe GUID nativo garantido por primitiva.
- Instância Affinity: ID próprio persistido no destino se o SDK permitir. Se não permitir, testar um sidecar/metadata alternativo; se nenhum método fiável existir, bloquear sincronização de instâncias duplicadas até resolver.

## 6. Estratégia de reconciliação

Para cada Layout publicado:
1. Validar output e calcular o hash do conteúdo normalizado (`docs/10`, secção 9).
2. Comparar com o último Source Snapshot.
3. Construir diff de objetos, marcando matching ambíguo como unresolved.
4. Enumerar todas as Destination Instances ligadas ao Layout e resolver IDs repetidos por cópia (`docs/10`, secção 10).
5. Reconciliar cada instância independentemente com o seu Override Ledger.
6. Criar backup e mostrar preview.
7. Aplicar transação apenas após confirmação.
8. Verificar resultado e atualizar manifesto atomicamente.

## 7. Decisão de segurança

Se o Affinity SDK não permitir substituir grupos/objetos de forma controlada ou preservar IDs e overrides, o MVP deve limitar-se ao fluxo PDF ligado/híbrido e não fingir editabilidade granular. A lacuna deve ser reportada como bloqueio técnico, não contornada com automação frágil.
