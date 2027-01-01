# Plano em curso

Ponto de retoma. Atualizar no fim de cada passo, com commit e push. Ramo: `exe`.

## Lista de afazeres
Quando o utilizador perguntar "o que há para fazer?", mostrar esta lista. Nada aqui começa sem o aval dele. A ordem é uma proposta, exceto no que diz "só depois".

| | O quê | Estado |
|---|---|---|
| A | **Erro:** o Affinity mostra folhas de outros projetos. Mostrar só as do projeto aberto no Archicad; com vários abertos, escolher primeiro o projeto | feito em 31-12-2026 (ADR-035), por publicar; falta provar com o Archicad verdadeiro (testes 28 a 30) |
| A2 | Colocar várias folhas de uma vez, e escolher entre pôr por cima ou criar uma página nova | feito em 31-12-2026, por publicar (testes 31 a 34) |
| **G** | **Progresso da importação:** saber se ainda está a trabalhar, em que folha vai e quanto falta | feito em 01-01-2027 (ADR-036), por publicar; falta ver no Windows |
| B | Fechar tudo, desligar e retomar o trabalho noutro dia | feito em 31-12-2026: resumo ao abrir; falta o ciclo real com o PC desligado (testes 24 a 27) |
| **H** | **Falha relatada:** colocar 2 folhas de uma vez não integrou as duas | por verificar (relatado em 01-01-2027); **primeiro a ver quando houver aval** |
| I | Atualizar o documento no Affinity ao exportar no Archicad (sem temporizador) | por fazer, à espera do aval; ver H primeiro (pedido em 01-01-2027) |
| J | Analisar o que sai do Archicad: controlar o que entra e o que não, sem duplicados; avisos de "objetos por resolver" logo na importação | por fazer, à espera do aval; ver com H (pedido em 01-01-2027) |
| K | Ficheiros mais leves no Affinity e no PDF final, sem perder qualidade | por fazer, à espera do aval (pedido em 01-01-2027) |
| L | Camadas e fundo mais simples | **a estudar / a decidir** (pedido em 01-01-2027); não é para fazer sem decisão |
| F | Escolher o DPI (150, 300 ou 600) ao colocar, na janela do script, junto de RGB/CMYK; 300 por defeito | por fazer, à espera do aval (pedido em 01-01-2027) |
| C | Testes do utilizador no Windows | `13_TESTES_POR_FAZER.md` |
| D | Ligação a uma IA por MCP, fase 1 (só consultar) | só depois de C; ver a secção |
| E | Photoshop: dois PDFs de ensaio, "antes" e "depois", para um colega | por começar; ver a secção |

## Fases já feitas
Pedido (27-12-2026): menos ficheiros e menos passos. Ordem aprovada pelo utilizador.

| Fase | O quê | Estado |
|---|---|---|
| 0 | Testar no Affinity se um script pequeno pode carregar o código atual da pasta `<utilizador>/GraphicSync` (acaba com apagar e importar de novo) | feito: `require(caminho)` funciona e não guarda cache; `eval` e `Function` são bloqueados (TESTED, Affinity 3.3.4 em Wine) |
| 1 | `GraphicSync.exe` único, sem instalador, com o script e o Add-On dentro; botões para guardar o script e instalar o Add-On | feito na 0.10.0 (instalar pelo botão só foi testado com um Archicad simulado) |
| 2 | Painel no Archicad: escolher qualquer Publisher Set existente (o nome fixo travou o utilizador no primeiro uso) e as folhas, com caixas de seleção; ligar o motor se estiver fechado; explicar que um `.pla` tem de ser guardado como `.pln` | feito na 0.10.0 e testado no Archicad 30 em Wine |
| 3 | Atualizações a partir das Releases do GitHub, só quando o utilizador aceita | feita (0.11.0); atualização provada no Windows do GitHub |
| 4 | Estrutura de pastas por projeto (PDF, Affinity...), sem misturar projetos; é o utilizador que guarda o `.af` na pasta Affinity. Resolver também a autorização por projeto no Affinity: o Add-On escreve ao lado do `.pln`, e cada projeto pede uma pasta nova | feita (0.11.0); provada no Archicad e no Affinity em Wine |

