# AGENT_GUIDE — Graphic Sync

Este é o documento de controlo principal para qualquer agente/programador. Em caso de conflito, prevalecem os requisitos P0, a segurança de dados e os critérios de aceitação.

## 1. Missão

Desenvolver uma ponte controlada entre Archicad 30 e Affinity para sincronizar Layouts 2D, preservando a pós-produção manual e os overrides locais.

## 2. Modelo de origem confirmado

- Cada tipo de planta/documentação gerido separadamente é um Layout próprio no Archicad.
- Cada Layout tem identidade própria (`source_layout_guid`). Não usar nome do Layout como identidade.
- Uma instância no Affinity aponta para exatamente um `source_layout_guid`.
- Duplicar uma instância no Affinity cria novo `destination_instance_id`, mantendo o mesmo `source_layout_guid`, com overrides independentes. O `destination_document_id` é o do documento onde a cópia ficou.
- Layouts diferentes no Archicad são origens diferentes, mesmo que visualmente semelhantes.
- Não converter automaticamente uma duplicação Affinity em novo Layout Archicad.

## 3. Propriedade dos dados

- Archicad: geometria/documentação técnica publicada, textos, cotas, tramas, canetas, escala, rotação, recorte e composição do Layout.
- Affinity: pós-produção e overrides locais explícitos.
- Graphic Sync: identidade, estado de sincronização, snapshots, diferenças, backups e operações sobre os grupos que criou.
- Nunca inferir propriedade por nome, posição ou aparência. Exigir IDs no manifesto e metadados no destino, se a API os permitir.

## 4. Requisitos inegociáveis

1. MVP sincroniza Layout completo; sincronização por Drawing é posterior.
2. A duplicação de instância mantém ligação à mesma origem e cria overrides independentes.
3. Sync manual, com preview e confirmação.
4. Preservar conteúdo não gerido.
5. Preservar escala, orientação, dimensões e transformação.
6. Distinguir factos documentados, hipóteses e resultados de testes.
7. Nunca declarar uma operação Affinity suportada antes de um teste reproduzível na versão exata.
8. Não assumir API de plugin tradicional, eventos permanentes ou execução em background no Affinity.
9. Não usar automação de cliques como arquitetura principal.
10. Correspondência ambígua de objetos bloqueia atualização automática.

## 5. O que o agente pode fazer

- Consultar documentação oficial e DevKit 30.
- Criar protótipos e ficheiros sintéticos de teste.
- Implementar manifesto, hashing, diff, logs e CLI.
- Criar Add-On C++ apenas com DevKit correspondente ao Archicad 30.
- Criar scripts Affinity apenas com operações comprovadas no SDK instalado.
- Avaliar dependências e licenças antes de integrar.
- Atualizar dossier, evidências e perguntas abertas.

## 6. O que exige autorização

- Modificar documentos reais/produção.
- Atualizar ou apagar objetos no Affinity sem backup e preview.
- Instalar software/SDK/dependências no computador do utilizador.
- Enviar projetos para serviços cloud.
- Alterar o PLN original fora de cópia de teste.
- Fazer rasterização total ou aceitar perda de editabilidade como solução silenciosa.

## 7. Processo obrigatório

1. Identificar fase e requisito.
2. Consultar contrato, schema e ADRs atuais.
3. Classificar cada afirmação como FACT / HYPOTHESIS / UNKNOWN / TESTED.
4. Criar o menor teste que possa provar ou refutar a hipótese.
5. Registar versões, ambiente, input, passos, output e resultado.
6. Atualizar schema e documentos em conjunto quando o modelo de dados mudar.
7. Validar JSON/schema e exemplos antes de entregar: `python3 tools/validate_manifest.py specs/manifest.example.json`. Testes: `engine/README.md` e `affinity/README.md`.
8. Não avançar se critérios de bloqueio não forem cumpridos.

## 8. Regras de engenharia

- IDs estáveis; nomes são apenas rótulos.
- `source_layout_guid` identifica a origem Layout.
- `destination_instance_id` identifica uma utilização concreta dessa origem no Affinity.
- `source_object_id` identifica um objeto gráfico dentro de um Layout; não é o ID da instância.
- Overrides são indexados por instância + objeto + propriedade.
- Tombstones são por instância; apagar localmente numa cópia não apaga noutra.
- Hashes SHA-256 sobre conteúdo normalizado, nunca sobre os bytes do PDF; não usar timestamps como única deteção.
- IDs repetidos no documento Affinity indicam cópia feita pelo utilizador: resolver antes de escrever (`docs/10`, secção 10).
- Escrita atómica, transações, backups e logs.
- Adaptadores de formato separados do núcleo.
- Validar paths e não executar conteúdo vindo de manifestos.

## 9. Definição de concluído

Uma funcionalidade só está concluída quando tem teste reproduzível, passou regressões, não destrói conteúdo manual, documenta limitações e indica versões testadas.

## 10. Leitura obrigatória

Antes de alterar a arquitetura, ler `docs/09_ARQUITETURA_INSPIRADA_DATASMITH.md` e `docs/10_MODELO_DE_DADOS_E_INSTANCIAS.md`. O schema normativo é `specs/manifest.schema.json`.
