# Add-On Archicad 30 — Graphic Sync

Acrescenta à barra do Archicad o menu **Graphic Sync**. A opção **Enviar folhas para o Affinity...** publica cada Layout num PDF e escreve o `job.json` para o motor (`specs/job-contract.md` v0.4).

**Estado: com IDs registados, publicou 22 de 22 Layouts no Archicad 30.0.0 INT com licença educacional (Linux/Wine).** Falta confirmar em Windows. Usar primeiro numa cópia do projeto.

| Opção | O que faz |
|---|---|
| Enviar folhas para o Affinity... | Descrito abaixo |
| Abrir a pasta do projeto | Abre a pasta com `PDF` e `Ficheiros Affinity` |
| Ver o registo da última publicação | Abre o `addon-ultima-execucao.txt` |
| Como usar... | Passos resumidos |
| Procurar atualizações... | Pede ao programa que atualize tudo; se o Add-On mudou, o Archicad fecha e reabre no mesmo projeto |

## O que faz

1. Mostra os Publisher Sets do projeto, com qualquer nome, e os Layouts do que for escolhido. A escolha fica em `addon-escolha.txt`.
2. Identifica cada Layout pelo GUID, nunca pelo nome. Um item que não consiga identificar fica de fora.
3. Envia só os Layouts com visto. Os outros ficam como estavam no motor.
4. Atualiza os Drawings que o Archicad não dê como atuais. Num projeto acabado de abrir são quase todos, e pode demorar minutos. Se algum não atualizar, avisa e pergunta se deve continuar.
5. Publica um Layout de cada vez, numa pasta só dele, e exige exatamente um PDF completo. À primeira falha pergunta se deve continuar.
6. Escreve `GraphicSync/.staging/<job_id>/job.json` e deixa um recado em `<utilizador>/GraphicSync/.abrir`. Se o programa Graphic Sync estiver fechado, abre-o (caminho em `programa.txt`, escrito pelo próprio `.exe`).

O projeto fica em `<utilizador>/GraphicSync/<nome do .pln>`, para o Affinity só precisar de autorização para uma pasta (ADR-025). Se já houver um projeto com esse nome, de outro `.pln`, pergunta se é o mesmo. Projetos feitos até à 0.10.0, ao lado do `.pln`, continuam lá. O Add-On não guarda o `.pln`; atualizar Drawings pode deixá-lo com alterações por guardar.

Ficheiros na pasta do projeto:

| Ficheiro | Para que serve |
|---|---|
| `.staging/<job_id>/job.json` | Entrega ao motor. É o último a ser escrito; só existe se houver pelo menos um PDF válido. |
| `.staging/<job_id>/<guid-do-layout>.pdf` | O PDF de cada Layout. |
| `addon-project-id.txt` | O `project_id`. **Não apagar**: com um ID novo, o motor trata o projeto como outro. |
| `addon-ultima-execucao.txt` | Registo da última execução, com os valores devolvidos pelo Archicad. |

## Licença do Archicad: ler antes de testar

O Add-On é compilado com os IDs provisórios `1/1`. A Graphisoft documenta que:

