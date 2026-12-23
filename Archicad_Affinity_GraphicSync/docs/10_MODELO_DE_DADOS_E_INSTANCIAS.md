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
   DESTINATION_INSTANCE ||--o{ OVERRIDE : owns
   SOURCE_OBJECT ||--o{ OVERRIDE : overridden_by
```

Uma duplicação Affinity cria apenas uma nova `DESTINATION_INSTANCE`; não duplica `SOURCE_LAYOUT` nem altera `SOURCE_OBJECT`.

## 4. Exemplo de duplicação

```json
{
  "source_layout_guid": "LAYOUT-A",
  "instances": [
    {
      "destination_instance_id": "INST-TECH",
      "source_layout_guid": "LAYOUT-A",
      "destination_document_id": "AFFINITY-DOC-1",
      "instance_name": "Planta técnica",
      "detached": false
    },
    {
      "destination_instance_id": "INST-HUM",
      "source_layout_guid": "LAYOUT-A",
      "destination_document_id": "AFFINITY-DOC-1",
      "instance_name": "Planta humanizada",
      "detached": false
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
8. `Detach` remove a ligação apenas da instância selecionada.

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
