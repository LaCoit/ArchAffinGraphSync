"""O motor sempre ligado: vários projetos, PDFs vigiados e pedidos do Affinity, num só processo.

A pasta de trabalho é <utilizador>/GraphicSync. O script do Affinity encontra-a sozinho, por isso só essa
pasta precisa de autorização, estejam os PDFs onde estiverem.

    folhas.json                 as folhas que se podem colocar, para o script
    <projeto>/                  um por projeto; é a única pasta a autorizar no Affinity, com tudo lá dentro
    <projeto>/PDF               os PDFs que aqui aparecem são adicionados sozinhos
    <projeto>/Ficheiros Affinity    para o utilizador guardar os .af
    <projeto>/affinity/motor.json   sinal de vida, enquanto o motor estiver aberto
"""
import contextlib
import hashlib
import json
import re
import threading
import time
from pathlib import Path

from . import GraphicSyncError
from . import bundle
from . import plan as planning
from .exchange import answer_request, import_pdf, layout_card, pending_jobs, run_job, write_layouts
from .jobs import accept_ambiguous
from .sources import Sources, layout_guid, refresh, signature
from .store import Project, discard, read_json, write_json

BEAT_SECONDS = 2
CATALOGUE = "folhas.json"
PDF, DOCUMENTS = "PDF", "Ficheiros Affinity"


def default_hub():
    return Path.home() / "GraphicSync"


class Pulse:
    """Diz ao script que o motor está vivo, mesmo a meio de uma folha que demora minutos a ler."""

    def __init__(self, roots):
        self.roots, self.stopped = roots, threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def __enter__(self):
        self.beat()
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stopped.set()
        self.thread.join()
        for root in self.roots():
            discard(Path(root) / "affinity" / "motor.json")

    def _run(self):
        while not self.stopped.wait(BEAT_SECONDS):
            self.beat()

    def beat(self):
        text = json.dumps({"time_ms": int(time.time() * 1000)})
        for root in self.roots():
            folder = Path(root) / "affinity"
            with contextlib.suppress(OSError):  # aberto pelo script por instantes: fica para a próxima batida
                folder.mkdir(exist_ok=True)
                (folder / "motor.json").write_text(text, encoding="utf-8")


def project_folder(hub, pdf):
    """PDFs da mesma pasta são do mesmo projeto. Respeita projetos que já existam ao lado do PDF."""
    beside = pdf.parent / "GraphicSync"
    if (beside / "graphicsync.manifest.json").exists():
        return beside
    if pdf.parent.name == PDF and pdf.parent.parent.parent == hub:
        return pdf.parent.parent
    # Até à 0.10.0 o nome levava um código; os projetos que já existem continuam onde estão.
    before = hub / f"{readable(pdf.parent.name)}-{hashlib.sha256(str(pdf.parent).casefold().encode()).hexdigest()[:6]}"
    if before.exists():
        return before
    for path in hub.glob("*/.graphicsync/sources.json"):
        root = path.parent.parent
        if pdf.parent in Sources(root).folders():
            return root
    return free_folder(hub, pdf.parent.name)


def readable(name):
    return re.sub(r"[^\w -]", "", name).strip()[:40].strip() or "Projeto"


def free_folder(hub, name):
    name = readable(name)
    return next(f for f in (hub / (name if n == 1 else f"{name} ({n})") for n in range(1, 1000)) if not f.exists())


