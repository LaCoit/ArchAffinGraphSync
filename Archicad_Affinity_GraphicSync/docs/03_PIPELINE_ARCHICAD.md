# 03 — Extração e publicação a partir do Archicad 30

## 1. Unidade de publicação

O MVP publica **um Layout por ficheiro PDF**. O utilizador cria no Archicad um Layout por tipo de planta/documentação que pretende gerir independentemente. O `source_layout_guid` é a identidade principal; nome e Layout ID são apenas metadados legíveis.

## 2. Publisher como primeira via

- Criar Publisher Set dedicado ao Graphic Sync.
- Incluir atalhos para Layouts do Livro de Layouts.
- Configurar PDF, um ficheiro por Layout.
- O Add-On resolve a relação entre `source_layout_guid` e `publisher_item_guid`.
- Chamar `ACAPI_ProjectOperation_Publish()` apenas depois de provar os parâmetros e semântica de seleção no DevKit 30.
- Antes de publicar, verificar os Drawings com `ACAPI_Drawing_CheckDrawingStatus()` e atualizar os desatualizados com `ACAPI_Drawing_Update_Drawings()`; caso contrário o PDF pode sair com plantas antigas. Se algum não atualizar, avisar.
- Publicar em staging e validar output antes de aceitar.

Não assumir que o GUID do item Publisher é o GUID do Layout. Manter ambos no manifesto/contrato. Pistas documentadas em `API_NavigatorItem`: `sourceGuid` (item de origem no Navigator) e `db` (referência da base de dados). O elo provável é item Publisher → `sourceGuid` → item do Livro de Layouts → `db`; falta testar.

Factos documentados (DevKit 30, consultado em 23-12-2026):
- `ACAPI_ProjectOperation_Publish(const API_PublishPars*, const GS::Array<API_Guid>* selectedLinks = nullptr)`.
- `API_PublishPars` tem só dois campos: `guid` (Publisher Set) e `path`. Não há opção de diálogo nem de overwrite.
- `selectedLinks` é descrito apenas como "publish only these items"; a documentação não diz que GUID usar.
- Não pode ser chamada durante operações undoable nem em comandos non-undoable, nem a partir de notificações.

## 3. Metadados a recolher

- GUID do Layout;
- Layout ID e nome;
- dimensões da página (`API_LayoutInfo.sizeX/sizeY`, em mm) e orientação (derivada);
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

Projeto com duas folhas de formatos diferentes, duas plantas, textos, cotas, hatches, transparências, imagem, desenho PDF externo, Master Layout e elementos sobrepostos. Publicar os dois Layouts; alterar apenas um; provar que só o correspondente é marcado como alterado e que GUIDs/paths se mantêm. Republicar os dois sem alterações e confirmar que o hash normalizado é igual.