Testes do utilizador por fazer: `13_TESTES_POR_FAZER.md`.

Enviar um pacote ao utilizador no fim de cada fase.

## Notas
- 0.9.0 funcionou no Windows do utilizador (teste curto). O Add-On também abre lá; recusou um `.pla`.

## Ideias do utilizador para depois (28-12-2026, por decidir)
- **Escolher o destino: Affinity ou Photoshop.** O destino seria escolhido por projeto. O motor e o Add-On servem para os dois; seria preciso um plugin próprio para o Photoshop. Primeiro passo: um ensaio pequeno no Photoshop.
- **Fundo branco ou transparente:** feito na 0.12.0 (ADR-027).
- **Um grupo por vista do Archicad:** feito na 0.13.0 (ADR-028). O título anda com a vista desde a 0.14.0.

## Revisão completa (28-12-2026, 0.15.0)
Pedida pelo utilizador, com agentes: motor, script do Affinity, Add-On e publicação. Os erros confirmados foram corrigidos e têm teste. Ficou por provar:
- Área de Trabalho noutro disco: o carregador não encontra a pasta (corrigir obriga a importar o script outra vez).

Provado no Archicad 30 em Wine com o Add-On desta versão (28-12-2026): a moldura de um desenho rodado já inclui a rotação, e os objetos ficam no grupo da vista; nomes com acentos na vista e no `.pln` chegam certos. O título de um desenho rodado fica solto na folha.

Uma segunda revisão, por outro agente, encontrou um erro introduzido pela primeira (vista nova numa folha já colocada) e falhas na reparação de projetos: corrigidos, com testes no Affinity real e no motor.

## Segunda verificação (28-12-2026, 0.15.1)
Pedida pelo utilizador antes de começar o Photoshop.
- Corrigido e provado no Affinity real: folha movida com Ctrl+A, palavra com formatação própria, dpi mudado depois de colocar, Fundo quando a folha muda de formato, avisos que se repetiam.
- As sequências ao acaso (`affinity/tests/fuzz_in_affinity.py`) seguem agora o mesmo caminho do programa (`confirm_plan(late=True)` antes de planear).
- CMYK (pedido do utilizador, que imprime): verificado e corrigido depois da 0.15.1; grupo `press` do `run_in_affinity.py`.
- Por verificar: pranchetas (artboards) e imagens rodadas ou escaladas pelo utilizador.

## Photoshop (por começar)
- **Proposta (29-12-2026): sem plugin.** O motor escreve, numa pasta `Photoshop` do projeto, um PDF transparente por vista, sempre com o mesmo nome e o tamanho da folha. No Photoshop colocam-se uma vez como Objetos Inteligentes ligados (*Place Linked*); depois, *Update All Modified Content* traz a versão nova. Não depende da versão do Photoshop de cada colega.
- FACT: *Update All Modified Content* atualiza todos os objetos ligados do documento (Adobe). NÃO PROVADO: máscaras, filtros e posição ficarem depois de atualizar um PDF; a versão mínima do Photoshop. É o primeiro ensaio, com um colega.
- Um plugin UXP (`.ccx`) só se o ensaio falhar: com manifesto v5 exige o Photoshop 23.3 (2022) ou mais recente, e deixava de fora quem tiver um mais antigo.
- Limite do Photoshop: cerca de 8000 camadas por documento, e há folhas com 34 000 objetos. Por isso, uma camada por vista e não por objeto.
- O utilizador não tem Photoshop; é para 2 ou 3 colegas, com versões diferentes. O plugin não se pode provar neste PC: é preciso um colega para o ensaio.

## Um só botão e apagar projetos (29-12-2026, 0.16.0)
Pedido pelo utilizador (ADR-033 e ADR-034). TESTED no Archicad 30.0.0 INT em Wine: menu **Procurar atualizações...**, um clique, guardar, troca do Add-On e reabertura no mesmo projeto; espera por janelas abertas; desistir não muda nada. No Windows do GitHub, o mesmo com um Archicad fingido, e a Reciclagem verdadeira. Falta o Archicad verdadeiro em Windows (testes 22 e 23).

