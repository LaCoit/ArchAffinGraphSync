# Changelog

## 0.1 — 23-12-2026
- Dossier inicial do Graphic Sync.

## 0.2 — 23-12-2026
- Adicionada arquitetura de reconciliação 2D inspirada nos princípios públicos Datasmith.
- Introduzidos snapshots, overrides, tombstones e instâncias duplicadas.

## 0.3 — 23-12-2026
- Corrigida a relação de dados: `source_layout_guid` é a origem; `destination_instance_id` é cada utilização no Affinity.
- Uma duplicação Affinity mantém a mesma origem e recebe overrides independentes.
- Clarificado que cada tipo de planta que necessita de origem independente deve ser um Layout próprio no Archicad.
- Corrigido o manifesto: substituída a estrutura ambígua `resources` + `instances.source_object_id` por `layouts`, `objects`, `instances` e `overrides`.
- Corrigido o contrato Add-On→Engine para distinguir GUID do Layout e GUID do item Publisher.
- Limitado o MVP à sincronização por Layout; Drawings individuais passam a fase posterior.
- Adicionado capability spike obrigatório para provar IDs persistentes, duplicação, z-order, substituição e preservação de overrides no Affinity SDK.
- Atualizados roadmap, testes, decisões e instruções do agente.

## 0.4 — 23-12-2026
- Contrato: o Add-On publica e indica o PDF de cada Layout; `job_id` passa a existir no pedido; estados e erros definidos.
- Schema (incompatível com 0.3): novo `destination_documents`; `output_file_hash` separado de `source_hash`; nome e dimensões da página obrigatórios; removido `detached` (duplicava `instance_state`) e o override `deletion` (duplicava `deleted_object_ids`); caminhos só relativos; `placement_transform` definido.
- Deteção de alterações por conteúdo normalizado em vez dos bytes do PDF.
- SVG substituído por cena JSON → nós Affinity nativos, porque o SDK 3.3.4 não coloca SVG/PDF.
- FR-03 revisto; evitar republicação passa a FR-03b (P2).
- Regra para IDs repetidos por duplicação manual no Affinity.
- Capability spike do Affinity antecipado para logo após a Fase 0.
- Alvo clarificado: app Affinity unificada, não Designer 2.
- Adicionado `tools/validate_manifest.py`.
- Adicionado `spikes/affinity/`: script do capability spike, ainda por correr no Affinity real.

## 0.5 — 24-12-2026
- Motor (`engine/`): leitura de PDF, correspondência entre versões, manifesto com cópias de segurança, planos e linha de comandos; arranque em Windows por `iniciar.bat`.
- Script do Affinity (`affinity/`), testado no Affinity 3.3.4 em Wine.
- Add-On do Archicad (`addon/`), compilado em CI e por testar.
- Schema (incompatível com 0.4): objetos aplicados e última sincronização por instância; `document_path` passa a ser o caminho completo.
- Novo contrato `specs/affinity-exchange.md`.
- Documento Affinity identificado por UUID e caminho.
- Transformação local deixa de entrar em conflito com geometria da origem (ADR-018).
- Spike corrigido para a API real; documentação do SDK corrigida.
- CI: testes em Windows e Linux.

## 0.6 — 24-12-2026
- Add-On: menu próprio "Graphic Sync" na barra do Archicad, com publicar, abrir pasta, ver registo e ajuda.
- Add-On: primeiro teste no Archicad 30 real (modo DEMO). Corrigidos o ID repetido no nome do Layout, a insistência depois de cancelar e os Drawings com estado desconhecido.
- Motor: junta os fragmentos do Archicad (ADR-019); recortes com curvas deixam de ficar só no PDF. `scene_version` passa a 2.
- Testado com 22 Layouts reais publicados pelo Archicad 30; um deles colocado no Affinity.
- `run_in_affinity.py --pdf`: teste com um PDF do Archicad.

