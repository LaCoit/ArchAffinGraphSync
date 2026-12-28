# Graphic Sync — Job Contract v0.4

Contrato entre o Add-On Archicad e o motor externo. O JSON é dado, nunca código executável.

O **Add-On publica** (só ele tem acesso à API Archicad) e entrega ao Engine os PDFs já em staging. O Engine valida, compara e responde; nunca publica.

## Add-On → Engine

```json
{
  "protocol_version": "0.4",
  "job_id": "uuid-gerado-pelo-add-on",
  "command": "process_published_layouts",
  "project_id": "stable-project-guid",
  "archicad_version": "30",
  "publisher_set_guid": "publisher-set-guid",
  "project_directory": "C:/Project/GraphicSync",
  "staging_directory": "C:/Project/GraphicSync/.staging/uuid-gerado-pelo-add-on",
  "published_layouts": [
    {
      "source_layout_guid": "layout-guid-1",
      "publisher_item_guid": "publisher-item-guid-1",
      "source_layout_id": "A-101",
      "source_layout_name": "Planta Técnica",
      "page_width_mm": 841,
      "page_height_mm": 594,
      "output_file": "A-101.pdf",
      "drawings": [
        { "guid": "drawing-guid-1", "name": "Corte A", "bounds_mm": [20, 61.75, 305.8, 367] }
      ]
    }
  ]
}
```

- `output_file` é relativo a `staging_directory` e liga cada PDF ao seu Layout. O Engine nunca deduz essa ligação pelo nome do ficheiro.
- `drawings` é opcional: as vistas colocadas no Layout, com a moldura `[esquerda, cima, direita, baixo]` em mm a partir do canto superior esquerdo da folha. Só serve para agrupar; um elemento inválido é ignorado. Os Drawings do Master Layout não entram.
- `source_layout_guid` identifica o Layout no Livro de Layouts. `publisher_item_guid` identifica o item do Publisher Set. Não assumir que são o mesmo GUID: resolver e validar a relação no Add-On.

## Engine → Add-On

```json
{
  "protocol_version": "0.4",
  "job_id": "uuid-gerado-pelo-add-on",
  "status": "success",
  "changed_layouts": ["layout-guid-1"],
  "unchanged_layouts": [],
  "failed_layouts": [],
  "warnings": [],
  "errors": []
}
```

- `status`: `success` (nenhuma falha), `partial` (alguns Layouts em `failed_layouts`) ou `failed` (nada aceite).
- Cada Layout recebido aparece em exatamente uma das três listas.
- `errors` contém objetos `{ "code": "...", "source_layout_guid": "... ou null", "message": "..." }`.
- `job_id` é devolvido igual. Repetir um job com o mesmo ID não pode aplicar nada duas vezes.

## Regras

- A seleção é expressa por Layout, não por nomes de ficheiro.
- O output é escrito primeiro em staging, numa pasta por job. O motor apaga-a depois de aceitar tudo; se algo falhar, mantém-na com `job.failed.json` e não a repete.
- O motor valida existência, tamanho, hash e integridade do PDF antes de aceitar o snapshot.
- O manifesto Affinity é separado do job transitório.
- Paths recebidos devem ser normalizados; rejeitar traversal (`../`) e links simbólicos não aprovados.
- Não escrever fora da pasta do projeto sem escolha explícita.
- Nunca executar conteúdo de manifesto ou de documento.
