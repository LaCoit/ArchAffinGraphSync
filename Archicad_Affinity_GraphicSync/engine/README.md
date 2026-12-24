# Motor — Graphic Sync

Lê os PDFs dos Layouts, reconhece cada objeto entre versões e calcula o que mudar no Affinity. Python 3.11+, PDFium e pikepdf.

## Windows

Arrastar a pasta `GraphicSync` do projeto para `iniciar.bat`. A primeira vez instala o necessário na pasta `.venv`, ao lado. Só precisa de [Python](https://www.python.org/downloads/) 3.11 ou mais recente.

Sem o Add-On: arrastar os PDFs dos Layouts para `importar.bat`. O projeto é criado na pasta `GraphicSync`, ao lado dos PDFs, e o nome do ficheiro identifica o Layout.

Primeira experiência, passo a passo: `docs/11_TESTAR_NO_WINDOWS.md`.

## Comandos

`python -m pip install ./engine` instala o comando `graphicsync`. `PROJETO` é a pasta `GraphicSync`.

| Comando | Para quê |
|---|---|
| `run PROJETO` | Fica à espera do Archicad e do Affinity (é o que o `iniciar.bat` faz) |
| `import PROJETO planta.pdf --name "Planta piso 1"` | Usar **sem o Add-On**: um PDF de uma página, publicado à mão. Usar sempre o mesmo nome para o mesmo Layout |
| `status PROJETO` | Layouts, instâncias, alterações locais, conflitos e respetivos IDs |
| `resolve PROJETO INSTÂNCIA OBJETO --keep local` ou `source` | Decidir um conflito. Se o objeto saiu do Archicad, `source` apaga-o; sem decisão, fica |
| `reset PROJETO INSTÂNCIA OBJETO [--property ...]` | Voltar à versão do Archicad |
| `restore PROJETO INSTÂNCIA OBJETO` | Trazer de volta um objeto apagado no Affinity |
| `detach PROJETO INSTÂNCIA` | Deixar de sincronizar uma instância |
| `accept-ambiguous PROJETO LAYOUT` | Aceitar o PDF atual quando o motor não sabe que objeto é qual |
| `rollback PROJETO` | Repor o manifesto anterior (não mexe no Affinity) |
| `changes PROJETO [--images PASTA]` | Ver o que a próxima sincronização traz, com uma imagem por instância |
| `compare ANTIGO.pdf NOVO.pdf [--image dif.png]` | Ver o que mudou entre dois PDFs, sem alterar o projeto |
| `validate MANIFESTO` | Validar um manifesto |

Todos, menos o `run`, aceitam `--json`, para serem usados por outros programas. Um erro sai como `{"error": {"code", "message"}}`, com código de saída 2.

Nas imagens: verde `+` novo, laranja `~` alterado, vermelho `-` apagado, roxo `!` conflito.

Com o Claude Code aberto neste repositório, a skill `graphicsync` permite perguntar, por exemplo, "o que mudou na planta do piso 1?".

## O que fica na pasta do projeto

- `graphicsync.manifest.json`: estado aceite. Não editar.
- `exports/`: último PDF aceite de cada Layout e, em `exports/images/`, as imagens que o script põe no documento.
- `.graphicsync/backups/`: últimas 30 versões do manifesto; em `affinity/`, as últimas 10 de cada documento, tal como estava **guardado** antes de cada plano com alterações.
- `.staging/`: publicações por tratar. As recusadas ficam lá com `job.failed.json`.

## Testes

A partir de `engine/`: `python -m unittest discover -s tests -t .`
