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

Para atualizar: botão direito em *Graphic Sync* > **Excluir script...** e importar o novo. Em alternativa, colar `graphicsync.js` num script novo do Editor, com *Acessar o sistema de arquivos* ligado antes nas Configurações.

## Usar

1. Na janela do Graphic Sync, **Adicionar PDF...** (uma vez por folha). Deixar o programa aberto.
2. No Affinity: **duplo clique** em *Graphic Sync*, na Biblioteca de scripts.
3. Documento ainda sem folhas: escolher a folha e **OK**. O script cria um documento com o tamanho dela, ou coloca-a no que estiver aberto.
4. Documento já com folhas: o script verifica logo se o PDF mudou, mostra o resumo e **OK** atualiza. Guardar o documento.

Para atualizar basta exportar o PDF por cima e repetir o passo 2.

| Ação, num documento já com folhas | O que faz |
|---|---|
| Atualizar | Atualiza todas as instâncias do documento |
| Ver primeiro o que muda (imagem) | Abre a folha noutro separador, com as alterações marcadas a cores. Não altera nada |
| Colocar também: *folha* | Cria uma instância nova dessa folha, numa camada própria |
| Registar cópia (da seleção) | Só aparece se houver cópias feitas à mão: dá-lhes identidade própria |

## O que acontece às alterações do utilizador

| No Affinity | Na sincronização seguinte |
|---|---|
| Mover, rodar ou escalar | Fica; a geometria nova aparece no sítio e tamanho do utilizador |
| Cor, traço, opacidade, texto, tipo de letra | Fica. Se a origem mudar **a mesma** propriedade, há conflito e nada muda nesse objeto |
| Apagar um objeto | Não volta (repor: `graphicsync restore`) |
| Objetos novos dentro ou fora da camada | Nunca são tocados |
| Duplicar a camada (Ctrl+J) | Ambas ficam paradas até se usar *Registar cópia* |
| Guardar Como | O script pergunta se é o mesmo documento ou uma cópia |
| Ctrl+Z depois de sincronizar | Pode ser preciso repetir; se ficar a meio, o script completa a anulação na execução seguinte |

As marcas da imagem ficam nas posições do Archicad, mesmo que o utilizador tenha movido os objetos no Affinity.

Os conflitos decidem-se no botão **Decidir...** da janela do Graphic Sync.

## Limites

- Fotografias, gradientes, máscaras e recortes complexos entram como imagem: podem mover-se e receber efeitos, mas não se editam por dentro.
- Os modos de fusão ficam só no PDF. O resumo avisa; o PDF em `exports/` pode ser colocado por baixo, à mão.
- As imagens estão na pasta `GraphicSync`: se o script não as puder abrir, nada é alterado.
- Se o tipo de letra não estiver instalado, é usada a Arial e aparece um aviso.
- Uma planta A3 real (10 393 objetos) demorou 1 min 45 s a colocar, em Wine.

## Gerar o `GraphicSync.afscript`

Só o Affinity o cria. Só é preciso se mudar o `loader.js` (o `graphicsync.js` segue com o programa): guardar o código na Biblioteca com o nome *Graphic Sync*, só com a permissão *Sistema de arquivos*, botão direito > **Exportar script...** e substituir o ficheiro. O teste em Node falha enquanto estiver desatualizado.

## Testes

```text
node --test affinity/tests/pure.test.js
python affinity/tests/run_in_affinity.py
```

O segundo precisa do Affinity aberto, com **Configurações > Protocolo de contexto do modelo** ligado, e de `pip install numpy pillow`. Cria documentos `graphicsync-teste*.af` na Área de Trabalho e substitui os que tiverem esse nome. Correr em Windows é o teste que falta.
