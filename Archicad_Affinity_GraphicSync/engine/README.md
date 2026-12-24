# Motor — Graphic Sync

Lê os PDFs dos Layouts, reconhece cada objeto entre versões e calcula o que mudar no Affinity. Python 3.11+, PDFium e pikepdf.

## Windows

Arrastar a pasta `GraphicSync` do projeto para `iniciar.bat`. A primeira vez instala o necessário na pasta `.venv`, ao lado. Só precisa de [Python](https://www.python.org/downloads/).

## Comandos

`python -m pip install ./engine` instala o comando `graphicsync`. `PROJETO` é a pasta `GraphicSync`.

| Comando | Para quê |
|---|---|
| `run PROJETO` | Fica à espera do Archicad e do Affinity (é o que o `iniciar.bat` faz) |
| `import PROJETO planta.pdf --name "Planta piso 1"` | Usar **sem o Add-On**: um PDF de uma página, publicado à mão. Usar sempre o mesmo nome para o mesmo Layout |
| `status PROJETO` | Layouts, instâncias, alterações locais, conflitos e respetivos IDs |
| `resolve PROJETO INSTÂNCIA OBJETO --keep local` ou `source` | Decidir um conflito |
| `reset PROJETO INSTÂNCIA OBJETO [--property ...]` | Voltar à versão do Archicad |
| `restore PROJETO INSTÂNCIA OBJETO` | Trazer de volta um objeto apagado no Affinity |
| `detach PROJETO INSTÂNCIA` | Deixar de sincronizar uma instância |
| `accept-ambiguous PROJETO LAYOUT` | Aceitar o PDF atual quando o motor não sabe que objeto é qual |
| `rollback PROJETO` | Repor o manifesto anterior (não mexe no Affinity) |
| `compare ANTIGO.pdf NOVO.pdf` | Ver quantos objetos mudaram, sem gravar |
| `validate MANIFESTO` | Validar um manifesto |

## O que fica na pasta do projeto

- `graphicsync.manifest.json`: estado aceite. Não editar.
- `exports/`: último PDF aceite de cada Layout e, em `exports/images/`, as imagens que o script põe no documento.
- `.graphicsync/backups/`: últimas 30 versões do manifesto; em `affinity/`, as últimas 10 de cada documento, tal como estava **guardado** antes de cada plano com alterações.
- `.staging/`: publicações por tratar. As recusadas ficam lá com `job.failed.json`.

## Testes

A partir de `engine/`: `python -m unittest discover -s tests -t .`
