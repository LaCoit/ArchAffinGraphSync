"""Linha de comandos do Graphic Sync."""
import argparse
import json
import sys
import time
from pathlib import Path

from . import GraphicSyncError, __version__, changes
from . import plan as planning
from .exchange import answer_request, import_pdf, pending_jobs, run_job, write_layouts
from .jobs import accept_ambiguous
from .service import Pulse
from .store import Project, read_json, write_atomic
from .validation import validate

STATUS_NAMES = {"success": "aceite", "partial": "aceite em parte", "failed": "recusado"}


def say(text=""):
    print(text, flush=True)


def describe_job(response):
    say(f"Publicação {STATUS_NAMES[response['status']]}: {len(response['changed_layouts'])} Layout(s) alterado(s), "
        f"{len(response['unchanged_layouts'])} igual(is), {len(response['failed_layouts'])} com erro.")
    for warning in response["warnings"]:
        say(f"  aviso: {warning}")
    for error in response["errors"]:
        say(f"  erro: {error['message']}")


def describe_reply(reply):
    if "error" in reply:
        say(f"Affinity: {reply['error']['message']}")
    elif "plan" in reply:
        plan = reply["plan"]
        count = sum(len(i["operations"]) for i in plan["instances"])
        say(f"Affinity: plano com {count} operação(ões) e {len(plan['conflicts'])} conflito(s).")
        for c in plan["conflicts"]:
            say(f"  conflito: {c['destination_instance_id']} {c['object_id']} {c['property']}")
    elif "previews" in reply:
        say(f"Affinity: {len(reply['previews'])} imagem(ns) com o que vai mudar.")
    else:
        say(f"Affinity: {len(reply['confirmed'])} instância(s) confirmada(s).")


def work_once(root):
    """Trata o que estiver pendente. Um erro num job não impede os outros."""
    failed = False
    for job in pending_jobs(root):
        try:
            response = run_job(job)
            describe_job(response)
            failed |= response["status"] != "success"
        except GraphicSyncError as exc:
            say(f"Publicação recusada: {exc.message}")
            failed = True
    reply = answer_request(root)
    if reply:
        describe_reply(reply)
        failed |= "error" in reply
    return failed


def command_run(args):
    # "Copiar como caminho", no Explorador do Windows, traz aspas.
    typed = args.project or input("Pasta GraphicSync do projeto (ao lado do .pln): ")
    if not typed.strip(' "'):
        raise GraphicSyncError("path_missing", "Falta indicar a pasta.")
    root = Path(typed.strip(' "')).resolve()
    if not root.is_dir():
        raise GraphicSyncError("path_missing", f"A pasta não existe: {root}")
    if (root / "graphicsync.manifest.json").exists():
        write_layouts(Project(root).load())
    if args.once:
        return None, None, int(work_once(root))
    say(f"Graphic Sync {__version__} à espera em {root}\nDeixe esta janela aberta enquanto trabalha. Ctrl+C para sair.")
    problem = None
    try:
        with Pulse(lambda: [root]):
            while True:
                try:
                    work_once(root)
                except OSError as exc:  # ficheiro ocupado ou disco desligado: tenta na volta seguinte
                    if str(exc) != problem:
                        say(f"Erro de ficheiro: {exc}")
                    problem = str(exc)
                time.sleep(args.interval)
    except KeyboardInterrupt:
        say("Terminado.")
    return None, None, 0


def command_import(args):
    response = import_pdf(args.project, args.pdf, args.name, args.id)
    if not args.json:
        describe_job(response)
    return response, None, int(response["status"] != "success")


