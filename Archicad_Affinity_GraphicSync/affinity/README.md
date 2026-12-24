# Script do Affinity — Graphic Sync

Põe Layouts do Archicad num documento Affinity como objetos editáveis e atualiza só o que mudou. O que o utilizador desenhou, moveu, pintou ou apagou fica como está.

**Estado:** testado no Affinity 3.3.4.5118 em Linux/Wine, com PDFs sintéticos e com Layouts publicados pelo Archicad 30, incluindo o ciclo completo com um Layout A2 criado de raiz (4445 objetos): colocar, editar no Affinity, mudar no Archicad, publicar e sincronizar. O PDF do Archicad pode trazer cada palavra como um texto separado; mover um título pode exigir selecionar várias palavras. **Falta** testar em Windows.

## Instalar (uma vez)

1. No Affinity: **Configurações > Scripts**.
   - ligar *Ativar scripts do Affinity*;
   - em *Acesso ao sistema de arquivos*, **Adicionar** a pasta onde estão os projetos (a que contém o `.pln` e a pasta `GraphicSync`).
2. **Janela > Scripts > Biblioteca de scripts**. No ícone de lista à direita da categoria *Padrão*, **Importar script...** e escolher `GraphicSync.afscript`.
3. Na primeira execução o Affinity avisa que o script não é confiável, como faz com todos os importados: **Confiar e executar**. O código é o de `graphicsync.js`, que pode ser lido antes.

O script traz a permissão de aceder a ficheiros e nenhuma outra (nem rede, nem Canva IA). Não usar *Importar scripts...* do menu do painel: esse só aceita categorias (`.afscripts`).

Para atualizar: botão direito em *Graphic Sync* > **Excluir script...** e importar o novo. Em alternativa, colar `graphicsync.js` num script novo do Editor, com *Acessar o sistema de arquivos* ligado antes nas Configurações.

## Usar

1. Abrir o motor: arrastar a pasta `GraphicSync` do projeto para `engine/iniciar.bat`. Deixar a janela aberta.
2. Publicar no Archicad (sem o Add-On: arrastar o PDF para `engine/importar.bat`).
3. No Affinity, com o documento **guardado**: **Janela > Scripts > Biblioteca de scripts**, botão direito em *Graphic Sync* > **Executar script**.
4. Na primeira vez, escolher o `graphicsync.manifest.json` do projeto. Depois o documento lembra-se.
5. Escolher a ação, ler o resumo e confirmar. Guardar o documento.

| Ação | O que faz |
|---|---|
| Sincronizar este documento | Atualiza todas as instâncias do documento |
| Ver o que vai mudar (imagem) | Abre a folha noutro separador, com as alterações marcadas a cores. Não altera nada |
| Colocar: *Layout* | Cria uma instância nova desse Layout, numa camada própria |
| Registar cópia (da seleção) | Depois de duplicar uma instância à mão: dá-lhe identidade própria |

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

Os conflitos resolvem-se na linha de comandos: `engine/README.md`.

## Limites

- Fotografias, gradientes, máscaras e recortes complexos entram como imagem: podem mover-se e receber efeitos, mas não se editam por dentro.
- Os modos de fusão ficam só no PDF. O resumo avisa; o PDF em `exports/` pode ser colocado por baixo, à mão.
- As imagens estão na pasta `GraphicSync`: se o script não as puder abrir, nada é alterado.
- Se o tipo de letra não estiver instalado, é usada a Arial e aparece um aviso.
- Uma planta A3 real (10 393 objetos) demorou 1 min 45 s a colocar, em Wine.

## Gerar o `GraphicSync.afscript`

Só o Affinity o cria. Depois de mudar `graphicsync.js`: guardar o código na Biblioteca com o nome *Graphic Sync*, só com a permissão *Sistema de arquivos*, botão direito > **Exportar script...** e substituir o ficheiro. O teste em Node falha enquanto estiver desatualizado.

## Testes

```text
node --test affinity/tests/pure.test.js
python affinity/tests/run_in_affinity.py
```

O segundo precisa do Affinity aberto, com **Configurações > Protocolo de contexto do modelo** ligado, e de `pip install numpy pillow`. Cria documentos `graphicsync-teste*.af` na Área de Trabalho e substitui os que tiverem esse nome. Correr em Windows é o teste que falta.
