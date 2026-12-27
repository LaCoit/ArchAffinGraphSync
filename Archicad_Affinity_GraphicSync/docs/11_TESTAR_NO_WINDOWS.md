# Testar no Windows

O guia que vai no pacote é `tools/windows/COMECAR-AQUI.html`: preparar, colocar, atualizar e o que fazer se algo falhar. Este ficheiro tem só a lista do que falta confirmar em Windows, com cópias e nunca com o projeto original.

| Fazer | Certo se |
|---|---|
| Adicionar um PDF na janela | aparece "Pronta a colocar no Affinity" |
| Duplo clique em *Graphic Sync* no Affinity | propõe a folha e cria o documento com o tamanho dela |
| Mover um texto, mudar uma cor, desenhar por cima; exportar o PDF por cima com outra alteração | a janela diz "Há alterações" |
| Duplo clique em *Graphic Sync* > OK | a alteração do Archicad aparece e o trabalho feito no Affinity fica |
| Repetir | "Está tudo em dia" |
| Mudar no Affinity e no Archicad o mesmo texto | aparece em **Decidir...** e cada botão faz o que diz |
| `GraphicSync\<projeto>\.graphicsync\backups\affinity` | tem uma cópia do documento |

Sem o pacote, a partir do código-fonte: instalar o Python 3.11 ou mais recente e abrir `engine\Graphic Sync.bat`.
