# Testar no Windows

Não precisa do Add-On nem do registo na Graphisoft: os PDFs publicam-se à mão. Usar cópias, nunca o projeto original.

## 1. Preparar (uma vez)

1. Instalar o [Python](https://www.python.org/downloads/) 3.11 ou mais recente.
2. Em https://github.com/LaCoit/ArchAffinGraphSync: **Code > Download ZIP**. Extrair tudo para uma pasta fixa, por exemplo `Documentos\ArchAffinGraphSync`.
3. Criar uma pasta de teste, por exemplo `Documentos\Teste`.
4. No Affinity, **Configurações > Scripts**: ligar *Ativar scripts do Affinity* e, em *Acesso ao sistema de arquivos*, **Adicionar** a pasta `Teste`.
5. **Janela > Scripts > Biblioteca de scripts**: no ícone de lista à direita de *Padrão*, **Importar script...** e escolher `affinity\GraphicSync.afscript`.

## 2. Primeira colocação

1. No Archicad, publicar um Layout em PDF, **só uma página**, para a pasta `Teste`: por exemplo `Planta.pdf`.
2. Arrastar `Planta.pdf` para `engine\importar.bat`. Deve dizer "Publicação aceite". Aparece a pasta `Teste\GraphicSync`.
3. Arrastar a pasta `GraphicSync` para `engine\iniciar.bat`. **Deixar essa janela aberta.**
4. No Affinity, criar um documento do tamanho da folha e **guardá-lo** em `Teste`.
5. **Janela > Scripts > Biblioteca de scripts**, botão direito em *Graphic Sync* > **Executar script**. Na primeira vez, **Confiar e executar**. Escolher `Teste\GraphicSync\graphicsync.manifest.json`.
6. Escolher **Colocar: Planta** e confirmar. Uma planta A3 grande pode demorar uns minutos. Guardar.

## 3. O teste que interessa

1. No Affinity: mover um texto, mudar a cor de uma parede, desenhar algo por cima. Guardar.
2. No Archicad: mudar outra coisa e publicar com o **mesmo nome** `Planta.pdf`. Arrastar de novo para `importar.bat`.
3. Executar o script e escolher **Ver o que vai mudar (imagem)**. Fechar a imagem e voltar ao documento.
4. Executar o script e escolher **Sincronizar este documento**.

| Confirmar | Certo se |
|---|---|
| Alteração do Archicad | aparece no Affinity |
| Texto movido, cor mudada, desenho por cima | continuam como os deixou |
| Repetir a sincronização | "Não há nada para atualizar" |
| `GraphicSync\.graphicsync\backups\affinity` | tem uma cópia do documento |

## Se algo falhar

| Mensagem | Fazer |
|---|---|
| "É preciso Python" | Instalar o Python e repetir |
| "Esperada 1 página por Layout" | Publicar um PDF por Layout |
| "o motor não respondeu" | Abrir `iniciar.bat` com a pasta `GraphicSync` deste projeto |
| "não tem acesso a essa pasta" | Juntar a pasta `Teste` nas Configurações > Scripts do Affinity |
| O Windows avisa que protegeu o PC | É por os `.bat` virem da Internet: *Mais informações > Executar mesmo assim* |

Para pedir ajuda: a mensagem, uma imagem da janela do `iniciar.bat` e, se o PDF foi recusado, o `job.failed.json` da pasta `GraphicSync\.staging`. Pode conter nomes do projeto: não o publicar.
