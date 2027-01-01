# Troca entre o script do Affinity e o motor (v1)

O SDK do Affinity não lança processos e a rede exige outra permissão; a troca é por ficheiros UTF-8 em `<projeto>/affinity/`. Quem escreve cria um ficheiro temporário ao lado e troca-o. Só há um pedido de cada vez.

## `layouts.json` (motor)

`{ "layouts": [{ "guid", "id", "name", "width_mm", "height_mm" }] }` — o que se pode colocar.

A janela junta os de todos os projetos em `<utilizador>/GraphicSync/folhas.json`: `{ "projects": [{ "folder", "name", "current", "layouts" }], "filtered", "waiting" }`. `current`: o projeto está aberto no Archicad ou, com este fechado, foi o último a estar. `filtered`: há essa informação, e só se propõem os `current`. `waiting`: nomes dos `.pln` abertos que ainda não enviaram folhas. As folhas vêm pela ordem dos IDs do Archicad. O script encontra esse ficheiro a partir de `Application.userDesktopPath`.

## `progress.json` (script)

`{ "time_ms", "sheet", "total", "name", "step", "done", "of", "placed" }`, em `<projeto>/affinity`. `step`: `plan`, `apply` (com `done` de `of` objetos), `confirm`, `done` (com `placed`) ou `failed`. Serve só para a janela do progresso do programa: se não se conseguir escrever, a importação continua.

## `motor.json` (motor)

`{ "time_ms" }`, reescrito de 2 em 2 segundos enquanto o motor está aberto, mesmo a meio de um trabalho longo.

## `request.json` (script)

| Campo | Valor |
|---|---|
| `request_id` | Novo em cada pedido |
| `action` | `plan`, `preview` ou `confirm` |
| `place` | GUIDs dos Layouts a colocar (só em `plan`; vazio em `preview`) |
| `document_change` | `null`, `moved` ou `copied` |
| `state` | Estado lido do documento |

`state`: `state_version` (`"1"`), `document` (`persistent_uuid`, `title`, `path`), `affinity_version` e `instances[]`. Cada instância: `destination_instance_id`, `source_layout_guid`, `created_from_instance_id`, `last_sync_id`, `name` e `objects[]` pela ordem de pintura, do fundo para a frente. Cada objeto: `source_object_id`, `applied_hash` (o conteúdo que o Graphic Sync escreveu) e `changed` (só as propriedades que o utilizador mudou depois disso).

Um texto com partes de formatação diferente é comunicado como `text.content` alterado. Objetos com ID desconhecido na folha (vindos de outra) não são tocados e dão aviso.

Propriedades: `text.content`, `font`, `fill`, `stroke`, `geometry`, `transform`, `visibility`, `opacity`.

## `reply.json` (motor)

`request_id` igual ao do pedido e um de: `plan`, `previews`, `confirmed` (IDs) ou `error` (`code`, `message`). O script espera enquanto `motor.json` mudar; desiste ao fim de 6 s sem sinal inicial ou de 30 s sem sinal novo.

Antes de um `plan` ou `preview`, o motor lê os PDFs vigiados que tenham mudado. Se não conseguir, usa a última versão e junta um aviso. Cada conflito traz `object_name` e `property_name`, para mostrar a uma pessoa.

`previews[]`: `name`, `file` (PNG relativo ao projeto) e `summary`; vem com `warnings[]`. As imagens ficam em `affinity/preview/` e têm nome novo em cada pedido; as anteriores são apagadas, salvo se ainda estiverem abertas. Nada é aplicado.

| Código | O script |
|---|---|
| `document_path_changed` | Pergunta se é o mesmo documento ou uma cópia e repete o pedido |
| `copy_not_registered` | A cópia ainda usa os IDs do original |
| `instance_elsewhere` | As folhas em `instances[]` vieram de outro documento: pergunta e regista-as como cópias, com ID próprio |
| outros | Mostra a mensagem; nada é alterado |

## Plano

`sync_id`, `document_uuid`, `project_directory`, `conflicts[]`, `warnings[]`, `instances[]`. Cada instância: `action` (`create`/`update`), `base_sync_id` e `base_object_ids` (o script recusa se o documento já não estiver assim), `order` (ordem nova ou `null`), `object_order` (a ordem da origem no momento do plano, para o motor confirmar), `images` (pasta das imagens, relativa ao projeto) e `operations[]`:

- `create`: `object_id`, `hash`, `source` (conteúdo) e `after` (vizinho de baixo).
- `update`: `object_id`, `hash`, `set` (propriedades da origem), `reset` (locais a desfazer), `previous_geometry`, `current_geometry`, `rule` (regra de preenchimento, quando a forma muda).
- `delete`: `object_id`.

Um `source` ou `set` com `fill.image` é um retângulo preenchido com o PNG desse nome; `fill.box` é a caixa que ele ocupa.

Coordenadas em milímetros, origem no canto superior esquerdo, y para baixo.

`page`: formato atual da folha (`width_mm`, `height_mm`). O script guarda-o na marca da instância, ajusta o Fundo e avisa se mudou.

Se 90 % ou mais dos objetos soltos (ou dos de uma vista) tiverem o mesmo deslocamento, foi a folha que se moveu: o script não o comunica como alteração e cria os objetos novos com ele.

`views[]`: as vistas da folha (`id`, `name`, `objects`: IDs por ordem de pintura, sempre um troço seguido). O script só agrupa instâncias criadas com esta lista (`views: true` na marca da instância).

O script aplica por esta ordem: apagar, atualizar no mesmo nó, ordenar, criar, marcas. Todas as instâncias são marcadas com `pending` antes de começar; um erro anula até não haver nenhuma marca. Antes de apagar um objeto, o que o utilizador tiver posto dentro dele passa para a folha.

## Marcas nos nós

| Tag | Onde | JSON |
|---|---|---|
| `graphicsync.instance` | Camada da instância | `id`, `layout`, `sync`, `from`, `project`, `page`, `dpi` (o do documento quando a folha foi colocada) |
| `graphicsync.object` | Cada objeto | `id`, `hash`, `applied` |
| `graphicsync.view` | Grupo de cada vista do Archicad | `id`, `name` (o último dado pelo Archicad) |
| `graphicsync.background` | Retângulo branco opcional de cada folha | vazio; o motor não o recebe |
| `graphicsync.pending` | Camada, só durante a aplicação | `sync`, `created` |

`graphicsync.instance.sync` só muda no último passo: sem isso, o motor não regista nada. Uma marca `pending` num documento parado significa anulação a meio: o script anula o resto antes de ler, e pergunta primeiro se já houve trabalho depois disso.

Se a confirmação se perder, o pedido `plan` seguinte regista primeiro o que o documento mostra como aplicado.
