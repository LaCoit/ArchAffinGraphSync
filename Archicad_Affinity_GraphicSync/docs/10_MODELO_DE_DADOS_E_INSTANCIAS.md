# 10 — Modelo de dados: Layouts de origem e instâncias Affinity

## 1. Decisão funcional

O utilizador organiza os tipos de planta/documentação no Archicad: cada tipo que precisa de identidade e atualização independente tem um Layout próprio. No Affinity, pode colocar esse Layout uma vez ou duplicar a sua representação. A duplicação continua ligada à mesma origem.

Exemplo:

- Archicad `Layout — Planta Técnica` (`source_layout_guid = L-A`).
- Affinity `Instância Técnica` aponta para `L-A`.
- Duplicar no Affinity cria `Instância Humanizada` que também aponta para `L-A`, mas tem outro `destination_instance_id` e um conjunto de overrides próprio.
- Se existir também `Layout — Planta Humanizada` no Archicad (`L-B`), este é uma origem diferente e não deve ser confundido com a duplicação anterior.

## 2. Entidades normativas

### Project

Identifica o projeto Archicad (`project_id`). Um projeto pode conter muitos Layouts.

### Source Layout

Representa um Layout do Livro de Layouts. Chave: `source_layout_guid`. Guarda nome/ID como rótulos, hash da última publicação aceite, dimensões da página, revisão, caminho do output e estado.

### Source Object

Representa um objeto gráfico detetado no output de um Layout. Chave composta lógica: (`source_layout_guid`, `source_object_id`). O ID pode vir de metadados nativos quando disponíveis ou de matching heurístico persistido. PDF não garante GUID por primitiva.

### Destination Document

Representa um ficheiro Affinity associado ao projeto (FR-01). Chave: `destination_document_id`. Guarda o `persistentUuid` do SDK e o caminho completo; os dois juntos identificam o documento, porque Guardar Como repete o UUID.

### Destination Instance

Representa uma colocação/instância no documento Affinity. Chave: `destination_instance_id`. Aponta para um `source_layout_guid`. Duas instâncias podem apontar para o mesmo Layout. Cada instância tem estado/overrides independentes.

### Override

Registo por propriedade e por instância: (`destination_instance_id`, `source_object_id`, `property`). Guarda valor local e hash de base contra o qual foi criado.

## 3. Relações

```mermaid
erDiagram
   PROJECT ||--o{ SOURCE_LAYOUT : contains
   SOURCE_LAYOUT ||--o{ SOURCE_OBJECT : contains
   SOURCE_LAYOUT ||--o{ DESTINATION_INSTANCE : instanced_as
   PROJECT ||--o{ DESTINATION_DOCUMENT : targets
   DESTINATION_DOCUMENT ||--o{ DESTINATION_INSTANCE : holds
   DESTINATION_INSTANCE ||--o{ OVERRIDE : owns
   SOURCE_OBJECT ||--o{ OVERRIDE : overridden_by
```

Uma duplicação Affinity cria apenas uma nova `DESTINATION_INSTANCE`; não duplica `SOURCE_LAYOUT` nem altera `SOURCE_OBJECT`.

## 4. Exemplo de duplicação

Excerto do manifesto; exemplo completo em `specs/manifest.example.json`.

```json
{
  "instances": [
    {
      "destination_instance_id": "INST-TECH",
      "source_layout_guid": "LAYOUT-A",
      "destination_document_id": "AFFINITY-DOC-1",
      "instance_name": "Planta técnica",
      "instance_state": "linked",
      "created_from_instance_id": null
    },
    {
      "destination_instance_id": "INST-HUM",
      "source_layout_guid": "LAYOUT-A",
      "destination_document_id": "AFFINITY-DOC-1",
      "instance_name": "Planta humanizada",
      "instance_state": "linked",
      "created_from_instance_id": "INST-TECH"
    }
  ]
}
```

