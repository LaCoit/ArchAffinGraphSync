# 03 — Extração e publicação a partir do Archicad 30

## 1. Unidade de publicação

O MVP publica **um Layout por ficheiro PDF**. O utilizador cria no Archicad um Layout por tipo de planta/documentação que pretende gerir independentemente. O `source_layout_guid` é a identidade principal; nome e Layout ID são apenas metadados legíveis.

## 2. Publisher como primeira via

- Criar Publisher Set dedicado ao Graphic Sync.
- Incluir atalhos para Layouts do Livro de Layouts.
- Configurar PDF, um ficheiro por Layout.
- O Add-On resolve a relação entre `source_layout_guid` e `publisher_item_guid`.
- Chamar `ACAPI_ProjectOperation_Publish()` apenas depois de provar os parâmetros e semântica de seleção no DevKit 30.
- Publicar em staging e validar output antes de aceitar.

Não assumir que o GUID do item Publisher é o GUID do Layout. Manter ambos no manifesto/contrato.

## 3. Metadados a recolher

- GUID do Layout;
- Layout ID e nome;
- dimensões e orientação da página;
- Publisher item/link GUID;
- desenhos colocados e respetivos GUIDs, quando a API os expuser;
- bounds, escala, rotação, recorte e origem quando disponíveis;
- revisão/hash do output.

A disponibilidade de cada campo tem de ser verificada no DevKit 30 e registada como FACT/TESTED, não inferida.

## 4. Drawing individual: fora do MVP

O MVP não separa Drawing individualmente. Primeiro valida-se o Layout completo. A fase posterior investiga a enumeração dos Drawing elements e a obtenção fiável de transformação, clipping, escala e bounds. Se a API não der os dados necessários, não simular a separação com recortes aproximados.

## 5. PDF e API

A publicação de PDF pelo Publisher não equivale a uma API de importação PDF. Para obter primitivas vetoriais, usar parser externo e provar as propriedades extraídas. A investigação atual indica que não se deve presumir um PDF importer nativo chamável pelo Add-On.

## 6. Teste mínimo Archicad

Projeto com duas folhas de formatos diferentes, duas plantas, textos, cotas, hatches, transparências, imagem, desenho PDF externo, Master Layout e elementos sobrepostos. Publicar os dois Layouts; alterar apenas um; provar que só o correspondente é republicado e que GUIDs/paths se mantêm.