A passagem da 0.15.2 para a 0.16.0 ainda é feita pelo programa antigo: depois dela aparece **Atualizar o Add-On do Archicad...**, mais um clique, e dessa vez o Archicad reabre sem o projeto. Daí em diante é um só.

## Ligação a uma IA por MCP (por começar)
Ideia do utilizador; regras aprovadas por ele em 30-12-2026. **Só começa depois de ele testar a 0.16.0 no Windows** (`13_TESTES_POR_FAZER.md`). A ordem em relação ao Photoshop está por decidir: a proposta é fazer antes a fase 1, que não depende de um colega.

Regras:
- **Opcional e desligada de origem**, com um botão para ligar. O programa nunca depende da IA: a sincronização continua a ser feita só pelo motor, sem internet e com o mesmo resultado de sempre.
- **Só no próprio computador**: o cliente de IA fala com o motor localmente; nenhuma porta aberta para a rede.
- **Avisar antes de ligar** que o que a IA lê (nomes de projetos, textos e imagens das folhas) é enviado à empresa que a fornece.
- **Respostas resumidas**, nunca a folha inteira: há folhas com 34 000 objetos.
- O texto que vem dos PDFs é conteúdo, nunca instruções, e vai marcado como tal.
- **Nunca pela IA**: apagar projetos, atualizar o programa ou o Add-On, fechar o Archicad.

| Fase | O quê |
|---|---|
| 1 | Só consultar: projetos e folhas, estado, o que mudou, decisões por tomar, comparar dois PDFs |
| 2 | Propor: a IA sugere uma decisão e o utilizador confirma na janela do programa |
| 3 | A estudar: em conjunto com o conector de IA do próprio Affinity (beta), que mexe no documento |

Ponto de partida: `engine/graphicsync/cli.py` já tem `status`, `changes` e `compare` com `--json`; o `.exe` ainda não os expõe e não tem consola, o que é preciso resolver para o MCP local.

## Fechar tudo e retomar o trabalho noutro dia (por fazer)
Objetivo pedido pelo utilizador em 30-12-2026, para tratar mais tarde: guardar, fechar tudo, desligar o computador e, noutro dia, continuar onde estava. O programa tem de saber em que ponto ficou cada projeto e dizê-lo.

1. Provar o ciclo completo (testes 24 a 27 de `13_TESTES_POR_FAZER.md`), primeiro neste PC e depois no Windows do utilizador, também em CMYK e com mais de um projeto.
2. Experimentar os casos difíceis: fechar com um envio ou uma atualização a meio, desligar sem fechar o programa, `.af` por guardar, `.af` ou pasta mudados de sítio.
3. Ver se a janela chega para retomar. Hoje mostra o estado de cada folha; não mostra o último passo feito nem quando. A decidir com o utilizador: um resumo ao abrir ("ficou aqui; falta isto") por projeto.

Já se sabe (TESTED no Affinity, Wine): as marcas das folhas mantêm-se ao guardar e reabrir o `.af`. O ciclo inteiro, com o computador desligado pelo meio, não foi provado.

## Só o projeto aberto no Archicad (por fazer)
Problema encontrado pelo utilizador em 31-12-2026, no Windows (versão por confirmar): com um projeto aberto no Archicad, tentou levar as folhas dele para o Affinity e entrou uma página de um projeto antigo, de teste, que nem estava aberto.

**O que ele quer:** o sentido é Archicad → Affinity. O programa vê que projeto está aberto no Archicad e filtra tudo por ele, sozinho. As folhas dos outros projetos ficam **ocultas, não apagadas**. O que se envia do Archicad é exatamente o que aparece no Affinity.

**Escolher o projeto no script do Affinity (pedido em 31-12-2026):** com vários projetos abertos, o script mostra primeiro a lista de projetos; o utilizador escolhe aquele em que está a trabalhar e só depois vê as folhas, já filtradas por esse projeto. Com um só aberto, passa logo às folhas dele (proposta: menos um clique), com o nome do projeto à vista.