## 0.7 — 24-12-2026
- Tramas em padrão PDF passam a linhas editáveis; imagens, gradientes, máscaras e textos cortados entram como imagem (ADR-020). `scene_version` passa a 3. Nova dependência: `pikepdf`.
- Motor: `changes` e imagens com as alterações marcadas (`changes --images`, `compare --image`).
- Script do Affinity: ação "Ver o que vai mudar (imagem)".
- Todos os comandos, menos o `run`, aceitam `--json`; `compare` passa a responder em texto por omissão (ADR-021).
- Skill `graphicsync` para o Claude Code.
- `iniciar.bat` volta a preparar o ambiente quando falta uma dependência.

## 0.7.1 — 24-12-2026
Revisão do código. Corrigido:
- Um Layout que falhasse a meio podia ficar registado como aceite, sem PDF nem imagens, e nunca mais ser atualizado.
- Um PDF ou erro inesperado parava o motor; agora só esse Layout é recusado.
- Um ficheiro ocupado (documento aberto, imagem da pré-visualização) deixava o script à espera até ao limite de tempo.
- Um objeto alterado no Affinity e apagado no Archicad ficava em conflito para sempre; `resolve --keep source` apaga-o.
- `changes` anunciava como novos os objetos que só existem no PDF, e contava duas vezes um objeto com dois conflitos.
- O documento guarda a pasta do projeto tal como o Affinity a vê (unidades de rede, Wine).
- O script recusa correr sobre a imagem da pré-visualização.
- `iniciar.bat` aceita caminhos colados com aspas ou com barra no fim.

Novo: `importar.bat` (arrastar PDFs, sem o Add-On) e `docs/11_TESTAR_NO_WINDOWS.md`.

## 0.7.2 — 24-12-2026
- `affinity/GraphicSync.afscript`: o script instala-se importando um ficheiro, já com a permissão necessária. Testado no Affinity 3.3.4 em Wine, da importação à colocação de um Layout.

## 0.8.0 — 24-12-2026
- As palavras de uma linha e as linhas de um parágrafo ou etiqueta passam a ser um só texto no Affinity (ADR-022). Um projeto já existente converte-se quando o Layout for publicado de novo.
- Corrigido: um texto atualizado podia herdar a cor e o tamanho do último texto formatado pelo utilizador.
- Corrigido: uma etiqueta que o Archicad desenha duas vezes no mesmo sítio ficava por resolver quando mudava.
- Reinstalar o `GraphicSync.afscript`: o script mudou.

## 0.9.0 — 27-12-2026
- Janela única (`Graphic Sync.bat`) em vez de `importar.bat` e `iniciar.bat`: adicionar PDFs, ver o estado de cada folha, trocar de PDF e decidir conflitos (ADR-023).
- O PDF adiciona-se uma vez. O motor vigia-o e volta a lê-lo quando é exportado por cima; ao atualizar no Affinity, verifica-o sempre primeiro.
- Affinity: já não se escolhe o manifesto. O script encontra as folhas, cria o documento com o tamanho certo e, num documento já ligado, propõe logo a atualização. O documento já não tem de estar guardado.
- Corrigido: se a confirmação de uma colocação se perdesse, os objetos ficavam para sempre por atualizar depois do PDF seguinte. Os projetos afetados recuperam.
- Corrigido: em folhas grandes o script desistia ao fim de 90 segundos. Agora espera enquanto o motor der sinal de vida.
- A leitura de um PDF adicionado à mão demora quase metade do tempo.
- Pacote para Windows com tudo incluído: `tools/build_windows.sh`.
- Add-On compilado com IDs registados na Graphisoft: publica no Archicad 30 com licença educacional, e avisa o programa Graphic Sync, que lê a publicação sozinho.
- Reinstalar o `GraphicSync.afscript`: o script mudou.

## 0.10.0 — 27-12-2026
- `GraphicSync.exe`: um só ficheiro, sem instalador, com o motor, o script do Affinity, o Add-On e o guia. Compilado e testado em Windows no GitHub (`programa.yml`).
- O script do Affinity importa-se uma última vez. O que fica na Biblioteca é um carregador (`loader.js`); o código verdadeiro atualiza-se com o programa (ADR-024).
- Add-On: aceita qualquer Publisher Set, deixa escolher as folhas, lembra-se da escolha e abre o programa se estiver fechado.
- Botão para instalar o Add-On no Archicad 30.
- Um projeto `.pla` explica agora como o guardar em `.pln`.

