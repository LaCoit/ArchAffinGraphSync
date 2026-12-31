# Script do Affinity — Graphic Sync

Põe Layouts do Archicad num documento Affinity como objetos editáveis e atualiza só o que mudou. O que o utilizador desenhou, moveu, pintou ou apagou fica como está.

**Estado:** testado no Affinity 3.3.4.5118 em Linux/Wine, com PDFs sintéticos e com Layouts publicados pelo Archicad 30, incluindo o ciclo completo com um Layout A2 criado de raiz (4445 objetos): colocar, editar no Affinity, mudar no Archicad, publicar e sincronizar. **Falta** testar em Windows.

## Instalar (uma vez)

1. No Affinity: **Configurações > Scripts**.
   - ligar *Ativar scripts do Affinity*;
   - em *Acesso ao sistema de arquivos*, **Adicionar** a pasta `C:\Users\<nome>\GraphicSync` (a janela do Graphic Sync tem um botão para copiar o caminho). Um projeto que esteja noutra pasta precisa da mesma autorização.
2. **Janela > Scripts > Biblioteca de scripts**. No ícone de lista à direita da categoria *Padrão*, **Importar script...** e escolher `GraphicSync.afscript`.
3. Na primeira execução o Affinity avisa que o script não é confiável, como faz com todos os importados: **Confiar e executar**. O código é o de `graphicsync.js`, que pode ser lido antes.

O script traz a permissão de aceder a ficheiros e nenhuma outra (nem rede, nem Canva IA). Não usar *Importar scripts...* do menu do painel: esse só aceita categorias (`.afscripts`).

Só se importa uma vez: o que fica na Biblioteca é um carregador, e o código atualiza-se com o programa (ADR-024). Em alternativa, colar `graphicsync.js` num script novo do Editor, com *Acessar o sistema de arquivos* ligado antes nas Configurações.

## Usar

1. Na janela do Graphic Sync, **Adicionar PDF...** (uma vez por folha). Deixar o programa aberto.
2. No Affinity: **duplo clique** em *Graphic Sync*, na Biblioteca de scripts.
3. Documento ainda sem folhas: escolher o projeto (só se houver dúvida), pôr o visto nas folhas e **OK**. Cada folha entra numa página nova com o tamanho dela, ou por cima na página atual; o documento novo é em RGB ou CMYK. Só se propõe o projeto aberto no Archicad.
4. Documento já com folhas: o script verifica logo se o PDF mudou, mostra o resumo e **OK** atualiza. Guardar o documento.

Para atualizar basta exportar o PDF por cima e repetir o passo 2.

| Ação, num documento já com folhas | O que faz |
|---|---|
| Atualizar | Atualiza todas as instâncias do documento |
| Ver primeiro o que muda (imagem) | Abre a folha noutro separador, com as alterações marcadas a cores. Não altera nada |
| Colocar folhas de *projeto*... | Uma, várias ou todas; cada uma numa página nova, ou por cima na atual |
| Colocar folhas de outro projeto, num documento novo... | Um documento só tem folhas de um projeto |
| Pôr/Tirar o fundo branco: *folha* | Mostra, esconde ou cria a camada **Fundo** dessa folha |
| Acertar para impressão (pretos e imagens) | Só aparece se houver folhas colocadas quando o documento ainda não era CMYK, ou por uma versão anterior à 0.15.2 (ver abaixo) |
| Registar cópia (da seleção) | Só aparece se houver cópias feitas à mão: dá-lhes identidade própria |

## Imprimir em CMYK

- Num documento CMYK, os pretos e cinzentos do Archicad entram só com tinta preta (K). Em RGB, o Affinity mandava o preto para a gráfica com as quatro tintas (C72 M68 Y67 K88), e as linhas finas e o texto podiam sair esborratados. TESTED no 3.3.4, exportando para PDF/X-4.
- As outras cores continuam em RGB e é o Affinity que as converte ao exportar, com o perfil do documento. O perfil é o que estiver nas configurações do Affinity: confirmar com a gráfica qual usa.
- Um cinzento dentro de uma imagem sai com as quatro tintas.
- As imagens entram no formato do documento (CMYK, 16 bits). Até à 0.15.1 não se viam nesses documentos, embora saíssem no PDF: **Acertar para impressão** trá-las de volta.
- Converter para CMYK um documento que já tem folhas não estraga nada. Depois disso, executar o script e escolher **Acertar para impressão**. O que tiver sido pintado à mão fica como está.

## O que acontece às alterações do utilizador