**Visto no código (só leitura, nada mudado):** `availableSheets` em `affinity/graphicsync.js` junta as folhas de todos os projetos de `folhas.json`, sem olhar para o Archicad. Falta reproduzir o caso dele, para saber se foi só a lista misturada ou se há outro erro.

**Já existe, desde a 0.16.0:** o Add-On escreve em `.archicad/<pid>.json` o `.pln` aberto, e cada pasta de projeto feita pelo Add-On diz de que `.pln` é (`addon-project-id.txt`). Falta o motor cruzar os dois e filtrar o `folhas.json` e a janela.

**Regra que não muda:** as folhas já colocadas num documento continuam a atualizar-se pelo projeto delas, mesmo que o Archicad tenha outro aberto.

A decidir com o utilizador quando avançar:
- Archicad fechado: mostrar o último projeto usado, ou todos? (proposta: o último, com "Mostrar todos")
- "Mostrar todos" na mesma lista de projetos, para chegar a um que não esteja aberto? (proposta: sim)
- Projetos só com PDFs adicionados à mão, sem Add-On: não se sabe de que `.pln` são. (proposta: ocultos com o Archicad aberto, mas acessíveis em "Mostrar todos")

## Várias folhas e páginas novas (por fazer, na mesma fase que "Só o projeto aberto no Archicad")
Pedido pelo utilizador em 31-12-2026.

**1. Escolher várias folhas de uma vez.** Hoje só se coloca uma por execução. Percurso pretendido, logo na primeira janela: projeto → folhas (uma, algumas ou **todas**) → colocar tudo de uma vez.

**2. Escolher onde entra uma folha nova.** Hoje, num documento que já tem folhas, a nova fica por cima da que lá está. Isso continua a ser possível, mas passa a haver escolha:
- **Numa página nova**, criada com as dimensões dessa folha;
- **Por cima**, na página atual, como agora.

As duas opções valem para o documento novo e para o que já tem folhas ("Colocar também").

**Visto no SDK do Affinity (existe; falta provar no 3.3.4):** `addPages`, `setSpreadSizeWithAnchor` (tamanho de cada página) e `addCheckBox` (caixas de seleção). **Visto no código:** `firstPlacement` e `update`, em `affinity/graphicsync.js`, usam uma lista em que só se escolhe uma folha.

A provar e a ter em conta:
- páginas de tamanhos diferentes no mesmo documento (A3 e A1, por exemplo), e documentos com páginas lado a lado;
- fundo e cor (CMYK) certos em cada página nova; atualizar depois todas as páginas de uma vez;
- muitas folhas: a janela tem de caber no ecrã, e uma folha grande demora minutos a colocar (4 min 30 s para 16 713 objetos, em Wine). Dizer antes o que vai demorar;
- se uma falhar a meio, as outras não se podem perder, e o utilizador tem de saber quais entraram;
- anular (Ctrl+Z) depois de colocar várias.

Decidido pelo utilizador em 31-12-2026:
- o que vem escolhido de início é **página nova**;
- ao colocar várias, **uma página para cada folha**, pela ordem do Archicad.
- **As duas opções têm de continuar sempre disponíveis** (reafirmado em 31-12-2026): página nova e **por cima**. Nenhuma mudança pode retirar o "por cima".

## Resolução (01-01-2027)
Hoje o documento novo é sempre criado a 300 DPI (`newDocument`, em `affinity/graphicsync.js`). A escolha é só para documentos novos; mudar o DPI depois, no Affinity, já é suportado. Testar em RGB e CMYK, com folhas grandes a 600.
Por estudar, sem promessa: a resolução das imagens que o Archicad mete no PDF (opções do Publisher Set); ver se o Add-On a consegue controlar.

## Progresso da importação (01-01-2027)
O utilizador importa "às cegas": não sabe se o Add-On ou o motor ainda estão a trabalhar. Pediu barra ou percentagem, de preferência dentro do Affinity.

Visto no SDK do Affinity: só há janelas modais (`runModal`), que param o script; não se encontrou barra de progresso. **A confirmar** com um ensaio antes de o dar por impossível (também se o Affinity redesenha a página enquanto o script corre).

