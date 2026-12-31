# Testes por fazer no Windows

Para o utilizador, com cópias de projetos. Marcar com a data e a versão. Em 29-12-2026 o utilizador confirmou que, tirando o 10, ainda não fez nenhum com as últimas versões: começa na 0.16.0.

| # | Fazer | Certo se | Resultado |
|---|---|---|---|
| 1 | Abrir `GraphicSync.exe` | a janela abre | |
| 2 | **Archicad... > Instalar**, com o Archicad fechado | o menu Graphic Sync aparece no Archicad | |
| 3 | Importar o script novo no Affinity (última vez) e autorizar `<utilizador>\GraphicSync` | duplo clique em Graphic Sync mostra as folhas | |
| 4 | **Enviar folhas para o Affinity...** com um Publisher Set qualquer | o programa abre sozinho e lista as folhas | |
| 5 | Colocar uma folha, mexer no Affinity, mudar no Archicad, enviar e atualizar | muda só o que mudou; o trabalho feito no Affinity fica | |
| 6 | O mesmo com um segundo projeto | não pede outra pasta no Affinity | |
| 7 | Exportar um PDF para a pasta `PDF` de um projeto | aparece na janela sem o adicionar | |
| 8 | Folha A0 real | coloca e atualiza | |
| 9 | Quando houver versão nova: **Atualizar tudo**, com o Archicad aberto num projeto | o programa e o Archicad fecham e reabrem, o Archicad no mesmo projeto | |
| 10 | Fechar e abrir o Affinity depois de autorizar a pasta | a pasta continua em Configurações > Scripts e o script não a volta a pedir | sim, 28-12-2026, 0.11.0 (dito pelo utilizador) |
| 11 | Com dois projetos, duplo clique em Graphic Sync no Affinity | cada folha da lista diz de que projeto é | |
| 12 | Colocar uma folha com fundo branco, tirá-lo e voltar a pô-lo | vê-se o xadrez da transparência e depois o branco | |
| 13 | Mover a folha inteira, acrescentar algo no Archicad e atualizar | o novo aparece no sítio certo | |
| 14 | Enviar do Archicad uma folha com várias vistas e colocá-la | um grupo com o nome de cada vista | |
| 15 | Mover uma vista no Affinity, mudar algo nela no Archicad e atualizar | a mudança aparece na vista, no sítio novo | |
| 16 | Enviar uma folha com uma vista de nome com acentos ("Alçado Sul") | o grupo no Affinity tem o nome certo | |
| 17 | Enviar uma folha com um desenho rodado no Layout | os objetos dele ficam no grupo da vista | |
| 18 | Um documento com duas páginas, uma folha em cada: atualizar | as duas ficam atualizadas | |
| 19 | Colocar uma folha num documento novo em CMYK | as cores aparecem normais no ecrã e as imagens (logótipo) veem-se | |
| 20 | Num documento CMYK já com folhas: **Acertar para impressão** | os pretos e as imagens ficam certos; o que foi pintado à mão não muda | |
| 21 | Exportar em PDF/X-4 e imprimir uma prova | linhas finas e texto nítidos | |
| 22 | No Archicad, com alterações por guardar: **Graphic Sync > Procurar atualizações...** | se o Add-On mudou, pergunta se quer guardar, fecha e reabre no mesmo projeto | |
| 23 | **Projetos... > Apagar projeto...** num projeto de teste | a pasta aparece na Reciclagem e os outros projetos ficam | |
| 24 | Guardar tudo, fechar o Archicad, o Affinity e o Graphic Sync, desligar o computador e continuar noutro dia | o programa mostra os mesmos projetos e folhas, com o estado em que estavam; ao abrir o `.af`, a folha continua ligada e os retoques estão lá | |
| 25 | Depois do 24: mudar algo no Archicad, enviar e atualizar | atualiza a folha que já lá estava, sem a colocar de novo nem perder retoques | |
| 26 | Exportar um PDF com o Graphic Sync fechado e abri-lo só depois | dá pela mudança sozinho e diz que há alterações | |
| 27 | Desligar o computador com decisões por tomar | no dia seguinte continuam lá, por decidir | |
| 28 | (depois de feita a tarefa A do plano) Com dois projetos no programa e um aberto no Archicad: enviar e ir ao Affinity | só aparecem as folhas do projeto aberto | |
| 29 | (idem) Abrir o outro projeto no Archicad | a lista passa a ser a desse; os ficheiros do primeiro continuam na pasta | |
| 30 | (idem) Com dois projetos abertos no Archicad: duplo clique em Graphic Sync no Affinity | pergunta primeiro o projeto e depois mostra só as folhas dele | |
| 31 | (depois de feita a tarefa A2) Escolher 3 de 5 folhas e colocá-las; repetir com todas | entram todas de uma vez, cada uma na sua página e com o seu tamanho | |
| 32 | (idem) Num documento com uma folha, juntar outra numa página nova | a página nova tem o tamanho da folha e a anterior não muda | |
| 33 | (idem) O mesmo, mas por cima | fica na página atual, por cima da outra | |
| 34 | (idem) Mudar algo em várias dessas folhas no Archicad e atualizar | todas as páginas ficam atualizadas, com os retoques | |

O teste 10 não se consegue fazer em Wine: o Affinity fica preso ao fechar e não grava as definições.