- Add-Ons sem registo [só são carregados pela versão DEMO](https://archicadapi.graphisoft.com/documentation/registration); um Archicad comercial [não carrega IDs inválidos](https://archicadapi.graphisoft.com/documentation/add-on-management).
- No modo DEMO, o trabalho [não pode ser guardado, exportado nem publicado](https://support.graphisoft.com/hc/en-us/articles/24095815050769-What-can-I-do-if-I-started-working-in-Demo-Mode).

Ou seja, o modo DEMO deve servir para ver se o Add-On carrega e se identifica os Layouts, mas provavelmente **não** para publicar. Para o teste completo são precisos IDs próprios:

1. Registar-se em <https://archicadapi.graphisoft.com> (moderadores do fórum dizem que é gratuito) e criar lá um Add-On.
2. No GitHub, em *Settings → Secrets and variables → Actions → Variables*, criar `ARCHICAD_DEVELOPER_ID` e `ARCHICAD_LOCAL_ID` com os números recebidos. **A chave de autorização não deve ir para o GitHub.**
3. Em *Actions → Add-On Archicad 30*, carregar em *Run workflow*. O artefacto passa a chamar-se `...-REGISTADO-apx`.

TESTED no Archicad 30:

- **Licença educacional, IDs registados (27-12-2026): carrega e grava os PDFs.**
- **Licença educacional, IDs `1/1`: recusa.** O Add-On aparece com um triângulo no Add-On Manager e o menu não surge.
- **Modo DEMO, IDs `1/1`: carrega**, identifica os Layouts e atualiza os Drawings. Ao gravar: "cannot be used with this Archicad License".

## Obter e instalar (Windows)

1. No GitHub, abrir *Actions → Add-On Archicad 30*, escolher a última execução verde e descarregar o artefacto `GraphicSync-Archicad30-REGISTADO-apx` (é preciso ter sessão iniciada).
2. Extrair o `GraphicSync.apx` para uma pasta fixa, por exemplo `C:\GraphicSync`.
3. No Archicad 30, abrir o Gestor de Add-Ons (*Add-On Manager*) e adicionar o `GraphicSync.apx`. Em alternativa, com o Archicad fechado, copiá-lo para `Add-Ons\Local`, na pasta do Archicad (TESTED em Wine).

Para abrir em modo DEMO: `Archicad.exe -DEMO`.

## Testar

Usar uma **cópia** de um projeto, já guardada como `.pln`, com dois Layouts de tamanhos diferentes.

1. No Publisher, num set qualquer, juntar os dois Layouts e escolher o formato PDF.
2. Correr o comando. A confirmação deve mostrar os dois Layouts, e nada em "Ficam de fora".
3. Publicar. Em `.staging/<job_id>` devem ficar dois PDFs e o `job.json`. Abrir cada PDF e confirmar que é o Layout com esse GUID e esse tamanho.
4. Mudar o nome de um Layout e repetir: o `source_layout_guid` e o `project_id` têm de ser iguais aos anteriores.
5. Guardar, fechar, reabrir e repetir: os GUIDs têm de se manter.
6. Alterar o modelo sem atualizar o Drawing e repetir: o PDF deve sair com a alteração.
7. Juntar uma vista (não um Layout) ao set: deve aparecer em "Ficam de fora".
8. Num projeto novo, nunca guardado: o comando deve recusar.

Em qualquer caso, enviar o `addon-ultima-execucao.txt`. Contém caminhos e nomes do projeto: não o publicar no GitHub.

## Limites

- Só projetos `.pln` guardados; Teamwork é recusado.
- Se alguns Layouts falharem, o job é criado com os restantes, e a mensagem final indica os que faltam.
- Drawings colocados no Master Layout não são verificados.
- Se o set não estiver em PDF, o Add-On avisa antes de publicar, mas depende do que o Archicad indicar. Não usar neste set itens configurados para impressora.
- A pasta de destino guardada no set não muda (TESTED, 27-12-2026; o registo mostra-a antes e depois).
- Mudar o `.pln` de nome cria um projeto novo; mudá-lo só de pasta faz o Add-On perguntar se é o mesmo.

## FACT / HYPOTHESIS / TESTED

FACT = escrito no DevKit 30.3000 ou na documentação oficial. TESTED = executado, no ambiente indicado.

| Afirmação | Estado | Base |
|---|---|---|
| Compila com o DevKit 30.3000 e MSVC v143, e o `.apx` tem as duas exportações exigidas | TESTED (GitHub Actions) | `.github/workflows/addon.yml` |
| JSON, validação, pastas, escolha do PDF e escrita por troca de nome | TESTED (Windows e Linux, ficheiros sintéticos) | `tests/CoreTests.cpp` |
| `sourceGuid` é o GUID do item de origem no Navigator, e `db` a base de dados do item | FACT | `APIdefs_Navigator.h` |
| `API_DatabaseUnId.elemSetId` é o identificador único da base de dados | FACT | `APIdefs_Database.h` |
| O `db` de um item do Publisher, e o do item indicado por `sourceGuid`, apontam para o Layout | TESTED (22 Layouts, as duas vias iguais) | O Add-On recusa se discordarem |
| Esse GUID mantém-se ao guardar e reabrir | TESTED (22 Layouts) | Passo 5 |
| Esse GUID mantém-se ao mudar o nome do Layout | HYPOTHESIS | Passo 4 |
| `Publish` recebe o `rootGuid` do set e os GUIDs dos itens do Publisher | TESTED (22 Layouts) | Exemplo `Navigator_Test` do DevKit; o cabeçalho só diz "publish only these items" |
| `Publish` só termina depois de o PDF estar escrito | TESTED (22 Layouts) | Se não, o Add-On acusa PDF em falta ou incompleto |
| Tamanho do Layout em mm (`API_LayoutInfo.sizeX/sizeY`) | FACT | `APIdefs_Environment.h` |
| Estado do Drawing: 1 atualizado, 0 modificado, -1 outro | FACT | `ACAPI_Database.h` |
| Ao abrir o projeto, o estado pode vir -1 e passa a 1 depois de atualizar | TESTED (43 de 44 Drawings) | Registo da execução |
| `Publish` devolve `NoError` mesmo que o utilizador cancele ou a licença não deixe gravar | TESTED (modo DEMO) | O Add-On verifica se há ficheiro |
| `ACAPI_Drawing_Update_Drawings` funciona num Layout que não está aberto na janela | TESTED | O estado é verificado de novo depois de atualizar |
| `mimeType` permite saber se o item está em PDF | HYPOTHESIS | Só é usado para avisar |
| Carrega e mostra o menu no Archicad 30 | TESTED (modo DEMO, Wine) | |
| Grava os PDFs e o `job.json` no Archicad 30 | TESTED (22 Layouts, licença educacional, Wine) | IDs registados |

## Compilar

O DevKit e as ferramentas CMake da Graphisoft não estão no repositório. A licença do DevKit proíbe distribuí-lo, e as ferramentas não trazem licença. O workflow descarrega-os das páginas oficiais, em versões fixas. Segundo a Graphisoft, o uso comercial exige registo como programador.

Testes sem Archicad, a partir desta pasta:

```
cmake -S tests -B build-tests
cmake --build build-tests
ctest --test-dir build-tests -C Debug
```
