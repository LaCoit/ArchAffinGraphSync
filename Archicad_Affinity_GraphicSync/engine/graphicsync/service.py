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
import os
import re
import threading
import time
import traceback
from pathlib import Path

from . import GraphicSyncError
from . import archicad, bundle
from . import plan as planning
from .exchange import PASSING, answer_request, import_pdf, layout_card, ordered, pending_jobs, run_job, write_layouts
from .jobs import accept_ambiguous
from .recycle import recycle
from .sources import DAMAGED, Sources, layout_guid, refresh, signature
from .store import Project, discard, read_json, write_json

BEAT_SECONDS = 2
ARCHICAD_SECONDS = 2  # de quanto em quanto se vê que projetos estão abertos
LAST = "last.json"  # o último passo de cada projeto, para quem volta noutro dia
CATALOGUE = "folhas.json"
PDF, DOCUMENTS = "PDF", "Ficheiros Affinity"
RETRY_SECONDS = 20  # um PDF ocupado: não vale a pena insistir a cada volta
RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)$", re.IGNORECASE)  # nomes que o Windows não deixa usar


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
    if pdf.parent.name == PDF and pdf.parent.parent.parent in (hub, hub.resolve()):
        return hub / pdf.parent.parent.name  # escrito como o Affinity o autorizou, mesmo que a pasta seja um atalho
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
    name = re.sub(r"[^\w -]", "", name).strip()[:40].strip() or "Projeto"
    return f"Projeto {name}" if RESERVED.match(name) else name


def free_folder(hub, name):
    name = readable(name)
    return next(f for f in (hub / (name if n == 1 else f"{name} ({n})") for n in range(1, 1000)) if not f.exists())