## 0.11.0 — 27-12-2026
- Todos os projetos vivem em `<utilizador>\GraphicSync`, também os do Add-On: no Affinity autoriza-se só essa pasta, e não uma por projeto (ADR-025).
- **Novo projeto...** cria as pastas `PDF` e `Ficheiros Affinity`. Um PDF exportado para `PDF` aparece sozinho. **Abrir pasta** leva à do projeto.
- O programa avisa quando há versão nova no GitHub e atualiza-se quando se aceita, conferindo o SHA-256 (ADR-026).
- Avisa se o Add-On instalado no Archicad for de outra versão.
- Os projetos que já existem continuam onde estão.

## 0.12.0 — 28-12-2026
- Fundo branco ou transparente em cada folha, ao colocar e durante a edição. É a camada **Fundo**, que o Archicad nunca altera (ADR-027).
- Corrigido: numa folha movida, rodada ou ampliada no Affinity, os objetos novos vindos do Archicad apareciam na posição antiga, e um texto deslocado podia ficar fora do sítio.

## 0.13.0 — 28-12-2026
- Cada vista do Archicad é um grupo com o nome dela no painel Camadas. Os objetos novos entram no grupo certo, mesmo que o tenha movido (ADR-028).
- Só para folhas enviadas pelo Add-On desta versão. As folhas já colocadas no Affinity ficam como estão.
- Guia: instalação limpa.

## 0.14.0 — 28-12-2026
- O título de cada desenho entra no grupo da sua vista e anda com ela.
- Corrigido: resolver objetos ambíguos desfazia a atribuição às vistas até ao envio seguinte.
- Licença MIT. As licenças dos componentes acompanham cada versão.

## 0.15.0 — 28-12-2026
Revisão completa do programa, sem funções novas.

**O seu trabalho no Affinity**
- O que puser dentro de um desenho do Archicad (uma textura recortada, por exemplo) já não se perde quando esse desenho é apagado: fica solto na folha, com um aviso.
- Se anular só parte de uma sincronização e continuar a trabalhar, o script pergunta antes de anular também esse trabalho.
- Os objetos que apagou não voltam a aparecer depois de fechar o programa a meio, de anular, ou de uma camada ser desligada e ligada no Archicad.
- Uma palavra com outra cor ou a negrito conta como alteração sua: se o texto mudar no Archicad, decide em **Decidir...**
- Objetos arrastados de outra folha já não são apagados. Os seus grupos ficam inteiros quando a ordem muda no Archicad.
- **Colocar também** já não atualiza as outras folhas ao mesmo tempo.
- Uma folha copiada para outro documento passa a pedir identidade própria, em vez de se misturar com a original.

**Erros corrigidos**
- Atualizar uma folha falhava quando a página ativa do documento era outra.
- A ordem de pintura podia perder-se depois de anular; contornos sobrepostos podiam abrir buracos.
- Num projeto com muitas folhas, cada pedido lia e gravava tudo. Num projeto real de 22 folhas, passou de cerca de 20 segundos para menos de 2, e de 2,7 GB para 0,3 GB de memória.
- Um ficheiro estragado ou ocupado num projeto já não impede o programa de abrir. Se o projeto estiver estragado, **Decidir...** repõe a última cópia a que não falte nada.
- Um PDF ocupado por outro programa é lido mais tarde, em vez de se dizer "Sem alterações", e o aviso aparece uma só vez.
- Uma publicação do Archicad que encontre o projeto ocupado ou estragado fica à espera, em vez de se perder.
- Uma decisão por tomar num documento ainda por guardar já aparece em **Decidir...**
- Retirar um PDF da lista já não esconde a folha do Archicad com o mesmo nome.

**Add-On (reinstalar)**
- Um ficheiro de identificação ocupado já não cria outro projeto em silêncio, e dois `.pln` da mesma pasta voltam a perguntar se são o mesmo projeto.
- Os nomes de vistas e de Publisher Sets com acentos são lidos seja qual for a codificação em que o Archicad os dê.
- Um bloqueio momentâneo do antivírus já não perde a publicação inteira.