def command_status(args):
    m = Project(args.project).load().manifest
    lines = [f"Projeto {m['project_id']}, última sincronização: {m['last_sync_utc'] or 'nunca'}"]
    data = {"project_id": m["project_id"], "last_sync_utc": m["last_sync_utc"], "layouts": []}
    for layout in m["layouts"]:
        guid = layout["source_layout_guid"]
        objects = [o for o in m["objects"] if o["source_layout_guid"] == guid]
        unresolved = sum(o["status"] == "unresolved" for o in objects)
        alive = sum(o["status"] != "removed" for o in objects)
        row = {"guid": guid, "id": layout["source_layout_id"], "name": layout["source_layout_name"],
               "status": layout["status"], "pdf": layout["output_path"], "objects": alive, "unresolved": unresolved,
               "warnings": layout["warnings"], "instances": []}
        data["layouts"].append(row)
        lines += [f"\nLayout {row['id']} {row['name']}".rstrip(), f"  {guid}",
                  f"  {alive} objetos" + (f", {unresolved} por resolver" if unresolved else "")]
        for i in m["instances"]:
            if i["source_layout_guid"] != guid:
                continue
            current = i["last_applied_source_hash"] == layout["source_hash"]
            local = [{"object": o["source_object_id"], "property": o["property"], "status": o["override_status"]}
                     for o in m["overrides"] if o["destination_instance_id"] == i["destination_instance_id"]]
            row["instances"].append({
                "id": i["destination_instance_id"], "name": i["instance_name"], "state": i["instance_state"],
                "up_to_date": current, "local_changes": local, "deleted_objects": i["deleted_object_ids"]})
            lines.append(f"  instância {i['destination_instance_id']} \"{i['instance_name']}\": "
                         f"{i['instance_state']}, {'em dia' if current else 'por atualizar'}")
            lines += [f"    {o['object']} {o['property']}: alteração local ({o['status']})" for o in local]
            lines += [f"    {object_id}: apagado no Affinity" for object_id in i["deleted_object_ids"]]
    return data, "\n".join(lines), 0


def locked(action):
    """Comando que altera o manifesto com o projeto trancado."""
    def run(args):
        project = Project(args.project)
        if not project.manifest_path.exists():
            raise GraphicSyncError("path_missing", f"Não há projeto Graphic Sync em {project.root}")
        with project.lock():
            message = action(project, args)
        return {"message": message}, message, 0
    return run


def do_resolve(project, args):
    planning.resolve_conflict(project.load(), args.instance, args.object, args.keep, args.property)
    return "Decisão registada. Sincronize de novo no Affinity."


def do_reset(project, args):
    planning.reset_override(project.load(), args.instance, args.object, args.property)
    return "A versão do Archicad volta na próxima sincronização."


def do_restore(project, args):
    planning.restore_deleted(project.load(), args.instance, args.object)
    return "O objeto volta na próxima sincronização."


def do_detach(project, args):
    planning.detach(project.load(), args.instance)
    return "Instância desligada: não volta a ser atualizada."


def do_accept(project, args):
    return f"{accept_ambiguous(project.load(), args.layout)} objeto(s) antigos substituídos pelos do PDF atual."


def do_rollback(project, args):
    project.restore_backup()
    return "Reposta a versão anterior do manifesto. O documento Affinity não foi alterado."


def command_validate(args):
    errors = validate(read_json(args.manifest, "o manifesto"))
    return {"valid": not errors, "errors": errors}, "\n".join([*errors, "inválido" if errors else "válido"]), int(bool(errors))


def save_image(path, data, found):
    path = Path(path).resolve()
    if path.suffix.lower() != ".png":
        raise GraphicSyncError("image_format", "A imagem tem de ter a extensão .png.")
    write_atomic(path, changes.preview(data, found))
    return str(path)


def report(found, title):
    """Texto para uma pessoa: contagens e os textos afetados, que são o que se reconhece."""
    lines = [f"{title}: {changes.summary(found)}"]
    for row in changes.describe(found)["objects"]:
        if row["type"] == "text" and len(lines) <= 20:
            before = f"\"{row['previous_text']}\" -> " if "previous_text" in row else ""
            lines.append(f"  {changes.MARKS[row['change']][0]} {before}\"{row['text']}\"")
    return "\n".join(lines)


def command_compare(args):
    old, new = (Path(p).read_bytes() for p in (args.old, args.new))
    found = changes.compare(old, new)
    data, text = changes.describe(found), report(found, "Diferenças")
    if args.image:
        data["image"] = save_image(args.image, new, found)
        text += f"\nImagem: {data['image']}"
    return data, text, 0