class Service:
    """Todos os métodos que mexem em projetos correm na mesma linha de execução."""

    def __init__(self, hub=None, report=print):
        self.hub, self.report = Path(hub or default_hub()), report
        self.hub.mkdir(parents=True, exist_ok=True)
        self.last_seen, self.problems, self.cache, self.refused, self.retry, self.names = {}, {}, {}, {}, {}, {}
        self.told = {}  # o que já se disse e continua por resolver
        self.current, self.waiting, self.looked = [], [], 0.0
        self.reading = None  # a publicação do Archicad que se está a ler, para a janela do progresso
        self.layouts = self._known()  # as folhas de cada projeto, tal como se leram da última vez
        self.roots = list(self.layouts)
        for root in self.present():
            self._guard(root, "abrir", self._adopt, root)
        try:
            bundle.deliver(bundle.CODE, self.hub)
        except OSError as exc:
            self.report(f"Não foi possível atualizar o script do Affinity ({exc}). Feche e volte a abrir este programa.")
        with contextlib.suppress(OSError):
            self.look_at_archicad()
            self.write_catalogue()

    def look_at_archicad(self):
        """`current`: pastas dos projetos abertos no Archicad; com ele fechado, as dos últimos que estiveram.
        `waiting`: .pln abertos que ainda não enviaram folhas. Devolve se mudou."""
        self.looked = time.monotonic()
        try:
            opened = [a["project"] for a in archicad.running(self.hub) if a["project"]]
        except OSError:
            return False
        current, waiting = self.current, []
        if opened:
            current = []
            for pln in opened:
                found = [r for r in self.roots if archicad.belongs(r, pln)]
                current += [r for r in found if r not in current]
                if not found:
                    waiting.append(Path(pln).stem)
        changed = (current, waiting) != (self.current, self.waiting)
        self.current, self.waiting = current, waiting
        return changed

    def shown(self, root):
        """Falso para os projetos que se escondem por haver outro aberto no Archicad."""
        return root in self.current if self.current or self.waiting else True

    def _note(self, root, text):
        with contextlib.suppress(OSError):
            folder = root / ".graphicsync"
            if folder.is_dir():
                write_json(folder / LAST, {"time": time.time(), "text": text})

    def summary(self):
        """Onde ficou cada projeto à vista: o que se diz ao abrir."""
        lines = []
        for root in [r for r in self.present() if self.shown(r)]:
            rows = self._guard(root, "ler", self._project_sheets, root) or []
            if not rows:
                continue
            states = [r["state"] for r in rows]
            todo = [f"{n} {text}" for n, text in (
                (sum(s.startswith("Há alterações") for s in states), "por atualizar no Affinity"),
                (sum(s.startswith("Pronta") for s in states), "por colocar"),
                (sum(len(r["conflicts"]) for r in rows), "decisão(ões) por tomar"),
                (sum(s.startswith(("PDF não", "Erro")) for s in states), "com problemas")) if n]
            text = f"{self.project_name(root)}: {len(rows)} folha(s); " + (", ".join(todo) or "tudo em dia") + "."
            with contextlib.suppress(Exception):
                last = read_json(root / ".graphicsync" / LAST, "o último passo")
                text += f" Último passo ({time.strftime('%d/%m %H:%M', time.localtime(last['time']))}): {last['text']}"
            lines.append(text)
        return lines

    def _adopt(self, root):
        Sources(root).adopt()
        damaged = root / ".graphicsync" / DAMAGED
        if damaged.exists():
            self.report(f"{self.project_name(root)}: a lista de PDFs estava estragada e foi refeita. Se faltar algum, adicione-o outra vez.")
            discard(damaged)

    def _tell_once(self, key, text):
        if self.told.get(key) != text:
            self.report(text)
        self.told[key] = text

    def _known(self):
        path = self.hub / CATALOGUE
        for attempt in range(10):
            try:
                rows = read_json(path, "a lista de folhas")["projects"] if path.exists() else []
                self.current = [Path(p["folder"]) for p in rows if p.get("current")]
                return {Path(p["folder"]): p.get("layouts", []) for p in rows}
            except GraphicSyncError as exc:
                if exc.code != "file_unreadable":
                    break
                time.sleep(0.2)
            except (KeyError, TypeError, AttributeError):
                break
        self.report("A lista de projetos estava estragada e foi refeita. Se faltar algum, envie-o outra vez do Archicad.")
        return {p.parent: [] for p in sorted(self.hub.glob("*/graphicsync.manifest.json"))}

    def _guard(self, root, part, function, *args):
        """Um problema num projeto diz-se uma vez e não para os outros."""
        try:
            result = function(*args)
        except Exception as exc:
            expected = isinstance(exc, (GraphicSyncError, OSError))
            text = str(exc) if expected else f"Erro inesperado ({type(exc).__name__}): {exc}"
            if self.problems.get((root, part)) != text:
                self.report(f"{self.project_name(root)}: {text}")
                if not expected:
                    traceback.print_exc()
            self.problems[root, part] = text
            return None
        self.problems.pop((root, part), None)
        return result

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
        if pdf not in self.told:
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

    def projects(self):
        """[{root, name, found, sheets, documents}] de todos, também os que ainda não têm folhas."""
        rows = []
        for root in self.roots:
            found = root.is_dir()
            rows.append({"root": root, "name": self.project_name(root), "found": found, "sheets": len(self.layouts.get(root, [])),
                         "documents": sorted(p.name for p in root.rglob("*.af")) if found else []})
        return sorted(rows, key=lambda r: r["name"].casefold())

    def delete_project(self, root):
        """A pasta do projeto vai para a Reciclagem. Se já lá não estiver, sai só da lista."""
        if root not in self.roots or root == self.hub or root in self.hub.parents:
            raise GraphicSyncError("path_missing", "Esse projeto já não está na lista.")
        ours = root.parent == self.hub or root.name == "GraphicSync"  # as que nós criámos; outra qualquer não é para apagar
        position = self.roots.index(root)
        self.current = [r for r in self.current if r != root]
        self.roots.remove(root)  # antes de mexer na pasta: o sinal de vida não a pode voltar a criar
        try:
            if ours and root.is_dir():
                recycle(root)
        except Exception:
            self.roots.insert(position, root)
            raise
        for memory in (self.layouts, self.names, self.cache):
            memory.pop(root, None)
        for memory in (self.last_seen, self.problems, self.refused, self.retry, self.told):
            for key in [k for k in memory if root in ((k[0],) if isinstance(k, tuple) else (k, *Path(k).parents))]:
                del memory[key]
        self.write_catalogue()
        self.report(f"Projeto {self.project_name(root)} " + ("apagado. A pasta está na Reciclagem." if ours and not root.exists()
                                                             else f"retirado da lista. A pasta continua em {root}"))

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
        for root in self.roots:
            if (root / "graphicsync.manifest.json").exists():
                self._guard(root, "ler", self._read_layouts, root)
        self._save_catalogue()

    def _save_catalogue(self):
        projects = [{"folder": str(r), "name": self.project_name(r), "current": r in self.current,
                     "layouts": self.layouts.get(r, [])} for r in self.roots]
        write_json(self.hub / CATALOGUE, {"projects": projects, "filtered": bool(self.current or self.waiting),
                                          "waiting": self.waiting})
        self.cache.clear()

    def _read_layouts(self, root):
        project, sources = Project(root).load(), Sources(root)
        hidden = {layout_guid(project.manifest["project_id"], r["name"]) for r in sources.rows if not r["path"]}
        self.layouts[root] = ordered(layout_card(row) for row in project.manifest["layouts"]
                                     if row["status"] not in ("removed", "orphaned") and row["source_layout_guid"] not in hidden)
        write_layouts(project)

    # --- trabalho ----------------------------------------------------------------

    def step(self):
        """Uma volta: publicações do Add-On, pedidos do Affinity e PDFs exportados de novo."""
        if time.monotonic() - self.looked >= ARCHICAD_SECONDS and self.look_at_archicad():
            self._save_catalogue()
        for root in list(self.roots):
            self._guard(root, "publicação", self._jobs, root)
            self._guard(root, "pasta PDF", self._collect, root)
            if root in self.present():
                self._guard(root, "pedido", self._answer, root)
                self._guard(root, "PDF", self._watch, root)

    def _jobs(self, root):
        for job in pending_jobs(root):
            if time.monotonic() < self.retry.get(job, 0):
                return  # as seguintes esperam: são mais recentes e têm de ficar por cima
            if job not in self.told:
                self.report("A ler a publicação do Archicad...")
            def reading(sheet, total, name):
                self.reading = {"step": "read", "sheet": sheet, "total": total, "name": name, "changed": time.time()}
            try:
                response = run_job(job, reading)
            except GraphicSyncError as exc:
                if exc.code not in PASSING:
                    raise
                self.retry[job] = time.monotonic() + RETRY_SECONDS
                self._tell_once(job, f"{self.project_name(root)}: {exc.message} A publicação do Archicad fica à espera.")
                return
            finally:
                if self.reading:
                    self.reading = {"step": "done", "total": self.reading["total"], "changed": time.time()}
            self.told.pop(job, None)
            self._tell(self.project_name(root), response)
            self.write_catalogue()
            self._note(root, "folhas recebidas do Archicad.")
            self.looked = 0.0  # um projeto novo passa já a ser o que se mostra

    def _answer(self, root):
        reply = answer_request(root)
        if reply:
            self.cache.pop(root, None)
            self._tell_reply(reply)
            if reply.get("confirmed"):
                self._note(root, "documento do Affinity atualizado.")

    def _watch(self, root):
        ready = []
        for row in Sources(root).watched():
            now, key = signature(row["path"]), (root, row["name"])
            if time.monotonic() < self.retry.get(key, 0):
                continue
            # Duas voltas com o mesmo tamanho e data: a exportação já acabou.
            if now and now != row["seen"] and now == self.last_seen.get(key):
                ready.append(row)
            self.last_seen[key] = now
        if ready:
            keys = {(root, r["name"]) for r in ready}
            again = keys <= self.told.keys()
            if not again:
                self.report(f"{', '.join(r['name'] for r in ready)}: PDF novo, a ler...")
            responses, warnings = refresh(root, import_pdf, ready)
            read = {(root, r["name"]): r["seen"] for r in Sources(root).watched()}
            if again:
                warnings = [w for w in warnings if not any(w in self.told[key] for key in keys)]
            for key in keys:
                if read.get(key) == self.last_seen[key]:
                    self.told.pop(key, None)
                else:  # por ler, e o ficheiro é o mesmo
                    self.retry[key] = time.monotonic() + RETRY_SECONDS
                    self.told[key] = [*self.told.get(key, []), *warnings]
            for response in responses:
                if response["errors"]:
                    continue  # vem nos avisos
                changed = bool(response["changed_layouts"])
                if changed:
                    self._note(root, "PDF novo lido.")
                self.report("  Lido. Execute o Graphic Sync no Affinity para atualizar." if changed else "  Sem alterações.")
            if not responses and not warnings and not again:
                self.report("  Sem alterações.")
            for warning in warnings:
                self.report(f"  {warning}")
            self.write_catalogue()

    def _collect(self, root):
        """PDFs novos na pasta PDF do projeto. Os retirados da lista não voltam sozinhos."""
        if root.parent != self.hub or not (root / PDF).is_dir():
            return
        plain = str.casefold if os.name == "nt" else str  # no Windows, PLANTA.pdf e Planta.pdf são o mesmo ficheiro
        known = {plain(r["name"]) for r in Sources(root).rows}
        for pdf in sorted((root / PDF).glob("*.pdf")):
            now = signature(pdf)
            if plain(pdf.stem) in known or not now or self.refused.get(pdf) == now or time.monotonic() < self.retry.get(pdf, 0):
                continue
            if self.last_seen.get(pdf) == now:  # duas voltas iguais: a exportação já acabou
                try:
                    self.add_pdf(pdf)
                except GraphicSyncError as exc:
                    if exc.code in PASSING:
                        self.retry[pdf] = time.monotonic() + RETRY_SECONDS
                    else:
                        self.refused[pdf] = now
                    self._tell_once(pdf, f"{pdf.name}: {exc.message}")
                else:
                    self.told.pop(pdf, None)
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
            found = self._guard(root, "ler", self._project_sheets, root)
            if found is None:
                rows.append({"root": root, "name": self.project_name(root), "pdf": "", "watched": False,
                             "state": "Erro ao ler o projeto", "conflicts": self._repairs(root)})
            rows += found or []
        return rows

    def _project_sheets(self, root):
        sources = Sources(root)
        key = (signature(root / "graphicsync.manifest.json"), signature(sources.path))
        if self.cache.get(root, (None,))[0] != key:
            self.cache[root] = key, Project(root).load()
        project = self.cache[root][1]
        project.check_files()
        return self._sheets(root, project.manifest, sources)

    def _repairs(self, root):
        """O manifesto estragado (disco, OneDrive) pode voltar à última cópia; o ocupado passa sozinho."""
        try:
            Project(root).load().check_files()
        except GraphicSyncError as exc:
            if exc.code != "file_unreadable" and Project(root).backups():
                return [{"root": root, "restore": True, "name": "o ficheiro do projeto está estragado"}]
        except Exception:
            traceback.print_exc()
        return []

    def _sheets(self, root, manifest, sources):
        rows = []
        for layout in manifest["layouts"]:
            name, guid = layout["source_layout_name"], layout["source_layout_guid"]
            # Uma folha do Add-On pode ter o mesmo nome que um PDF: são duas.
            source = sources.find(name) if guid == layout_guid(manifest["project_id"], name) else None
            if source and not source["path"] or layout["status"] in ("removed", "orphaned"):
                continue
            placed = [i for i in manifest["instances"]
                      if i["source_layout_guid"] == guid and i["instance_state"] not in ("detached", "orphaned")]
            unsaved = {d["destination_document_id"] for d in manifest["destination_documents"] if d["document_path"] is None}
            # Um documento por guardar pode ser o que está aberto: não conta para o estado, mas decide-se.
            undecided = {i["destination_instance_id"] for i in placed
                         if i["destination_document_id"] in unsaved and i["instance_state"] != "needs_relink"}
            placed = [i for i in placed if self._open(manifest, i, placed)]
            conflicts = self._conflicts(root, manifest, guid, undecided | {i["destination_instance_id"] for i in placed})
            similar = layout.get("unresolved_objects", 0)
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

    @staticmethod
    def _open(manifest, instance, others):
        """Falso para colocações que já não existem: apagadas, nunca guardadas, ou num .af que foi apagado."""
        paths = {d["destination_document_id"]: d["document_path"] for d in manifest["destination_documents"]}
        path = paths.get(instance["destination_document_id"])
        if instance["instance_state"] == "needs_relink":
            return False
        if path is None:
            return not any(paths.get(i["destination_document_id"]) for i in others)
        here = os.name == "nt" or path.startswith("/")  # em Wine o caminho é do Windows e não se consegue ver daqui
        return not here or Path(path).exists() or not Path(path).parent.is_dir()

    def _conflicts(self, root, manifest, guid, live):
        found = {}
        for row in manifest["overrides"]:
            if row["source_layout_guid"] != guid or row["override_status"] not in ("conflict", "orphaned"):
                continue
            if row["destination_instance_id"] not in live:
                continue
            key = row["destination_instance_id"], row["source_object_id"]
            entry = found.setdefault(key, {
                "root": root, "instance": key[0], "object": key[1], "name": self._object_name(root, guid, key[1]),
                "removed": row["override_status"] == "orphaned", "what": []})
            entry["what"].append(planning.PROPERTY_NAMES.get(row["property"], "o objeto"))
        return list(found.values())

    def _object_name(self, root, guid, object_id):
        """Só se leem os objetos da folha se houver mesmo uma decisão por tomar."""
        key, names = self.cache[root][0], self.names.get(root)
        if not names or names[0] != key:
            names = self.names[root] = key, {}
        if guid not in names[1]:
            names[1][guid] = {o["source_object_id"]: planning.describe_object(o) for o in Project(root).load().objects(guid)}
        return names[1][guid].get(object_id) or planning.describe_object(None)

    def resolve(self, conflict, keep):
        project = Project(conflict["root"])
        with project.lock():
            if conflict.get("restore"):
                project.restore_backup()
            elif "layout" in conflict:
                accept_ambiguous(project.load(), conflict["layout"])
            else:
                planning.resolve_conflict(project.load(), conflict["instance"], conflict["object"], keep)
        self.cache.pop(conflict["root"], None)
        self.write_catalogue()
        self.report("Decisão registada. Execute o Graphic Sync no Affinity para a aplicar.")
