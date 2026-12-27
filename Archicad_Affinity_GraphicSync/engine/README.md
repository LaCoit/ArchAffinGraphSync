# Motor — Graphic Sync

Lê os PDFs dos Layouts, reconhece cada objeto entre versões e calcula o que mudar no Affinity. Python 3.11+, PDFium e pikepdf.

## Windows

Abrir `Graphic Sync.bat`. É a janela do programa: adiciona-se o PDF de cada Layout uma vez, e a partir daí ela vigia o ficheiro, responde ao Affinity e mostra o que há a decidir. Só pode estar aberta uma; largar PDFs em cima do `.bat` entrega-os à que já estiver aberta.

O pacote para Windows (`tools/build_windows.sh`) traz Python e bibliotecas. A partir do código-fonte é preciso [Python](https://www.python.org/downloads/) 3.11 ou mais recente, e a primeira vez instala o resto em `.venv`.

A pasta de trabalho é `<utilizador>\GraphicSync`, com um projeto por cada pasta de PDFs. Se já existir uma pasta `GraphicSync` com projeto ao lado do PDF, é essa que se usa.

Primeira experiência, passo a passo: `docs/11_TESTAR_NO_WINDOWS.md`.

## Comandos

`python -m pip install ./engine` instala o comando `graphicsync`. `PROJETO` é a pasta `GraphicSync`.

| Comando | Para quê |
|---|---|
| `run PROJETO` | Fica à espera do Archicad e do Affinity (um projeto só, sem janela) |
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
- `.graphicsync/sources.json`: que PDF corresponde a cada Layout e o que já foi lido.
- `exports/`: último PDF aceite de cada Layout e, em `exports/images/`, as imagens que o script põe no documento.
- `.graphicsync/backups/`: últimas 30 versões do manifesto; em `affinity/`, as últimas 10 de cada documento, tal como estava **guardado** antes de cada plano com alterações.
- `.staging/`: publicações por tratar. As recusadas ficam lá com `job.failed.json`.

## Testes

A partir de `engine/`: `python -m unittest discover -s tests -t .`