Os overrides da instância `INST-HUM` não afetam `INST-TECH`. Uma alteração de geometria da origem pode atualizar ambas, exceto propriedades com override local ou conflito pendente.

## 5. Regras de sincronização

1. Resolver origem pelo `source_layout_guid`, nunca pelo nome.
2. Encontrar no destino cada instância pelo `destination_instance_id` persistido.
3. Calcular alterações da origem por Layout e, quando possível, por objeto.
4. Para cada instância, reconciliar independentemente os overrides.
5. Se um objeto for apagado localmente numa instância, criar tombstone apenas nessa instância.
6. Se a origem for apagada, marcar instâncias como órfãs e pedir decisão; não eliminar conteúdo automaticamente.
7. Se o matching de objeto for ambíguo, bloquear atualização desse objeto e pedir resolução.
8. `Detach` põe `instance_state` em `detached` só na instância selecionada; o `source_layout_guid` fica como histórico e a instância deixa de ser atualizada.

## 6. Limite do MVP

O MVP sincroniza o Layout como unidade de publicação e atualização. A granularidade por objeto é usada para preservar overrides apenas se a identidade dos objetos e a API Affinity permitirem. A sincronização individual de Drawings dentro do Layout é posterior e não deve ser simulada por recortes frágeis.

## 7. Estados

- Layout: `new`, `changed`, `unchanged`, `removed`, `orphaned`, `unsupported`.
- Object: `new`, `changed`, `unchanged`, `removed`, `unresolved`.
- Instance: `linked`, `detached`, `orphaned`, `needs_relink`, `conflict`.
- Override: `active`, `conflict`, `orphaned`, `reset`.

## 8. Invariantes a testar

- Duplicar instância não cria nova origem.
- Alterar override numa cópia não altera outra.
- Sync atualiza as duas instâncias a partir da mesma revisão de Layout.
- Tombstone numa cópia não ressuscita o objeto nessa cópia, nem afeta a outra.
- Detach numa cópia não desliga as restantes.
- Renomear Layout não quebra ligação se o GUID se mantiver.

## 9. Hash da origem

- `source_hash`: SHA-256 do conteúdo normalizado. Exclui datas, `/ID`, XMP, produtor e nomes de subset de fontes; inclui operadores de desenho, texto, imagens e dimensões da página, pela ordem de pintura. É o único usado para decidir `changed`.
- `output_file_hash`: SHA-256 dos bytes do PDF; só para integridade do ficheiro.
- Critério: publicar duas vezes o mesmo Layout sem alterações dá o mesmo `source_hash`.

## 10. Cópias feitas à mão no Affinity

O Affinity não avisa os scripts quando o utilizador duplica uma camada, e a cópia leva as mesmas tags, incluindo o `destination_instance_id` (TESTED). Por isso, em cada sync:

1. Enumerar os grupos geridos e procurar IDs repetidos.
2. Se houver repetição, não atualizar nenhum e avisar. O utilizador seleciona a cópia e usa *Registar cópia*; não adivinhar por posição ou nome.
3. Dar à cópia um `destination_instance_id` novo, com `created_from_instance_id` a apontar para o original, e copiar os overrides e tombstones existentes como ponto de partida independente.
4. Só depois calcular diferenças e escrever.

## 11. Validação

O JSON Schema não verifica referências entre entidades. `tools/validate_manifest.py` verifica o schema e ainda: IDs únicos, referências existentes, override coerente com o Layout da sua instância e `created_from_instance_id` do mesmo Layout.

## Onde ficam os objetos (manifesto 0.6)
A lista `objects` do manifesto está vazia: os objetos de cada Layout estão em `.graphicsync/layouts/`, no ficheiro indicado por `layouts[].objects_file` (`{ "objects": [...] }`, com os mesmos campos). `layouts[].unresolved_objects` diz quantos esperam por uma decisão. Ver ADR-030.
