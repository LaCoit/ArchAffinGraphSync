# ArchAffinGraphSync

Ponte de sincronização 2D manual Archicad 30 → Affinity: Layouts publicados em PDF atualizam só os objetos geridos no Affinity e preservam a pós-produção. Tudo em `Archicad_Affinity_GraphicSync/`: motor Python (`engine/`), script do Affinity (`affinity/`), Add-On C++ (`addon/`, compilado só no GitHub Actions).

- Ler primeiro `Archicad_Affinity_GraphicSync/AGENT_GUIDE.md` (regras do projeto e o que exige autorização).
- Schema, exemplo, contrato e docs mudam em conjunto, com entrada no `CHANGELOG.md`.
- Validar manifesto: `python3 tools/validate_manifest.py [ficheiro]` (a partir da pasta do dossier).
- Testes: em `engine/`, `python -m unittest discover -s tests -t .` (precisa de `pypdfium2` e `pikepdf`); `node --test affinity/tests/pure.test.js`; com o Affinity aberto, `affinity/tests/run_in_affinity.py`.
- O alvo é Windows, mas Affinity e Archicad 30 (licença EDU) também estão neste PC em Wine e servem para testar. No Archicad usar só cópias de projetos; o Add-On sem registo só carrega com `-DEMO`, que não grava PDFs.
- Distinguir sempre FACT (documentado) de TESTED (provado na versão exata).

## Agentes

O utilizador autoriza agentes e subagentes neste projeto. A sessão principal é sempre a supervisora: distribui, verifica os resultados e só ela dá o trabalho por concluído. No máximo 2 ao mesmo tempo, e só um com trabalho pesado de CPU. Dúvidas de decisão são colocadas ao utilizador em forma de perguntas.

## Idioma

Responder em português.

## Pouca carga na CPU (obrigatório)

Máquina: CachyOS, 8 threads, 19 GiB de RAM. Trabalhar sempre de forma a manter o computador leve.

- Correr comandos pesados (compilar, testar, instalar, converter, indexar) com prioridade baixa: `nice -n 19 ionice -c 3 <comando>`.
- Usar no máximo 2 threads: `make -j2`, `ninja -j2`, `cargo build -j 2`, `npm`/`pytest` sem paralelismo extra. Nunca `-j$(nproc)`.
- Se uma ferramenta não respeitar o limite, forçá-lo: `systemd-run --user --scope -p CPUQuota=200% -- nice -n 19 <comando>`.
- Uma tarefa pesada de cada vez (agentes: ver acima).
- Evitar watchers, servidores de desenvolvimento e ciclos de polling a correr em segundo plano; parar o que for iniciado assim que deixar de ser preciso.
- Preferir builds e testes incrementais (só o que mudou) a reconstruções completas.
- Limitar pesquisas às pastas relevantes, excluindo `node_modules`, `target`, `build`, `.git`.
