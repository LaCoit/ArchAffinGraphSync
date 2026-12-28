"""Valida um manifesto Graphic Sync: JSON Schema + regras entre entidades.

Só usa a biblioteca padrão. Suporta as palavras-chave que o nosso schema usa e
falha se o schema passar a usar outra, para nunca ignorar uma regra em silêncio.
"""
import json
import re
from datetime import datetime
from pathlib import Path

SCHEMA_PATH = Path(__file__).with_name("manifest.schema.json")
ANNOTATIONS = {"$schema", "title", "description", "default", "$defs"}
KEYWORDS = {
    "$ref", "type", "const", "enum", "required", "properties",
    "additionalProperties", "items", "minItems", "maxItems", "uniqueItems",
    "minLength", "pattern", "format", "exclusiveMinimum",
}


def is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "number": is_number,
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}


def is_utc_datetime(text):
    if not re.match(r"^\d{4}-\d\d-\d\d[Tt]\d\d:\d\d:\d\d", text):
        return False
    try:
        return datetime.fromisoformat(text).tzinfo is not None
    except ValueError:
        return False


def check_schema(value, schema, root, path, errors):
    unknown = set(schema) - ANNOTATIONS - KEYWORDS
    if unknown:
        raise NotImplementedError(f"palavras-chave não suportadas: {sorted(unknown)}")
    if "$ref" in schema:
        name = schema["$ref"].removeprefix("#/$defs/")
        check_schema(value, root["$defs"][name], root, path, errors)

    types = schema.get("type")
    if types is not None:
        types = [types] if isinstance(types, str) else types
        if not any(TYPES[t](value) for t in types):
            errors.append(f"{path}: tipo inválido, esperado {'/'.join(types)}")
            return
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: esperado {schema['const']!r}, obtido {value!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: valor {value!r} não permitido")

    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: falta '{key}'")
        for key, item in value.items():
            if key in props:
                check_schema(item, props[key], root, f"{path}.{key}", errors)
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: campo desconhecido '{key}'")
    elif isinstance(value, list):
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", len(value)):
            errors.append(f"{path}: número de itens inválido ({len(value)})")
        if schema.get("uniqueItems") and len({json.dumps(v, sort_keys=True) for v in value}) < len(value):
            errors.append(f"{path}: itens repetidos")
        for i, item in enumerate(value):
            check_schema(item, schema.get("items", {}), root, f"{path}[{i}]", errors)
    elif isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{path}: texto vazio")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{path}: formato inválido {value!r}")
        if schema.get("format") == "date-time" and not is_utc_datetime(value):
            errors.append(f"{path}: data/hora inválida {value!r}")
    elif is_number(value) and "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
        errors.append(f"{path}: tem de ser maior que {schema['exclusiveMinimum']}")


def check_references(m, errors):
    def index(section, *fields):
        found = {}
        for i, row in enumerate(m[section]):
            key = tuple(row[f] for f in fields)
            if key in found:
                errors.append(f"$.{section}[{i}]: chave repetida {key}")
            found[key] = row
        return found

    documents = index("destination_documents", "destination_document_id")
    layouts = index("layouts", "source_layout_guid")
    objects = index("objects", "source_layout_guid", "source_object_id")
    instances = index("instances", "destination_instance_id")
    index("overrides", "destination_instance_id", "source_object_id", "property")

    # Com `objects_file`, os objetos do Layout estão noutro ficheiro, validado quando foi gravado.
    listed = {o["source_layout_guid"] for o in m["objects"]}
    elsewhere = {row["source_layout_guid"] for row in m["layouts"] if row.get("objects_file")} - listed
    views = {(row["source_layout_guid"], v["view_id"]) for row in m["layouts"] for v in row.get("views", [])}
    for i, o in enumerate(m["objects"]):
        layout, parent = o["source_layout_guid"], o.get("source_parent_id")
        if (layout,) not in layouts:
            errors.append(f"$.objects[{i}]: Layout inexistente {layout!r}")
        if parent is not None and (layout, parent) not in objects:
            errors.append(f"$.objects[{i}]: pai inexistente {parent!r}")
        view = o.get("source_view_id")
        if view is not None and (layout, view) not in views:
            errors.append(f"$.objects[{i}]: vista inexistente {view!r}")

    for i, inst in enumerate(m["instances"]):
        where, layout = f"$.instances[{i}]", inst["source_layout_guid"]
        # Instâncias órfãs ou desligadas podem apontar para um Layout já removido.
        if (layout,) not in layouts and inst["instance_state"] not in ("orphaned", "detached"):
            errors.append(f"{where}: Layout inexistente {layout!r}")
        if (inst["destination_document_id"],) not in documents:
            errors.append(f"{where}: documento inexistente {inst['destination_document_id']!r}")
        applied = [a["source_object_id"] for a in inst.get("applied_objects", [])]
        if len(set(applied)) < len(applied):
            errors.append(f"{where}: objeto aplicado repetido")
        origin = inst.get("created_from_instance_id")
        if origin == inst["destination_instance_id"]:
            errors.append(f"{where}: criada a partir de si própria")
        elif origin is not None and (origin,) in instances:
            # O original pode ter sido apagado; se existir, tem de ser do mesmo Layout.
            if instances[(origin,)]["source_layout_guid"] != layout:
                errors.append(f"{where}: cópia com Layout diferente do original")

    for i, ov in enumerate(m["overrides"]):
        where = f"$.overrides[{i}]"
        inst = instances.get((ov["destination_instance_id"],))
        if inst is None:
            errors.append(f"{where}: instância inexistente {ov['destination_instance_id']!r}")
        elif inst["source_layout_guid"] != ov["source_layout_guid"]:
            errors.append(f"{where}: Layout diferente do da instância")
        if ov["override_status"] != "orphaned" and ov["source_layout_guid"] not in elsewhere and (ov["source_layout_guid"], ov["source_object_id"]) not in objects:
            errors.append(f"{where}: objeto inexistente {ov['source_object_id']!r}")


def validate(manifest):
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    errors = []
    check_schema(manifest, schema, schema, "$", errors)
    if not errors:
        check_references(manifest, errors)
    return errors

