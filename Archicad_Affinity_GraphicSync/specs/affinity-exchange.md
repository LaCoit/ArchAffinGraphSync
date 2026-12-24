# Troca entre o script do Affinity e o motor (v1)

O SDK do Affinity não lança processos e a rede exige outra permissão; a troca é por ficheiros UTF-8 em `<projeto>/affinity/`. Quem escreve cria um ficheiro temporário ao lado e troca-o. Só há um pedido de cada vez.

## `layouts.json` (motor)

`{ "layouts": [{ "guid", "id", "name" }] }` — o que se pode colocar.

## `request.json` (script)

| Campo | Valor |
|---|---|
| `request_id` | Novo em cada pedido |
| `action` | `plan`, `preview` ou `confirm` |
| `place` | GUIDs dos Layouts a colocar (só em `plan`; vazio em `preview`) |
| `document_change` | `null`, `moved` ou `copied` |
| `state` | Estado lido do documento |

`state`: `document` (`persistent_uuid`, `title`, `path`), `affinity_version` e `instances[]`. Cada instância: `destination_instance_id`, `source_layout_guid`, `created_from_instance_id`, `last_sync_id`, `name` e `objects[]` pela ordem de pintura, do fundo para a frente. Cada objeto: `source_object_id`, `applied_hash` (o conteúdo que o Graphic Sync escreveu) e `changed` (só as propriedades que o utilizador mudou depois disso).

Propriedades: `text.content`, `font`, `fill`, `stroke`, `geometry`, `transform`, `visibility`, `opacity`.

## `reply.json` (motor)

`request_id` igual ao do pedido e um de: `plan`, `previews`, `confirmed` (IDs) ou `error` (`code`, `message`). O script espera 90 s.

`previews[]`: `name`, `file` (PNG relativo ao projeto) e `summary`; vem com `warnings[]`. As imagens ficam em `affinity/preview/` e têm nome novo em cada pedido; as anteriores são apagadas, salvo se ainda estiverem abertas. Nada é aplicado.

| Código | O script |
|---|---|
| `document_path_changed` | Pergunta se é o mesmo documento ou uma cópia e repete o pedido |
| `copy_not_registered` | A cópia ainda usa os IDs do original |
| outros | Mostra a mensagem; nada é alterado |

## Plano

`sync_id`, `document_uuid`, `project_directory`, `conflicts[]`, `warnings[]`, `instances[]`. Cada instância: `action` (`create`/`update`), `base_sync_id` e `base_object_ids` (o script recusa se o documento já não estiver assim), `order` (ordem nova ou `null`), `images` (pasta das imagens, relativa ao projeto) e `operations[]`:

- `create`: `object_id`, `hash`, `source` (conteúdo) e `after` (vizinho de baixo).
- `update`: `object_id`, `hash`, `set` (propriedades da origem), `reset` (locais a desfazer), `previous_geometry`, `current_geometry`.
- `delete`: `object_id`.

Um `source` ou `set` com `fill.image` é um retângulo preenchido com o PNG desse nome; `fill.box` é a caixa que ele ocupa.

Coordenadas em milímetros, origem no canto superior esquerdo, y para baixo.

O script aplica por esta ordem: apagar, atualizar no mesmo nó, ordenar, criar, marcas. Um erro repõe o histórico na posição inicial.

## Marcas nos nós

| Tag | Onde | JSON |
|---|---|---|
| `graphicsync.instance` | Camada da instância | `id`, `layout`, `sync`, `from`, `project` |
| `graphicsync.object` | Cada objeto | `id`, `hash`, `applied` |
| `graphicsync.pending` | Camada, só durante a aplicação | `sync`, `created` |

`graphicsync.instance.sync` só muda no último passo: sem isso, o motor não regista nada. Uma marca `pending` num documento parado significa anulação a meio: o script anula o resto antes de ler.

Se a confirmação se perder, o pedido `plan` seguinte regista primeiro o que o documento mostra como aplicado.
