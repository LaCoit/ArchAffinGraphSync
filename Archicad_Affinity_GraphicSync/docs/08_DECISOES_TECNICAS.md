# 08 — Registo de decisões técnicas (ADR)

## ADR-001 — Projeto independente
**Estado:** aceite. Projeto autónomo, sem misturar plugins anteriores.

## ADR-002 — Fonte de verdade
**Estado:** aceite. Archicad controla conteúdo técnico; Affinity controla pós-produção/overrides.

## ADR-003 — Acionamento
**Estado:** aceite para MVP. Sync manual e explícito.

## ADR-004 — Unidade MVP
**Estado:** corrigido e aceite. Um Layout Archicad por origem; sincronização inicial por Layout completo. Drawings individuais são pós-MVP.

## ADR-005 — Publisher
**Estado:** hipótese forte, requer spike. Usar Publisher API; resolver separadamente GUID do Layout e GUID do item Publisher.

## ADR-006 — Formato de origem
**Estado:** PDF como primeira via de publicação; DWG/DXF pode ser avaliado, sem assumir equivalência.

## ADR-007 — Vetorização
**Estado:** aceite. PDFium → cena JSON → nós Affinity nativos para o subset suportado; o resto fica no PDF, com aviso. TESTED com PDFs sintéticos: a página do Affinity ficou igual ao PDF. Falta medir com PDFs do Archicad.

## ADR-008 — Affinity SDK
**Estado:** passou, no 3.3.4.5118 em Wine (`docs/04`, secção 6). Repetir em cada versão nova com `affinity/tests/run_in_affinity.py`.

## ADR-009 — Preservação
**Estado:** inegociável. Só modificar conteúdo identificado como gerido; backup e preview obrigatórios.

## ADR-010 — Modos
**Estado:** objetivo do produto. Prancha completa no MVP; desenhos individuais posteriores.

## ADR-011 — Reconciliação inspirada no Datasmith
**Estado:** aceite como direção. Source Snapshot, Destination State, Override Ledger, tombstones, conflitos explícitos e reset/restore.

## ADR-012 — Layout → múltiplas instâncias ligadas
**Estado:** aceite; substitui qualquer interpretação anterior incompleta. Cada instância Affinity referencia `source_layout_guid`; duplicar gera novo `destination_instance_id`, preservando origem e criando overrides independentes. Layouts distintos no Archicad são fontes distintas.

## ADR-013 — Identidade de objetos
**Estado:** aceite. `source_object_id` é scoped por Layout e atribuído pelo motor, por correspondência entre versões. O que for ambíguo não é atualizado sem o utilizador aceitar.

## ADR-014 — Deteção de alterações
**Estado:** aceite; normalização por provar. Comparar o hash do conteúdo normalizado, não o dos bytes: um PDF republicado pode mudar só em datas e identificadores. Não foi encontrado na API um carimbo de modificação por Layout, por isso o MVP publica os Layouts selecionados e só depois decide se mudaram.

## ADR-015 — Quem publica
**Estado:** aceite. O Add-On publica e entrega os PDFs; o Engine processa. Ver `specs/job-contract.md`.

## ADR-016 — Identidade no Affinity
**Estado:** aceite. IDs em tags dos nós. IDs repetidos são cópias por registar. O documento identifica-se por UUID **e** caminho, porque Guardar Como repete o UUID.

## ADR-017 — Linguagem do motor
**Estado:** aceite. Python e `pypdfium2` em vez de C++/Rust: PDFium já compilado para Windows, sem compilador no PC do utilizador, e desempenho suficiente. Rever se um instalador único for requisito.

## ADR-018 — Transformação não é geometria
**Estado:** aceite. Mover, rodar ou escalar no Affinity soma-se à geometria nova da origem e não gera conflito. Editar os pontos de uma curva gera.

## ADR-019 — Juntar os fragmentos do Archicad
**Estado:** aceite. Uma planta A3 real traz 60 a 93 mil caminhos, quase todos traços de décimas de milímetro. O motor junta os que são opacos, do mesmo estilo, seguidos na ordem de pintura e a menos de 0,3 mm uns dos outros (72 689 → 10 427 objetos). A imagem mantém-se e uma alteração só afeta o objeto desse sítio. Custo: no Affinity seleciona-se o conjunto, não cada traço.

## ADR-020 — Tramas em linhas, o resto em imagem
**Estado:** aceite; altera o âmbito do "só no PDF". O Archicad grava as tramas simbólicas como padrão PDF, que o PDFium só mostra em imagem. Antes de ler, o motor repete o azulejo no conteúdo da página (com `pikepdf`), e a trama passa a linhas editáveis. O que não tem equivalente (fotografias, gradientes, máscaras, texto cortado) entra como retângulo preenchido com um PNG, no seu lugar da ordem de pintura. O que está fora do recorte ou da folha ignora-se. Só os modos de fusão ficam no PDF, porque dependem do que está por baixo. Custo: mais uma dependência, com pacotes prontos para Windows.

