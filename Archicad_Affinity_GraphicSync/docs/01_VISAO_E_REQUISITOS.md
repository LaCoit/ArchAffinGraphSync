# 01 — Visão, objetivos e requisitos

## 1. Problema

O processo atual Archicad → PDF → Affinity é funcional, mas não tem a experiência de sincronização dos links 3D. As atualizações podem exigir reimportação e reconstrução de trabalho. Abrir/explodir PDFs no Affinity pode produzir uma árvore de layers pouco previsível e alterar a ordem de empilhamento: por exemplo, texto atrás de uma trama.

## 2. Objetivo de produto

Um sistema de sincronização seletiva e controlada que:
- reconhece layouts e desenhos Archicad;
- publica conteúdo atualizado;
- converte-o para uma representação adequada ao Affinity;
- atualiza somente os recursos geridos pelo plugin;
- preserva integralmente a pós-produção independente;
- comunica incompatibilidades e diferenças.

## 3. Utilizadores e contexto

Utilizador principal: estudante/arquiteto que trabalha no Archicad 30, faz documentação no Livro de Layouts e finaliza a apresentação no Affinity.

Ambiente de referência inicial:
- Windows 11;
- Archicad 30;
- Affinity desktop (app unificada, com scripting);
- projeto local, sem cloud obrigatória.

## 4. Modos de utilização

### Modo A — Prancha completa

Um recurso gerido representa toda a folha do Archicad. O recurso deve ocupar exatamente o retângulo da página, com escala e origem constantes.

Uso:
- pós-produção sobre a folha;
- vegetação, sombras, texturas, pessoas, diagramas;
- elementos gráficos independentes por cima/ao redor do desenho.

Vantagem: implementação mais simples e fidelidade visual previsível.

Limite: se o conteúdo for colocado como PDF ligado, a edição de cada elemento arquitetónico pode ser limitada ou inexistente.

### Modo B — Desenhos individuais (pós-MVP)

Cada Drawing colocado na folha poderá vir a ser uma unidade independente, mas esta capacidade fica fora do MVP. A primeira versão sincroniza o Layout completo. Para separar Drawings será necessário provar a identificação, bounds, transformação, escala, rotação, recorte e atualização através da API Archicad. Não presumir que um PDF de Layout pode ser dividido com precisão.

### Layouts de origem e duplicação no Affinity

Cada tipo de planta que deve ser atualizado de forma independente terá o seu próprio Layout no Archicad. No Affinity, uma instância pode ser duplicada sem perder a ligação ao mesmo Layout: a duplicação recebe um ID de instância novo e overrides próprios. Dois Layouts diferentes no Archicad são duas origens diferentes. A sincronização individual de Drawings continua a ser pós-MVP.

## 5. Requisitos funcionais

| ID | Requisito | Prioridade |
|---|---|---|
| FR-01 | Registar um projeto Archicad e um documento Affinity associados | P0 |
| FR-02 | Selecionar layouts para sincronização | P0 |
| FR-03 | Publicar só os Layouts selecionados e aplicar no Affinity só os alterados | P0 |
| FR-03b | Evitar republicar Layouts sem alterações | P2, sem mecanismo comprovado na API |
| FR-04 | Criar manifesto com GUID, nome, tamanho da página, hash e versão (escala só por Drawing, quando disponível; um Layout é sempre 1:1) | P0 |
| FR-05 | Preservar conteúdo Affinity não gerido | P0 |
| FR-06 | Criar backup antes de atualizar | P0 |
| FR-07 | Reportar diferenças antes de aplicar | P0 |
| FR-08 | Exportar prancha completa | P0 |
| FR-09 | Produzir representação vetorial editável | P1 |
| FR-10 | Manter ordem de desenho e hierarquia de objetos | P1 |
| FR-11 | Sincronizar desenhos individuais | P2 / pós-MVP |
| FR-12 | Atualizar por script Affinity, condicionado ao SDK | P1 |
| FR-13 | Comparar visualmente antes/depois | P2 |
| FR-14 | Automatizar deteção de alterações em background | P3, fora da primeira versão |

## 6. Requisitos não funcionais

- Segurança: nenhuma perda silenciosa de dados.
- Reversibilidade: backup e rollback.
- Precisão: dimensões e coordenadas reproduzíveis.
- Desempenho: não reprocessar nem reaplicar layouts sem alterações.
- Portabilidade: caminhos relativos quando possível.
- Transparência: mostrar exatamente o que será atualizado.
- Manutenibilidade: adaptadores independentes para PDF, DXF e Affinity.

## 7. Critérios de sucesso do produto

1. Uma alteração num layout não obriga a reconstruir as camadas manuais.
2. Um texto nunca fica oculto por uma trama devido a reordenação introduzida pelo motor.
3. Um layout não alterado não provoca nenhuma escrita no Affinity.
4. O utilizador consegue reverter a última sincronização.
5. O relatório indica recursos atualizados, inalterados, removidos e com conversão parcial.
