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
