"""Linha de comandos do Graphic Sync."""
import argparse
import json
import sys
import time
from pathlib import Path

from . import GraphicSyncError, __version__
from . import plan as planning
from .exchange import answer_request, import_pdf, pending_jobs, run_job, write_layouts
from .jobs import accept_ambiguous
from .store import Project, read_json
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
    root = Path(args.project).resolve()
    if not root.is_dir():
        raise GraphicSyncError("path_missing", f"A pasta não existe: {root}")
    if (root / "graphicsync.manifest.json").exists():
        write_layouts(Project(root).load())
    if args.once:
        return int(work_once(root))
    say(f"Graphic Sync {__version__} à espera em {root}\nDeixe esta janela aberta enquanto trabalha. Ctrl+C para sair.")
    problem = None
    try:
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
    return 0


def command_import(args):
    response = import_pdf(args.project, args.pdf, args.name, args.id)
    describe_job(response)
    return int(response["status"] != "success")


def command_status(args):
    m = Project(args.project).load().manifest
    say(f"Projeto {m['project_id']}, última sincronização: {m['last_sync_utc'] or 'nunca'}")
    for layout in m["layouts"]:
        objects = [o for o in m["objects"] if o["source_layout_guid"] == layout["source_layout_guid"]]
        unresolved = sum(o["status"] == "unresolved" for o in objects)
        say(f"\nLayout {layout['source_layout_id']} {layout['source_layout_name']}".rstrip()
            + f"\n  {layout['source_layout_guid']}"
            + f"\n  {sum(o['status'] != 'removed' for o in objects)} objetos" + (f", {unresolved} por resolver" if unresolved else ""))
        for i in m["instances"]:
            if i["source_layout_guid"] != layout["source_layout_guid"]:
                continue
            state = "em dia" if i["last_applied_source_hash"] == layout["source_hash"] else "por atualizar"
            say(f"  instância {i['destination_instance_id']} \"{i['instance_name']}\": {i['instance_state']}, {state}")
            for o in m["overrides"]:
                if o["destination_instance_id"] == i["destination_instance_id"]:
                    say(f"    {o['source_object_id']} {o['property']}: alteração local ({o['override_status']})")
            for object_id in i["deleted_object_ids"]:
                say(f"    {object_id}: apagado no Affinity")
    return 0


def locked(action):
    """Comando que altera o manifesto com o projeto trancado."""
    def run(args):
        project = Project(args.project)
        if not project.manifest_path.exists():
            raise GraphicSyncError("path_missing", f"Não há projeto Graphic Sync em {project.root}")
        with project.lock():
            say(action(project, args))
        return 0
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
    for error in errors:
        say(error)
    say("inválido" if errors else "válido")
    return int(bool(errors))


def command_compare(args):
    from .pdf_scene import object_hash, read_scene
    from .matching import match_objects
    old, new = (read_scene(Path(p).read_bytes())["objects"] for p in (args.old, args.new))
    match = match_objects({str(i): o for i, o in enumerate(old)}, new)
    changed = sum(object_hash(old[int(o)]) != object_hash(new[n]) for n, o in match.pairs.items())
    say(json.dumps({"iguais": len(match.pairs) - changed, "alterados": changed, "novos": len(match.new),
                    "removidos": len(match.removed), "ambiguos": len(match.ambiguous_new)}, ensure_ascii=False))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="graphicsync", description="Sincronização de Layouts Archicad para o Affinity.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, function, text, *arguments):
        sub = commands.add_parser(name, help=text, description=text)
        for argument in arguments:
            sub.add_argument(argument)
        sub.set_defaults(function=function)
        return sub

    run = add("run", command_run, "Fica à espera de publicações do Archicad e de pedidos do Affinity.", "project")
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
    add("compare", command_compare, "Compara dois PDFs, sem gravar nada.", "old", "new")
    add("validate", command_validate, "Valida um manifesto.", "manifest")
    return parser


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    try:
        return args.function(args)
    except GraphicSyncError as exc:
        print(f"Erro: {exc.message}", file=sys.stderr)
    except OSError as exc:
        print(f"Erro de ficheiro: {exc}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
