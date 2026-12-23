# 01 — Fontes e evidência técnica

Consulta inicial em 23-12-2026. Prioridade a documentação oficial Graphisoft e Affinity, complementada por comunidade técnica.

## Archicad / Graphisoft

### Archicad 30 API DevKit
- [General API DevKit 30](https://graphisoft.github.io/archicad-api-devkit/_dev_kit.html)
  - Confirma versão do DevKit, compatibilidade do Add-on e ambientes de build.
  - Add-ons de versões anteriores não devem ser assumidos como compatíveis com Archicad 30.
- [Getting started with Archicad Add-Ons — Graphisoft Community](https://community.graphisoft.com/t5/Knowledge-Base/Getting-started-with-Archicad-Add-Ons/ta-p/602043)
  - C++, DevKit, CMake e estrutura de Add-on.
- [Project Operations — Publish API](https://graphisoft.github.io/archicad-api-devkit/group___project_operation.html)
  - `ACAPI_ProjectOperation_Publish()` publica Publisher Set e aceita links selecionados.
- [Project Navigator](https://graphisoft.github.io/archicad-api-devkit/group___navigator.html)
  - Funções para obter/alterar parâmetros de Layout e navegar na estrutura.
- [Database Manager](https://graphisoft.github.io/archicad-api-devkit/group___database.html)
  - Acesso às databases e layouts.
- [Drawing Manager](https://graphisoft.github.io/archicad-api-devkit/group___drawing.html)
  - Drawing links, status e funções de desenho.
- [API_LayoutInfo](https://graphisoft.github.io/archicad-api-devkit/struct_a_p_i___layout_info.html)
  - Propriedades do layout, dimensões e metadados.
- [Publisher Sets — Graphisoft Support, 12-11-2026](https://support.graphisoft.com/hc/en-us/articles/52111031637905-Publish-Save-layouts-and-documentation-with-Publisher-Sets-in-Archicad)
  - Publisher Sets, shortcuts para layouts, formatos e publicação.
- [Create PDF Output Using Publisher](https://help.graphisoft.com/AC/26/INT/_AC26_Help/120_Interoperability/120_Interoperability-19.htm)
  - Processo oficial de publicação PDF; referência de workflow, ainda que a página seja AC26.
- [Graphisoft forum: Create drawing of external PDF — resposta aceite 10-03-2026](https://community.graphisoft.com/t5/Archicad-C-API/Create-drawing-of-external-PDF/td-p/693368)
  - Graphisoft confirma que não existe PDF importer diretamente chamável pela API. A extração de primitivas exige biblioteca externa e criação de elementos via API.

## Affinity

- [Affinity SDK](https://sdk.affinity.studio/)
  - SDK JavaScript, referência API e declarações TypeScript; versão consultada 3.3.4: [declarações TypeScript](https://sdk.affinity.studio/3.3.4/affinity.d.ts) e [JSLib com exemplos](https://sdk.affinity.studio/3.3.4/JSLib.zip).
- [Scripting in Affinity](https://www.affinity.studio/help/scripting-in-affinity/)
  - O que os scripts fazem e não fazem; beta; sem execução contínua/event-driven em background.
- [Scripting examples](https://www.affinity.studio/help/scripting-examples/)
  - Exemplos e padrão undo-safe com DocumentCommand.
- [Embedding vs linking](https://www.affinity.studio/help/media-embedding-vs-linking/)
  - Recursos ligados podem atualizar quando o ficheiro de origem muda; recomenda manter recursos numa subpasta do documento.
- [Placing content](https://www.affinity.studio/help/media-place-images/)
  - Formatos colocáveis: PDF, DWG/DXF, SVG, documentos Affinity e outros.
  - Recursos PDF/SVG ligados não podem ser editados diretamente dentro do Affinity; mudanças externas podem ser atualizadas pelo Resource Manager.
- [Importing Adobe documents](https://www.affinity.studio/help/get-started-import-adobe/)
  - Demonstra que as opções de importação podem afetar texto, DPI, cor e estrutura; não é prova de equivalência PDF Archicad.
- [Affinity AI Connector / MCP](https://www.affinity.studio/help/ai-connector-setup/)
  - Automação via MCP local; beta e capacidades em expansão. Não assumir dependência obrigatória.

## Bibliotecas a investigar

### PDFium
- [PDFium — repositório oficial](https://pdfium.googlesource.com/pdfium/)
- [PDFium public API headers](https://pdfium.googlesource.com/pdfium/+/refs/heads/main/public/)
- [PDFium license](https://pdfium.googlesource.com/pdfium/+/refs/heads/main/LICENSE)
- Objetivo: avaliar enumeração de objetos PDF e acesso a paths/texto/transformações. A reconstrução completa de todos os operadores e estados gráficos ainda exige prova de conceito.

### MuPDF
- [MuPDF](https://mupdf.com/)
- [MuPDF source](https://github.com/ArtifexSoftware/mupdf)
- Avaliar exportação SVG e recursos de interpretação; rever cuidadosamente licença AGPL/comercial antes de distribuição.

## Regra de utilização das fontes

- Documentação oficial prevalece sobre posts de fórum.
- Posts de fórum são evidência de problemas reais e pistas, não substituem o contrato da API.
- Confirmar sempre os nomes e assinaturas no DevKit 30 instalado.
- Registar data e versão consultadas.
- Não assumir que comportamento de Archicad 26/27/28 é igual ao Archicad 30.
