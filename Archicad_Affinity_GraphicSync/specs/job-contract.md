# Graphic Sync — Job Contract v0.3

Contrato entre o Add-On Archicad e o motor externo. O JSON é dado, nunca código executável.

## Add-On → Engine

```json
{
  "protocol_version": "0.3",
  "command": "publish_selected_layouts",
  "project_id": "stable-project-guid",
  "archicad_version": "30",
  "publisher_set_guid": "publisher-set-guid",
  "selected_layouts": [
    {
      "source_layout_guid": "layout-guid-1",
      "publisher_item_guid": "publisher-item-guid-1"
    }
  ],
  "staging_directory": "C:/Project/GraphicSync/.staging",
  "project_directory": "C:/Project/GraphicSync"
}
```

`source_layout_guid` identifica o Layout no Livro de Layouts. `publisher_item_guid` identifica o item/link do Publisher Set. Não assumir que são o mesmo GUID: resolver e validar a relação no Add-On.

## Engine → Add-On

```json
{
  "protocol_version": "0.3",
  "job_id": "uuid",
  "status": "success",
  "published_layouts": ["layout-guid-1"],
  "unchanged_layouts": [],
  "warnings": [],
  "errors": []
}
```

## Regras

- A seleção é expressa por Layout, não por nomes de ficheiro.
- O output é escrito primeiro em staging.
- O motor valida existência, tamanho, hash e integridade do PDF antes de aceitar o snapshot.
- O manifesto Affinity é separado do job transitório.
- Paths recebidos devem ser normalizados; rejeitar traversal (`../`) e links simbólicos não aprovados.
- Não escrever fora da pasta do projeto sem escolha explícita.
- Nunca executar conteúdo de manifesto ou de documento.