def command_changes(args):
    project = Project(args.project).load()
    rows = [(i, found) for i, found in changes.pending(project)
            if not args.instance or i["destination_instance_id"] == args.instance]
    if args.instance and not rows:
        project.instance(args.instance)  # erro claro se não existir
    data, lines = {"instances": []}, []
    for instance, found in rows:
        layout = project.layout(instance["source_layout_guid"])
        row = {"id": instance["destination_instance_id"], "name": instance["instance_name"],
               "layout": layout["source_layout_name"], **changes.describe(found)}
        lines.append(report(found, f"{instance['instance_name']} ({instance['destination_instance_id']})"))
        if args.images and any(found.values()):
            row["image"] = save_image(Path(args.images) / f"{instance['destination_instance_id']}.png",
                                      changes.layout_pdf(project, instance["source_layout_guid"]), found)
            lines.append(f"  imagem: {row['image']}")
        data["instances"].append(row)
    return data, "\n".join(lines) or "Ainda não há Layouts colocados num documento.", 0


def build_parser():
    parser = argparse.ArgumentParser(prog="graphicsync", description="Sincronização de Layouts Archicad para o Affinity.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, function, text, *arguments, json_output=True):
        sub = commands.add_parser(name, help=text, description=text)
        sub.set_defaults(json=False)
        if json_output:
            sub.add_argument("--json", action="store_true", help="responde em JSON, para outros programas")
        for argument in arguments:
            sub.add_argument(argument)
        sub.set_defaults(function=function)
        return sub

    run = add("run", command_run, "Fica à espera de publicações do Archicad e de pedidos do Affinity.", "project", json_output=False)
    run.add_argument("--once", action="store_true", help="trata o que está pendente e sai")
    run.add_argument("--interval", type=float, default=0.5, help="segundos entre verificações")
    importer = add("import", command_import, "Importa um PDF publicado à mão, sem o Add-On.", "project", "pdf")
    importer.add_argument("--name", help="nome do Layout; usar sempre o mesmo (por omissão, o do ficheiro)")
    importer.add_argument("--id", default="", help="ID do Layout, só para mostrar")
    add("status", command_status, "Mostra Layouts, instâncias, alterações locais e conflitos.", "project")
    resolve = add("resolve", locked(do_resolve), "Decide um conflito.", "project", "instance", "object")
    resolve.add_argument("--keep", choices=("local", "source"), required=True,
                         help="local: fica a versão do Affinity; source: aceita a do Archicad")
    resolve.add_argument("--property")
    reset = add("reset", locked(do_reset), "Desiste de uma alteração local.", "project", "instance", "object")
    reset.add_argument("--property")
    add("restore", locked(do_restore), "Repõe um objeto apagado no Affinity.", "project", "instance", "object")
    add("detach", locked(do_detach), "Deixa de sincronizar uma instância.", "project", "instance")
    add("accept-ambiguous", locked(do_accept), "Aceita o PDF atual onde a correspondência é ambígua.", "project", "layout")
    add("rollback", locked(do_rollback), "Repõe a versão anterior do manifesto.", "project")
    pending = add("changes", command_changes, "Mostra o que a próxima sincronização traz, sem alterar nada.", "project")
    pending.add_argument("--instance", help="só esta instância")
    pending.add_argument("--images", metavar="PASTA", help="grava aí uma imagem por instância com alterações")
    compare = add("compare", command_compare, "Compara dois PDFs do mesmo Layout, sem alterar o projeto.", "old", "new")
    compare.add_argument("--image", metavar="FICHEIRO.png", help="grava uma imagem com as diferenças marcadas")
    add("validate", command_validate, "Valida um manifesto.", "manifest")
    return parser


def main(argv=None):
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    try:
        data, text, code = args.function(args)
        if args.json:
            say(json.dumps(data, ensure_ascii=False, indent=1))
        elif text:
            say(text)
        return code
    except GraphicSyncError as exc:
        error = {"code": exc.code, "message": exc.message}
        print(f"Erro: {exc.message}", file=sys.stderr)
    except EOFError:
        error = {"code": "path_missing", "message": "Falta indicar a pasta."}
        print("Erro: falta indicar a pasta.", file=sys.stderr)
    except OSError as exc:
        error = {"code": "file_error", "message": str(exc)}
        print(f"Erro de ficheiro: {exc}", file=sys.stderr)
    if args.json:
        say(json.dumps({"error": error}, ensure_ascii=False, indent=1))
    return 2


if __name__ == "__main__":
    sys.exit(main())