Depois de abrir um projeto na 0.15.0, as versões anteriores já não o conseguem ler.

## 0.15.1 — 28-12-2026
- Mover a folha inteira com Ctrl+A já não conta como alteração de cada objeto: o que é novo no Archicad aparece junto do resto, e o que lá é apagado sai sem perguntar.
- Uma palavra com outra cor ou tamanho já não se perde quando no Archicad muda só a cor ou a letra do texto: decide em **Decidir...** Expoentes e sublinhados também contam.
- Depois de mudar o dpi do documento, o que é novo no Archicad continua a aparecer no tamanho certo.
- Se a folha mudar de formato no Archicad, o Fundo acompanha-a e o resumo avisa.
- O resumo conta também os objetos do Archicad postos dentro de outros, que deixam de se atualizar.
- Dois avisos que se repetiam para sempre dizem-se uma só vez.
- Se o script do Affinity não puder ser atualizado ao abrir o programa, a janela diz.
- A atualização do programa insiste se o antivírus estiver a ler o ficheiro novo, em vez de desistir logo.

## 0.15.2 — 29-12-2026
- Documentos CMYK: os pretos e cinzentos do Archicad saem na gráfica só com tinta preta. Até aqui saíam com as quatro tintas, e as linhas finas e o texto podiam ficar esborratados.
- As imagens do Archicad não se viam em documentos CMYK ou de 16 bits. Agora veem-se.
- Ação nova no script, **Acertar para impressão**, para as folhas que já estavam num documento CMYK. Não toca no que tiver pintado à mão.
- O documento novo pode ser criado logo em CMYK.
- Num documento CMYK, trocar o preto simples por um preto de quatro tintas já conta como alteração sua.

## 0.16.0 — 30-12-2026
- **Um só botão atualiza tudo**: programa, script do Affinity e Add-On do Archicad. Se o Add-On tiver mudado, o Archicad fecha (pergunta primeiro se quer guardar), o Add-On é trocado e o Archicad volta a abrir no mesmo projeto.
- No Archicad, comando novo **Graphic Sync > Procurar atualizações...**, que faz o mesmo.
- O Add-On é atualizado onde estiver, mesmo que tenha sido posto à mão no Gestor de Add-Ons a partir de outra pasta.
- O Archicad só tem de fechar quando o Add-On muda mesmo, e não em cada versão do programa.
- **Archicad... > Instalar** também fecha e reabre o Archicad.
- Botão novo **Projetos...**: mostra todos os projetos, abre a pasta de cada um e permite **apagar um projeto**. A pasta vai para a Reciclagem, e antes o programa diz quantos ficheiros `.af` lá estão. O projeto do Archicad e os PDFs guardados noutras pastas não são tocados.

## 0.17.0 — 31-12-2026
- **Só o projeto aberto no Archicad.** O programa e o script do Affinity mostram as folhas desse projeto; as dos outros ficam escondidas, não apagadas. Com vários abertos, o script pergunta primeiro qual é. Com o Archicad fechado, fica o último. Corrige o erro em que entrava no Affinity uma folha de um projeto antigo.
- **Várias folhas de uma vez**, com visto em cada uma ou em **Todas**.
- **Uma página nova para cada folha**, com o tamanho dela (por defeito), ou por cima na página atual.
- Ao abrir, o programa diz **onde ficou cada projeto**: o que falta colocar, atualizar ou decidir, e o último passo.
- As folhas aparecem pela ordem dos IDs do Archicad.

## 0.18.0 — 01-01-2027
- **Janela do progresso**, sempre por cima: enquanto as folhas entram no Affinity (folha, percentagem, objetos e tempo) e enquanto o programa lê o que o Archicad enviou. No fim diz **Pronto**.

## 0.18.1 — 01-01-2027
- Folhas muito grandes: o script deixa de passar listas inteiras de uma vez (possível causa de **Maximum call stack size exceeded**).