## ADR-021 — Ver antes de aplicar, e respostas para agentes
**Estado:** aceite. Ideias aproveitadas do projeto CLI-Anything, sem código dele nem dependência: pré-visualização feita a partir do PDF verdadeiro, respostas em JSON e um `SKILL.md` que ensina um agente a usar os comandos. Um agente pode ler o estado e registar decisões, mas não aplica nada no Affinity: a sincronização continua manual.

## ADR-022 — Juntar as palavras e as linhas de cada texto
**Estado:** aceite. O Archicad escreve cada palavra em separado no PDF. O motor junta duas palavras quando, pela largura real das letras, estão a zero, um ou dois espaços exatos, e duas linhas quando têm o mesmo alinhamento e uma distância constante de 0,9 a 1,6 alturas de letra; sempre com o mesmo estilo e seguidas na ordem de pintura. Num Layout A2 real: 898 textos → 170, com a mesma imagem no Affinity. Custos: uma linha que muda atualiza o texto inteiro, e uma edição local do texto entra em conflito pelo conjunto. Nos projetos anteriores, a primeira palavra fica com o texto completo e as outras saem; as que tiverem edições locais ficam em conflito.

## ADR-023 — Uma janela, e o PDF é que manda
**Estado:** aceite; substitui os dois `.bat`. No primeiro teste de um utilizador em Windows, exportar o PDF de novo não bastava: era preciso voltar a entregá-lo ao motor, e nada o dizia. O motor passa a guardar de onde veio cada PDF e a lê-lo quando muda, em segundo plano e antes de cada plano. A pasta de trabalho é fixa, `<utilizador>/GraphicSync`, porque o script a consegue descobrir e só essa precisa de autorização no Affinity. A janela é em Tk: vem com o Python, sem mais dependências nem servidor local. O Affinity continua a mandar: nada é aplicado sem o utilizador executar o script. Custo: o projeto deixa de viajar com a pasta dos PDFs.

## ADR-024 — O script do Affinity é um carregador
**Estado:** aceite. A Biblioteca não deixa substituir um script com o mesmo nome, e cada versão obrigava a apagar e importar. O `.afscript` passa a ter só o `loader.js`, que faz `require` do `graphicsync.js` mantido pelo programa em `<utilizador>/GraphicSync`. O Affinity documenta esta via nas Configurações ("os scripts também podem importar módulos desses locais"). A geração de código a partir de texto continua desligada. Custo: quem puder escrever nessa pasta pode mudar o que o script faz; é a pasta do próprio utilizador.

## ADR-025 — Um só lugar para todos os projetos
**Estado:** aceite; substitui a pasta ao lado do `.pln`. O Affinity só deixa os scripts ler pastas autorizadas à mão, e cada projeto pedia uma nova, fácil de confundir com a dos PDFs. Os projetos passam a subpastas de `<utilizador>/GraphicSync`, que se autoriza uma vez. Não se mistura nada: cada um tem a sua subpasta, e um nome repetido dá "(2)" ou uma pergunta. Escrever nas configurações do Affinity foi posto de lado: a autorização é uma proteção que deve ser dada pelo utilizador. Custo: copiar a pasta do `.pln` já não leva o projeto Graphic Sync atrás.

## ADR-026 — Atualizar pelas Releases do GitHub
**Estado:** aceite. O programa só pergunta qual é a última versão e só a instala depois de o utilizador aceitar. Exige o endereço deste repositório e o SHA-256 que o GitHub publica. A versão anterior é renomeada e só se apaga depois de a nova abrir. Sem assinatura digital, a confiança assenta na conta do GitHub: quem a controlar pode publicar uma versão. Publicar: etiqueta `vX.Y.Z` igual à versão do programa.

## ADR-027 — O fundo é uma camada de cada folha
**Estado:** aceite. O SDK 3.3.4 só deixa escolher a transparência da página ao criar o documento (FACT). O documento novo nasce transparente e o branco é um retângulo trancado, por baixo de tudo, dentro da folha: liga-se e desliga-se em qualquer altura e cada folha tem o seu. Tem marca própria (`graphicsync.background`) e o motor não o conhece, por isso nunca entra nas comparações. Num documento que já existia, o normal é não o pôr, para não tapar o trabalho do utilizador.

## ADR-028 — Um grupo por vista do Archicad
**Estado:** aceite. O PDF não separa as vistas. O Add-On envia o nome e a moldura de cada Drawing (`drawings` no job) e o motor atribui-lhe um troço seguido da ordem de pintura, por isso agrupar nunca muda o aspeto. Em 19 folhas reais (até 34 625 objetos), todas as vistas ficaram separadas e nenhuma ficou com mais de um objeto fora da moldura (TESTED no 30). Uma delas (10 795 objetos, 3 vistas) foi colocada no Affinity 3.3.4: 0,02 % de píxeis diferentes do PDF. O `sortIndex` do Archicad não é a ordem de pintura (TESTED): deduz-se do PDF. Os títulos dos desenhos são pintados no fim de tudo: o que tiver o nome da vista e estiver junto da moldura passa para o grupo dela, na ordem de pintura, se nada pintado pelo meio lhe tocar. Nas folhas reais lidas, todos os títulos ficaram na sua vista (TESTED no 30).