Proposta:
1. Janela pequena do Graphic Sync, **sempre por cima do Affinity**: fase, "folha 2 de 5", barra e percentagem, e no fim "Pronto". O script escreve o progresso num ficheiro (`affinity/progress.json`) entre folhas e a cada grupo de objetos; o motor lê-o. Documentar em `specs/affinity-exchange.md`.
2. No Affinity, antes de começar: quantas folhas e quanto deve demorar.
3. No envio do Archicad, a mesma janela: "a ler a folha 3 de 5".

Medir primeiro que partes demoram (a espera depois de o script acabar é do próprio Affinity e pode não se conseguir medir).

## Várias folhas de uma vez (01-01-2027)
Relato do utilizador, no Windows: marcou 2 folhas no início (documento ainda sem folhas) e não entraram as duas; talvez uma tenha dado sinal. Não sabe se o Affinity ainda estava a processar, se voltou a correr o script ou a gravação interferiu. Passou a colocar uma a uma.
Por verificar: versão usada (a janela do progresso só existe desde a 0.18.0); reproduzir pelas janelas reais com documento novo, RGB e CMYK, e folhas pesadas; o que acontece se o script correr de novo ou se gravar a meio. Até agora só foi testado com folhas leves e pelo teste automático.

## Atualizar ao exportar (01-01-2027)
Só quando o utilizador exporta no Archicad; **nunca** de tempos a tempos (recusou o temporizador). O script manual fica como está.
Ideia: o motor, ao receber a publicação, manda o Affinity correr a atualização pela porta local do servidor MCP do Affinity (a que `affinity/tests/affinity_mcp.py` usa; ligada pelo utilizador nas definições). Não há IA nem nada sai do PC; não é a tarefa D.
Regras: desligado por defeito; só folhas já no documento; com conflitos não aplica e avisa; Affinity fechado: fica para a atualização manual; usar a janela do progresso. Avisar que a porta aberta serve qualquer programa local.
Por provar: no Windows; se o Affinity pede confirmação; documento errado à frente; utilizador a meio de um desenho.

## O que sai do Archicad (01-01-2027)
Relato: em 2 folhas acabadas de importar, **sem alterações**, apareceu "193 objetos por resolver ficaram como estavam" (número dado como exemplo). Suspeita por confirmar: a folha foi publicada outra vez e objetos repetidos ou sobrepostos não se conseguem emparelhar (`engine/graphicsync/matching.py`). Rever também como os Layouts são publicados e dar mais controlo sobre o que sai.

## Peso dos ficheiros (01-01-2027)
No Affinity, tramas e linhas vêm partidas em muitos objetos e há duplicados; o utilizador já não conseguiu imprimir PDFs na gráfica por serem demasiado grandes. Ideias: juntar linhas partidas, retirar duplicados exatos, simplificar tramas (um objeto ou imagem), opção "leve" para trabalhar; no fim, PDF com toda a qualidade e mesmo assim limpo. Medir primeiro com uma folha real do utilizador. Testar em CMYK.

**Erro visto no Windows (01-01-2027, captura):** "Nada foi alterado no documento. Maximum call stack size exceeded", ao colocar folhas. Não reproduzido: o limite de argumentos medido pela porta MCP fica entre 100 000 e 200 000, e uma folha de 12 000 objetos distintos já demora mais de 2 minutos em Wine. Retiradas as chamadas `push(...lista)` por precaução. Falta a linha exata (Janela > Scripts > Console de log).

## Camadas e fundo — A ESTUDAR / A DECIDIR (01-01-2027)
Relato: num documento com fundo branco próprio há dois brancos (o dele e o "Fundo" da folha) e pôr coisas por baixo dos desenhos é complicado.
Hoje já se pode: "Tirar o fundo branco: <folha>" na lista Ação, ou colocar com Fundo "Transparente".
Ideias, **ainda sem decisão do utilizador**: (1) em documento já com fundo, a folha vir transparente; (2) camada vazia "Por baixo" dentro de cada folha, atrás dos desenhos, que a atualização não toca.