| No Affinity | Na sincronização seguinte |
|---|---|
| Mover, rodar ou escalar | Fica; a geometria nova aparece no sítio e tamanho do utilizador |
| Cor, traço, opacidade, texto, tipo de letra | Fica. Se a origem mudar **a mesma** propriedade, há conflito e nada muda nesse objeto |
| Apagar um objeto | Não volta. Para o ter outra vez, Ctrl+Z (ou, por linha de comandos, `graphicsync restore`) |
| Objetos novos dentro ou fora da camada | Nunca são tocados. Se estiverem dentro de um desenho apagado no Archicad, passam para a folha |
| Mover ou renomear o grupo de uma vista | Fica; o que é novo vai ter com ele. Um grupo desfeito não se refaz |
| Agrupar objetos | O grupo fica inteiro, mesmo que a ordem mude no Archicad |
| Formatar parte de um texto (cor, letra, expoente, sublinhado) | Conta como texto alterado: se o texto, a cor ou a letra mudarem no Archicad, há conflito |
| Tirar um objeto da camada da folha | Deixa de ser atualizado; o resumo diz quantos são |
| Converter em curvas ou em imagem | Passa a ser do utilizador e deixa de ser atualizado |
| Pôr um objeto do Archicad dentro de outro | Deixa de ser atualizado; o resumo diz quantos são |
| Trancar camadas | Não impede a atualização |
| Apagar uma vista inteira | Não volta, salvo se mudar tanto no Archicad (outra escala) que os objetos sejam outros |
| Mover a folha inteira, pela camada ou com Ctrl+A | Fica onde a pôs, e o que é novo aparece junto. O **Fundo** está trancado: com Ctrl+A fica para trás; *Tirar* e *Pôr o fundo branco* leva-o para o sítio |
| Duplicar um objeto (Ctrl+J) | O original e o duplicado deixam de ser atualizados até se apagar um deles |
| Duplicar a camada (Ctrl+J) | Ambas ficam paradas até se usar *Registar cópia* |
| Copiar a folha para outro documento | O script pergunta se passa a ser sincronizada em separado |
| Guardar Como | O script pergunta se é o mesmo documento ou uma cópia |
| Ctrl+Z depois de sincronizar | Pode ser preciso repetir; se ficar a meio, o script completa a anulação na execução seguinte. Se já trabalhou depois disso, pergunta primeiro |

As marcas da imagem ficam nas posições do Archicad, mesmo que o utilizador tenha movido os objetos no Affinity.

Os conflitos decidem-se no botão **Decidir...** da janela do Graphic Sync.

## Limites

- O título de um desenho rodado no Layout fica solto na folha, fora do grupo da vista.
- Fotografias, gradientes, máscaras e recortes complexos entram como imagem: podem mover-se e receber efeitos, mas não se editam por dentro.
- Os modos de fusão ficam só no PDF. O resumo avisa; o PDF em `exports/` pode ser colocado por baixo, à mão.
- As imagens estão na pasta `GraphicSync`: se o script não as puder abrir, nada é alterado.
- Se o Layout mudar de formato (A4 para A3), o Fundo acompanha-o, mas a página do documento não: muda-se em *Configuração do documento*. O resumo avisa.
- Se o tipo de letra não estiver instalado, é usada a Arial e aparece um aviso.
- Se a Área de Trabalho do Windows estiver noutro disco (`D:\Desktop`), o script não encontra a pasta `GraphicSync`.
- Uma planta A3 real (10 393 objetos) demorou 1 min 45 s a colocar, em Wine.
- A maior folha experimentada (16 713 objetos) demorou 4 min 30 s a colocar, em Wine. O script é a parte menor (2,8 s de 19 s numa folha de 4555 objetos): o resto é o Affinity a digerir o documento, e convém esperar sem clicar.

## Gerar o `GraphicSync.afscript`

Só o Affinity o cria. Só é preciso se mudar o `loader.js` (o `graphicsync.js` segue com o programa): guardar o código na Biblioteca com o nome *Graphic Sync*, só com a permissão *Sistema de arquivos*, botão direito > **Exportar script...** e substituir o ficheiro. O teste em Node falha enquanto estiver desatualizado.

## Testes

```text
node --test affinity/tests/pure.test.js
python affinity/tests/run_in_affinity.py
```

O segundo precisa do Affinity aberto, com **Configurações > Protocolo de contexto do modelo** ligado, e de `pip install numpy pillow`. Cria documentos `graphicsync-teste*.af` na Área de Trabalho e substitui os que tiverem esse nome. Correr em Windows é o teste que falta.
