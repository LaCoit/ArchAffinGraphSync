# 07 — Diário de investigação

Registar aqui cada sessão de trabalho. Não apagar entradas anteriores.

## Entrada 001 — 23-12-2026 — Pesquisa inicial

### Evidência confirmada
- Archicad 30 tem DevKit C++ próprio; os Add-ons devem ser construídos com o DevKit correspondente à versão.
- A API Archicad 30 inclui `ACAPI_ProjectOperation_Publish()` e aceita Publisher Set + seleção opcional de itens.
- A API inclui módulos de Navigator, Database e Drawing Manager; existem funções para obter layouts, consultar drawing links e verificar estado de desenhos.
- Graphisoft confirmou no fórum que não existe importador PDF diretamente invocável pela API; uma extração PDF exige biblioteca externa e reconstrução de primitivas se o objetivo for editar elementos.
- Affinity aceita colocar PDF, DWG/DXF e SVG.
- Affinity suporta recursos ligados e atualizáveis.
- Affinity tem JavaScript SDK, atualmente beta; scripts não correm continuamente em background e não são um sistema de plugins completo.

### Hipóteses por validar
- A seleção de links no Publisher API permitirá publicar exatamente um layout sem efeitos colaterais.
- PDFium permitirá recuperar objetos e sequência de pintura suficientes para SVG editável.
- A ordem de enumeração de page objects corresponderá à ordem visual de pintura em todos os casos relevantes.
- O SDK Affinity permite criar e substituir grupos geridos e manter os restantes objetos sem alterações.
- É possível obter bounds/transformações de cada Drawing element para modo individual.

### Decisões iniciais
- Publisher API como mecanismo de publicação.
- PDF por layout como primeiro formato de origem.
- PDFium como primeiro parser a prototipar, sem compromisso de adoção final.
- PDF ligado como fallback de fidelidade.
- SVG como primeira representação editável a testar.
- Add-on C++ + motor externo + script Affinity.

### Próximas ações
1. Abrir e estudar `ACAPI_ProjectOperation_Publish` e `API_PublishPars`.
2. Compilar Add-On de exemplo com DevKit 30.
3. Fazer prova de publicação seletiva.
4. Criar PDF sintético com ordem controlada de texto/trama/linhas.
5. Testar PDFium e comparar saída SVG.
6. Inspecionar API SDK Affinity para operações de importar/colocar/organizar grupos.

## Entrada 002 — 23-12-2026 — Revisão do dossier e leitura das APIs

Só leitura de documentação; nenhum teste em Archicad ou Affinity.

### FACT (documentado)
- DevKit 30: Windows e macOS, MSVC v143; Linux não é mencionado.
- `API_PublishPars` só tem `guid` e `path`; a documentação não diz que GUIDs `selectedLinks` espera.
- `ACAPI_Drawing_CheckDrawingStatus` e `ACAPI_Drawing_Update_Drawings` permitem verificar e atualizar Drawings.
- Affinity SDK 3.3.4: tags chave/valor por nó, UUID persistente por documento, duplicação, reordenação, comandos compostos, undo e ficheiros.
- Affinity SDK 3.3.4: não foi encontrado comando para colocar PDF/SVG nem para religar recursos.

### Não confirmado
- A resposta do fórum Graphisoft sobre importação de PDF e o artigo de Publisher Sets devolveram HTTP 403; mantêm-se com base na consulta anterior.

### Hipóteses novas
- As tags sobrevivem a guardar/reabrir e são copiadas na duplicação.
- `persistentUuid` repete-se em Guardar Como.

### Consequência
- Entrada 001 previa SVG como primeira representação editável; passa a cena JSON → nós nativos (ADR-007).

## Entrada 003 — 23 e 24-12-2026 — Primeiros testes no Affinity real

Ambiente: Affinity 3.3.4.5118 (instalador oficial) em Wine, Linux. Não substitui o teste em Windows.

### TESTED
- Capability spike 9/9; IDs e UUID sobrevivem a guardar e reabrir; Guardar Como repete o UUID. Confirma as duas hipóteses da entrada 002.
- Ciclo completo (`affinity/tests/run_in_affinity.py`): colocar, atualizar, conflitos, repor, reordenar, falha a meio, anular, cópia manual e Guardar Como.
- Aspeto comparado com o PDF: 0,00 % de píxeis claramente diferentes, numa página sintética.
- 3000 objetos: 11 s a colocar, 3 s a verificar.
- Execução pela Biblioteca de scripts, com as janelas verdadeiras.
- Motor em Windows e Linux (GitHub Actions). Add-On: só a compilação.

### Erros que só o teste real mostrou
- Os testes com um simulador do SDK passavam e a API verdadeira falhava. O simulador foi abandonado.
- `createSetText` acrescentava texto em vez de o substituir.
- `newNodes` pela ordem inversa trocava as identidades dos objetos.
- Um só Ctrl+Z deixava a sincronização a meio e o resto parecia edição do utilizador.
- Em Windows, duas cópias de segurança no mesmo instante ficavam com o mesmo nome.

### Por provar
- Tudo o que envolve o Archicad, incluindo PDFs publicados por ele.
- O script em Windows e o copiar/colar pelo teclado.