O grupo tem a marca `graphicsync.view`. Um grupo desfeito não se refaz, e um nome mudado pelo utilizador mantém-se. Folhas colocadas antes não são agrupadas, para não mexer no trabalho feito.

## ADR-029 — Licença MIT
**Estado:** aceite, escolhida pelo utilizador em 28-12-2026. O autor é indicado como LaCoit. As licenças dos componentes incluídos no `.exe` são juntas por `tools/licencas.py` e publicadas com cada versão.

## ADR-030 — Os objetos ficam fora do manifesto
**Estado:** aceite; manifesto 0.6. Com 22 folhas reais, o manifesto tinha 290 MB e cada pedido do Affinity lia-o, validava-o e regravava-o inteiro. Os objetos passam para `.graphicsync/layouts/<layout>-<hash>.json`, um ficheiro por Layout, e só se lê o que está em causa. O nome traz o hash do conteúdo e o manifesto diz qual vale: o ficheiro novo é escrito antes do manifesto, por isso uma falha a meio deixa o estado anterior. Os antigos só se apagam quando nenhuma cópia de segurança do manifesto os pode usar. Um manifesto 0.5 é convertido na primeira gravação. Custo: versões anteriores do programa não leem o 0.6.

## ADR-031 — Uma sincronização é tudo ou nada pela marca, não pela posição
**Estado:** aceite. O histórico do Affinity guarda 1024 passos e deita fora os mais antigos (TESTED no 3.3.4), por isso uma posição guardada pode apontar para outro estado. Todas as folhas do plano recebem `graphicsync.pending` antes de qualquer alteração e perdem-na no fim: com um erro, anula-se até não haver nenhuma. As alterações vão em comandos compostos, para gastar poucos passos. Os comandos só valem na página ativa (TESTED): o script muda de página e volta à do utilizador.

## ADR-032 — Publicação com permissões mínimas
**Estado:** aceite. A compilação do `.exe` corre código de terceiros, por isso só pode ler o repositório; a Release é outra tarefa, que não o corre. As dependências do `.exe` estão fixas por versão e SHA-256 em `tools/windows/requisitos-exe.txt`.

## ADR-033 — Atualizar tudo num botão, com o Archicad a fechar-se a pedido
**Estado:** aceite, pedido pelo utilizador em 29-12-2026. Um Add-On carregado não se troca com segurança; é o programa, e não o Add-On, que faz a troca. Pede ao Archicad que feche com a mensagem normal do Windows (`WM_CLOSE`), espera, troca o `.apx` e reabre-o. Nunca o termina à força: se o utilizador cancelar a gravação, nada muda. Enquanto o Archicad tiver uma janela aberta por cima ou estiver a publicar, o pedido espera.

O Add-On (carregado no arranque, `APIAddon_Preload`) escreve em `<utilizador>/GraphicSync/.archicad/<pid>.json` onde está o Archicad, o próprio Add-On e o `.pln` aberto. Com isso reabre-se o projeto certo e troca-se o Add-On onde ele estiver. Para trocar noutra pasta com permissão de administrador, o programa só aceita um ficheiro que já exista e se chame `GraphicSync.apx`.

Cada compilação dá um ficheiro diferente, mesmo com o mesmo código. Por isso o `.apx` traz a marca `GraphicSync-AddOn-<hash das fontes>`, e é ela que se compara.

## ADR-034 — Apagar um projeto é pô-lo na Reciclagem
**Estado:** aceite, pedido pelo utilizador em 29-12-2026. A pasta do projeto também guarda os `.af`, que são trabalho do utilizador: por isso vai para a Reciclagem inteira, ou não vai nada (um ficheiro aberto impede tudo). Só se apagam pastas criadas pelo Graphic Sync, isto é, dentro de `<utilizador>/GraphicSync` ou com o nome `GraphicSync`; outra que tenha sido adicionada sai só da lista.

## ADR-035 — O Archicad diz que projeto se mostra
**Estado:** aceite, pedido pelo utilizador em 31-12-2026. O motor cruza o `.pln` que o Add-On diz estar aberto com o `addon-project-id.txt` de cada pasta. Só esse projeto é proposto; os outros ficam escondidos, com forma de os ver. Sem Archicad aberto fica o último; sem informação nenhuma (só PDFs, sem Add-On), veem-se todos. Um documento do Affinity continua a ser de um só projeto. As folhas colocam-se uma a uma, para uma falha não deitar fora as outras.

## ADR-036 — O progresso é mostrado pelo programa, não pelo Affinity
**Estado:** aceite, 01-01-2027. O SDK do Affinity só tem janelas modais, que param o script. O script escreve `progress.json` entre passos e o programa mostra-o numa janela sempre por cima. Os objetos criam-se em bocados (pelo menos 500, no máximo uns 20) para a percentagem avançar; a ordem não muda. O tempo que o Affinity leva depois de o script acabar não se mede, e a janela diz isso.