class Service:
    """Todos os métodos que mexem em projetos correm na mesma linha de execução."""

    def __init__(self, hub=None, report=print):
        self.hub, self.report = Path(hub or default_hub()), report
        self.hub.mkdir(parents=True, exist_ok=True)
        path = self.hub / CATALOGUE
        known = read_json(path, "a lista de folhas")["projects"] if path.exists() else []
        self.roots = [Path(p["folder"]) for p in known]
        self.last_seen, self.problems, self.cache, self.refused = {}, {}, {}, {}
        for root in self.present():
            Sources(root).adopt()
        with contextlib.suppress(OSError):  # aberto pelo Affinity: fica para a próxima vez
            bundle.deliver(bundle.CODE, self.hub)
        self.write_catalogue()

    def present(self):
        """Projetos cuja pasta existe agora: um disco externo pode estar desligado."""
        return [r for r in self.roots if (r / "graphicsync.manifest.json").exists()]

    # --- folhas ------------------------------------------------------------------

    def add(self, path):
        """Um PDF, ou a pasta GraphicSync de um projeto (a que o Add-On cria ao lado do .pln)."""
        (self.add_project if Path(path).is_dir() else self.add_pdf)(path)

    def add_pdf(self, path):
        pdf = Path(path).resolve()
        if pdf.suffix.lower() != ".pdf":
            raise GraphicSyncError("not_pdf", f"{pdf.name} não é um PDF.")
        root = project_folder(self.hub, pdf)
        self.report(f"A ler {pdf.name}...")
        response = import_pdf(root, pdf)
        self._remember(root)
        self._tell(pdf.stem, response)

    def project_name(self, root):
        return root.name if root.parent == self.hub else root.parent.name

    def new_project(self, name):
        """Pastas prontas a usar, dentro da que o Affinity já conhece. Devolve a do projeto."""
        root = free_folder(self.hub, name)
        root.mkdir()
        self._remember(root)
        self.report(f"Projeto {root.name} criado. Exporte os PDFs do Archicad para {root / PDF}")
        return root

    def add_project(self, path):
        root = Path(path).resolve()
        if not (root / "graphicsync.manifest.json").exists() and not (root / ".staging").exists():
            raise GraphicSyncError("path_missing", f"Não há projeto Graphic Sync em {root}")
        self._remember(root)
        if root in self.present():
            Sources(root).adopt()
            self.write_catalogue()

    def replace_pdf(self, root, name, path):
        """O mesmo Layout passou a ser exportado com outro nome ou para outra pasta."""
        self.report(f"A ler {Path(path).name}...")
        self._tell(name, import_pdf(root, path, name))
        self.write_catalogue()

    def forget(self, root, name):
        Sources(root).forget(name)
        self.write_catalogue()

    def _remember(self, root):
        if root.parent == self.hub:
            for folder in (PDF, DOCUMENTS):
                (root / folder).mkdir(exist_ok=True)
        if root not in self.roots:
            self.roots.append(root)
        self.write_catalogue()

    def _tell(self, name, response):
        for error in response["errors"]:
            self.report(f"{name}: {error['message']}")
        if not response["errors"]:
            self.report(f"{name}: " + ("lido. Já pode ser usado no Affinity." if response["changed_layouts"]
                                       else "sem alterações."))
        for warning in response["warnings"]:
            self.report(f"  aviso: {warning}")

    def write_catalogue(self):
        projects = []
        for root in self.roots:
            layouts = []
            if (root / "graphicsync.manifest.json").exists():
                project, sources = Project(root).load(), Sources(root)
                write_layouts(project)
                hidden = {r["name"] for r in sources.rows if not r["path"]}
                layouts = [layout_card(row) for row in project.manifest["layouts"]
                           if row["status"] not in ("removed", "orphaned") and row["source_layout_name"] not in hidden]
            projects.append({"folder": str(root), "layouts": layouts})
        write_json(self.hub / CATALOGUE, {"projects": projects})
        self.cache.clear()

    # --- trabalho ----------------------------------------------------------------

    def step(self):
        """Uma volta: publicações do Add-On, pedidos do Affinity e PDFs exportados de novo."""
        for root in self.roots:
            try:
                self._step(root)
                self.problems.pop(root, None)
            except (GraphicSyncError, OSError) as exc:
                if self.problems.get(root) != str(exc):
                    self.report(f"{root.name}: {exc}")
                self.problems[root] = str(exc)

    def _step(self, root):
        for job in pending_jobs(root):
            self.report("A ler a publicação do Archicad...")
            self._tell(self.project_name(root), run_job(job))
            self.write_catalogue()
        self._collect(root)
        if root not in self.present():
            return
        reply = answer_request(root)
        if reply:
            self.cache.pop(root, None)
            self._tell_reply(reply)
        ready = []
        for row in Sources(root).watched():
            now, key = signature(row["path"]), (root, row["name"])
            # Duas voltas com o mesmo tamanho e data: a exportação já acabou.
            if now and now != row["seen"] and now == self.last_seen.get(key):
                ready.append(row)
            self.last_seen[key] = now
        if ready:
            self.report(f"{', '.join(r['name'] for r in ready)}: PDF novo, a ler...")
            responses, warnings = refresh(root, import_pdf, ready)
            for response in responses:
                changed = bool(response["changed_layouts"])
                self.report("  Lido. Execute o Graphic Sync no Affinity para atualizar." if changed else "  Sem alterações.")
            if not responses and not warnings:
                self.report("  Sem alterações.")
            for warning in warnings:
                self.report(f"  {warning}")
            self.write_catalogue()

    def _collect(self, root):
        """PDFs novos na pasta PDF do projeto. Os retirados da lista não voltam sozinhos."""
        if root.parent != self.hub or not (root / PDF).is_dir():
            return
        known = {r["name"] for r in Sources(root).rows}
        for pdf in sorted((root / PDF).glob("*.pdf")):
            now = signature(pdf)
            if pdf.stem in known or not now or self.refused.get(pdf) == now:
                continue
            if self.last_seen.get(pdf) == now:  # duas voltas iguais: a exportação já acabou
                try:
                    self.add_pdf(pdf)
                except GraphicSyncError as exc:
                    self.refused[pdf] = now
                    self.report(f"{pdf.name}: {exc.message}")
            self.last_seen[pdf] = now

    def _tell_reply(self, reply):
        if "error" in reply:
            self.report(f"Affinity: {reply['error']['message']}")
        elif "plan" in reply:
            count = sum(len(i["operations"]) for i in reply["plan"]["instances"])
            self.report(f"Affinity: {count} alteração(ões) para aplicar." if count else "Affinity: está tudo em dia.")
        elif reply.get("confirmed"):
            self.report("Affinity: documento atualizado.")

    # --- o que a janela mostra ------------------------------------------------------

    def sheets(self):
        """Uma linha por folha: nome, PDF e estado em palavras."""
        rows = []
        for root in self.present():
            path = root / "graphicsync.manifest.json"
            sources = Sources(root)
            key = (signature(path), signature(sources.path))
            if self.cache.get(root, (None,))[0] != key:
                self.cache[root] = key, Project(root).load().manifest
            rows += self._sheets(root, self.cache[root][1], sources)
        return rows

    def _sheets(self, root, manifest, sources):
        rows = []
        for layout in manifest["layouts"]:
            name, guid = layout["source_layout_name"], layout["source_layout_guid"]
            source = sources.find(name)
            if source and not source["path"] or layout["status"] in ("removed", "orphaned"):
                continue
            placed = [i for i in manifest["instances"]
                      if i["source_layout_guid"] == guid and i["instance_state"] not in ("detached", "orphaned")]
            conflicts = self._conflicts(root, manifest, guid)
            similar = sum(o["source_layout_guid"] == guid and o["status"] == "unresolved" for o in manifest["objects"])
            if similar:
                conflicts.append({"root": root, "layout": guid, "name": f"{similar} objetos muito parecidos entre si"})
            missing = source and signature(source["path"]) is None
            if missing:
                state = "PDF não encontrado"
            elif source and source["error"]:
                state = f"Erro no PDF: {source['error']}"
            elif conflicts:
                state = f"{len(conflicts)} decisão(ões) por tomar"
            elif not placed:
                state = "Pronta a colocar no Affinity"
            elif any(i["last_applied_source_hash"] != layout["source_hash"] for i in placed):
                state = "Há alterações: atualizar no Affinity"
            else:
                state = "Em dia"
            rows.append({"root": root, "name": name, "pdf": source["path"] if source else "publicado pelo Add-On",
                         "watched": bool(source), "state": state, "conflicts": conflicts})
        return rows

    def _conflicts(self, root, manifest, guid):
        objects = {o["source_object_id"]: o for o in manifest["objects"] if o["source_layout_guid"] == guid}
        found = {}
        for row in manifest["overrides"]:
            if row["source_layout_guid"] != guid or row["override_status"] not in ("conflict", "orphaned"):
                continue
            key = row["destination_instance_id"], row["source_object_id"]
            entry = found.setdefault(key, {
                "root": root, "instance": key[0], "object": key[1], "name": planning.describe_object(objects.get(key[1])),
                "removed": row["override_status"] == "orphaned", "what": []})
            entry["what"].append(planning.PROPERTY_NAMES.get(row["property"], "o objeto"))
        return list(found.values())

    def resolve(self, conflict, keep):
        project = Project(conflict["root"])
        with project.lock():
            if "layout" in conflict:
                accept_ambiguous(project.load(), conflict["layout"])
            else:
                planning.resolve_conflict(project.load(), conflict["instance"], conflict["object"], keep)
        self.cache.pop(conflict["root"], None)
        self.report("Decisão registada. Execute o Graphic Sync no Affinity para a aplicar.")
