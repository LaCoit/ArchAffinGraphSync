"""Janela do Graphic Sync: adicionar PDFs, ver o estado de cada folha e decidir conflitos.

O trabalho corre noutra linha de execução (`Worker`); a janela só mostra e entrega pedidos.
"""
import contextlib
import os
import queue
import sys
import threading
import time
import traceback
from pathlib import Path

from . import GraphicSyncError, __version__, archicad, bundle, progress, update
from .service import PDF, Pulse, Service, default_hub
from .store import discard, read_json, write_json

COLOURS = {"Em dia": "#1b7f3b", "Há alterações": "#b25a00", "Pronta": "#1f5fa8", "PDF não": "#b3261e",
           "Erro": "#b3261e"}
HELP = """1.  No Affinity, abra Configurações > Scripts.
2.  Ligue "Ativar scripts do Affinity".
3.  Em "Acesso ao sistema de arquivos", adicione esta pasta (só uma vez):

      {hub}

4.  Em Janela > Scripts > Biblioteca de scripts, na linha da categoria Padrão, use o ícone de lista à direita > Importar script... e escolha GraphicSync.afscript, que está nessa mesma pasta.

Só se importa uma vez: daí em diante, o script atualiza-se com este programa. Se já lá tiver um Graphic Sync antigo, apague-o primeiro.

Para usar: duplo clique em Graphic Sync."""


class Worker(threading.Thread):
    """Uma só linha de execução mexe nos projetos. Deixa em `sheets` uma fotografia para a janela."""

    def __init__(self, service, messages):
        super().__init__(daemon=True)
        self.service, self.messages = service, messages
        self.tasks, self.sheets, self.busy, self.stopped = queue.Queue(), [], False, threading.Event()
        self.ready, self.summary = False, []

    def do(self, function, *args):
        self.tasks.put((function, args))

    def run(self):
        with Pulse(lambda: list(self.service.roots)):
            while not self.stopped.is_set() or not self.tasks.empty():  # ao fechar, acaba o que já foi pedido
                try:
                    function, args = self.tasks.get(timeout=0.5)
                except queue.Empty:
                    if self.stopped.is_set():
                        break
                    function, args = self.service.step, ()
                self.busy = True
                try:
                    function(*args)
                    self.sheets = self.service.sheets()
                    if not self.ready:  # ao abrir: onde ficou cada projeto
                        self.summary, self.ready = self.service.summary(), True
                except (GraphicSyncError, OSError) as exc:
                    self.messages.put(str(getattr(exc, "message", exc)))
                except Exception as exc:  # um erro inesperado não pode fechar o motor sem se ver
                    traceback.print_exc()
                    self.messages.put(f"Erro inesperado ({type(exc).__name__}): {exc}")
                self.busy = False


class OnlyOne:
    """Um motor de cada vez. Abrir outra vez, ou largar um PDF no atalho, entrega o pedido ao que já está aberto."""

    def __init__(self, hub):
        self.hub, self.inbox = hub, hub / ".abrir"
        self.inbox.mkdir(parents=True, exist_ok=True)
        self.file = open(hub / ".aberto", "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.first = True
        except OSError:
            self.first = False

    def send(self, paths):
        write_json(self.inbox / f"{time.time_ns()}.json", {"paths": paths})

    def receive(self):
        """Lista de PDFs por cada vez que alguém voltou a abrir o programa."""
        received = []
        for path in sorted(self.inbox.glob("*.json")):
            try:
                paths = read_json(path, "o pedido").get("paths")
            except GraphicSyncError as exc:
                if exc.code == "file_unreadable":  # ocupado por instantes: fica para a volta seguinte
                    continue
                paths = None
            if isinstance(paths, list) and all(isinstance(p, str) for p in paths):
                received.append(paths)
            discard(path)
        return received


class Window:
    def __init__(self, hub, paths):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk, self.hub = tk, ttk, hub
        self.root = root = tk.Tk()
        root.title(f"Graphic Sync {__version__}")
        root.minsize(860, 480)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(2, weight=3)
        root.rowconfigure(4, weight=1)
        style = ttk.Style()
        style.configure("Treeview", rowheight=int(root.tk.call("font", "metrics", "TkDefaultFont", "-linespace") * 1.6))
        pad = {"padx": 14}

        self.status = tk.StringVar(value="A abrir...")
        ttk.Label(root, textvariable=self.status, font=("Segoe UI", 12, "bold")).grid(sticky="w", pady=(14, 8), **pad)

        bar = ttk.Frame(root)
        bar.grid(row=1, sticky="ew", pady=(0, 8), **pad)
        self.buttons = {}
        ttk.Button(bar, text="Novo projeto...", command=self.new_project).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Projetos...", command=self.projects).pack(side="left", padx=(0, 6))
        for key, text, command in (("add", "Adicionar PDF...", self.add), ("replace", "Trocar PDF...", self.replace),
                                   ("forget", "Retirar da lista", self.forget),
                                   ("conflicts", "Decidir...", self.conflicts)):
            self.buttons[key] = ttk.Button(bar, text=text, command=command)
            self.buttons[key].pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Affinity...", command=self.help).pack(side="right")
        ttk.Button(bar, text="Archicad...", command=self.archicad).pack(side="right", padx=(0, 6))
        ttk.Button(bar, text="Abrir pasta", command=self.open_folder).pack(side="right", padx=(0, 6))
        self.newer, self.summed = None, False
        self.started, self.progress_window, self.dismissed = time.time(), None, 0.0
        self.all = tk.BooleanVar(value=False)
        self.filtered = ttk.Frame(root)
        self.filtered_text = tk.StringVar()
        ttk.Label(self.filtered, textvariable=self.filtered_text).pack(side="left")
        ttk.Checkbutton(self.filtered, text="Mostrar todos os projetos", variable=self.all).pack(side="right")
        self.update_button = ttk.Button(root, command=self.update)

        frame = ttk.Frame(root)
        frame.grid(row=2, sticky="nsew", **pad)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.table = ttk.Treeview(frame, columns=("project", "state", "pdf"), selectmode="browse")
        for column, text, width, stretch in (("#0", "Folha", 170, False), ("project", "Projeto", 140, False),
                                             ("state", "Estado", 230, False),
                                             ("pdf", "PDF vigiado", 260, True)):
            self.table.heading(column, text=text, anchor="w")
            self.table.column(column, width=width, stretch=stretch)
        self.table.grid(sticky="nsew")
        scroll = ttk.Scrollbar(frame, command=self.table.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.table.configure(yscrollcommand=scroll.set)
        for prefix, colour in COLOURS.items():
            self.table.tag_configure(prefix, foreground=colour)
        self.table.bind("<<TreeviewSelect>>", lambda _: self.enable())
        self.empty = ttk.Label(frame, text="Crie um projeto e exporte os PDFs do Archicad para a pasta PDF dele,\nou adicione um PDF que já exista. Depois basta exportar por cima.",
                               justify="center", background="white")

        ttk.Label(root, text="Atividade").grid(row=3, sticky="w", pady=(10, 2), **pad)
        self.log = tk.Text(root, height=7, state="disabled", wrap="word", relief="solid", borderwidth=1,
                           font=("Segoe UI", 9))
        self.log.grid(row=4, sticky="nsew", pady=(0, 14), **pad)

        self.messages, self.rows, self.shown = queue.Queue(), {}, None
        self.restarting, self.old_addons, self.updating = False, [], False
        if getattr(sys, "frozen", False):
            root.after(8000, update.clean)
            root.after(3000, self.look_for_update)
            self.old_addons = bundle.outdated_addons(hub)
        self.worker = Worker(Service(hub, self.messages.put), self.messages)
        self.worker.start()
        self.receive(paths)
        paths = [p for p in paths if not p.startswith("--")]
        if not self.worker.service.roots and not paths:
            self.root.after(400, self.help)

    # --- atualização -----------------------------------------------------------------

    def receive(self, arguments):
        for argument in arguments:
            if argument == update.SEARCH:
                self.root.after(300, self.search)
            elif argument == update.ALL:
                self.root.after(300, self.update_addon)
            elif not argument.startswith("--"):
                self.worker.do(self.worker.service.add, argument)

    def refresh(self, only_one):
        for paths in only_one.receive():
            self.receive(paths)
            self.root.deiconify()
            self.root.lift()
        while not self.messages.empty():
            message = self.messages.get()
            message() if callable(message) else self.write(message)
        every, service = self.worker.sheets, self.worker.service
        sheets = every if self.all.get() else [r for r in every if service.shown(r["root"])]
        self.filter_line(len(every) - len(sheets))
        if not self.summed and self.worker.ready:
            self.summed = True
            for line in self.worker.summary:
                self.write(line)
        view = [(str(r["root"]), r["name"], r["state"], str(r["pdf"])) for r in sheets]
        self.show_progress()
        if view != self.shown:
            self.show(sheets, view)
        if (self.newer or self.old_addons) and not self.updating:
            self.update_button.configure(text=f"Atualizar tudo para a versão {self.newer['version']}..." if self.newer
                                         else "Atualizar o Add-On do Archicad...")
            self.update_button.grid(row=0, sticky="e", pady=(14, 8), padx=14)
        else:
            self.update_button.grid_remove()
        if self.restarting:
            self.close()
            update.restart(sys.executable, update.ALL)
            return
        slow = self.slow()
        if not self.worker.is_alive():
            self.status.set("O motor parou. Feche e volte a abrir.")
        elif slow or self.worker.tasks.qsize():
            self.status.set("A trabalhar...")
        else:
            waiting = sum(r["state"].startswith("Há alterações") for r in sheets)
            self.status.set(f"{waiting} folha(s) para atualizar no Affinity" if waiting else "Ligado. A vigiar os PDFs.")
        self.root.after(300, self.refresh, only_one)

    def show_progress(self):
        """Janela pequena, sempre por cima do Affinity e do Archicad, enquanto alguma coisa está a entrar ou a ser lida."""
        service, now = self.worker.service, time.time()
        found = [row for row in (progress.latest(list(service.roots), self.started), service.reading) if row]
        row = max(found, key=lambda r: r["changed"], default=None)
        if row:
            text, detail, part, over = progress.describe(row)
            if now - row["changed"] > (progress.SHOWN_AFTER_DONE if over else progress.GIVE_UP) or self.dismissed and not over:
                row = None
            if not row or over:
                self.dismissed = 0.0
        if not row:
            if self.progress_window:
                self.progress_window.destroy()
                self.progress_window = None
            return
        if not self.progress_window:
            self.progress_window = window = self.tk.Toplevel(self.root, padx=16, pady=12)
            window.title("Graphic Sync")
            window.attributes("-topmost", True)
            window.resizable(False, False)
            window.geometry(f"440x150+{window.winfo_screenwidth() - 470}+60")
            window.protocol("WM_DELETE_WINDOW", self.dismiss_progress)
            self.progress_text, self.progress_detail = self.tk.StringVar(), self.tk.StringVar()
            self.ttk.Label(window, textvariable=self.progress_text, font=("Segoe UI", 11, "bold")).pack(anchor="w")
            self.progress_bar = self.ttk.Progressbar(window, maximum=100, length=408)
            self.progress_bar.pack(fill="x", pady=8)
            self.ttk.Label(window, textvariable=self.progress_detail, wraplength=408, justify="left").pack(anchor="w")
            self.progress_since = now
        if over:
            clock = ""
        else:  # o relógio a andar mostra que não parou, mesmo quando a barra espera pelo Affinity
            minutes, seconds = divmod(int(now - self.progress_since), 60)
            clock = f"  ·  há {minutes}:{seconds:02d}"
        self.progress_text.set(f"{text}  ({part:.0%}){clock}" if not over else text)
        self.progress_bar["value"] = 100 * part
        self.progress_detail.set(detail)

    def dismiss_progress(self):
        self.dismissed = 1.0  # fechada pelo utilizador: não volta nesta importação
        self.progress_window.destroy()
        self.progress_window = None

    def filter_line(self, hidden):
        """Por baixo da lista: que projeto se está a ver, quando há outros escondidos."""
        service = self.worker.service
        if not (service.waiting or hidden or self.all.get() and (service.current or service.waiting)):
            self.filtered.grid_remove()
            return
        names = [service.project_name(r) for r in service.current] + [f"{n} (ainda sem folhas enviadas)" for n in service.waiting]
        self.filtered_text.set(f"Projeto no Archicad: {', '.join(names)}" + (f"  ·  {hidden} folha(s) de outros escondidas" if hidden else ""))
        self.filtered.grid(row=5, sticky="ew", padx=14, pady=(0, 8))

    def slow(self):
        """Só mostra "A trabalhar" se durar: as voltas normais demoram milissegundos."""
        self.streak = getattr(self, "streak", 0) + 1 if self.worker.busy else 0
        return self.streak > 2

    def show(self, sheets, view):
        selected = self.selected()
        self.shown, self.rows = view, {}
        self.table.delete(*self.table.get_children())
        for row in sheets:
            tag = next((p for p in COLOURS if row["state"].startswith(p)), "PDF não" if row["conflicts"] else "")
            item = self.table.insert("", "end", text=row["name"], values=(self.worker.service.project_name(row["root"]), row["state"], row["pdf"]), tags=(tag,))
            self.rows[item] = row
            if selected and (row["root"], row["name"]) == (selected["root"], selected["name"]):
                self.table.selection_set(item)
        if len(sheets) == 1:
            self.table.selection_set(self.table.get_children()[0])
        if sheets:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.5, anchor="center")
        self.enable()

    def selected(self):
        return self.rows.get(next(iter(self.table.selection()), None)) if getattr(self, "rows", None) else None

    def enable(self):
        row = self.selected()
        for key, on in (("replace", row and row["watched"]), ("forget", row and row["watched"]),
                        ("conflicts", any(r["conflicts"] for r in self.rows.values()))):
            self.buttons[key].state(["!disabled" if on else "disabled"])

    def write(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", f"{time.strftime('%H:%M')}  {text}\n")
        self.log.delete("1.0", f"end-{300}l")
        self.log.configure(state="disabled")
        self.log.see("end")

    # --- botões ------------------------------------------------------------------------

    def choose(self, multiple):
        from tkinter import filedialog
        ask = filedialog.askopenfilenames if multiple else filedialog.askopenfilename
        return ask(parent=self.root, title="PDF do Layout (uma página)", filetypes=[("PDF", "*.pdf")])

    def look_for_update(self):
        def look():
            self.newer = update.check() or self.newer
        threading.Thread(target=look, daemon=True).start()
        self.root.after(24 * 3600 * 1000, self.look_for_update)

    def search(self):
        """Pedido do menu do Archicad: ver já se há versão nova e dizer o que se encontrou."""
        from tkinter import messagebox
        self.root.attributes("-topmost", True)  # o Windows não deixa passar à frente do Archicad de outra maneira
        self.root.after(500, lambda: self.root.attributes("-topmost", False))
        if self.updating:
            return
        self.write("A procurar atualizações...")

        def show(problem=None):
            self.old_addons = bundle.outdated_addons(self.hub)
            if self.newer or self.old_addons:
                self.update()
            elif problem:
                messagebox.showwarning("Graphic Sync", problem, parent=self.root)
            else:
                messagebox.showinfo("Graphic Sync", f"Está tudo atualizado: programa, script do Affinity e Add-On (versão {__version__}).",
                                    parent=self.root)

        def look():
            try:
                self.newer = update.check(quiet=False)
                self.messages.put(show)
            except GraphicSyncError as exc:
                problem = exc.message
                self.messages.put(lambda: show(problem))
        threading.Thread(target=look, daemon=True).start()

    def update(self):
        """Um só botão: programa e script primeiro; o Add-On a seguir, já com o programa novo (update_addon)."""
        from tkinter import messagebox
        found = self.newer
        if self.updating:
            return
        apps = archicad.running(self.hub)
        closing = "O Windows pode pedir permissão."
        if apps:  # um Add-On antigo não diz que projeto está aberto
            closing = "O Archicad fecha (pergunta primeiro se quer guardar) e volta a abrir" + (
                " no mesmo projeto. " if all(a["project"] for a in apps) else ". Depois abra outra vez o projeto. ") + closing
        if not found:
            if messagebox.askokcancel("Graphic Sync", f"Atualizar o Add-On do Archicad?\n\n{closing}", parent=self.root):
                self.update_addon()
            return
        if not messagebox.askokcancel("Graphic Sync", f"Atualizar o Graphic Sync para a versão {found['version']}?\n\n"
                                      f"{found['notes'][:900]}\n\nO programa fecha e volta a abrir, e o script do Affinity vai junto. "
                                      f"Se o Add-On também mudou: {closing[0].lower()}{closing[1:]}", parent=self.root):
            return
        self.updating = True
        self.write(f"A descarregar a versão {found['version']}...")

        def work():
            try:
                update.swap(update.download(found, sys.executable), sys.executable)
                self.restarting = True
            except Exception as exc:
                self.updating = False
                self.messages.put(getattr(exc, "message", None) or f"Erro inesperado ({type(exc).__name__}): {exc}")
        threading.Thread(target=work, daemon=True).start()

    def update_addon(self, targets=(), first=False):
        """Fecha o Archicad, troca o Add-On e reabre-o. Já foi autorizado pelo utilizador. `first`: instala, mesmo sem haver outro."""
        targets = targets or bundle.outdated_addons(self.hub)
        if self.updating or not (targets or first):
            self.old_addons = targets
            return
        from tkinter import messagebox
        self.updating = True
        self.write("A atualizar o Add-On do Archicad...")
        window = self.dialog("Atualizar o Add-On do Archicad")
        text = self.tk.StringVar(value="À espera que o Archicad feche.\n\nSe ele perguntar, escolha se quer guardar o projeto. "
                                       "Se tiver uma janela aberta no Archicad, feche-a.")
        self.ttk.Label(window, textvariable=text, wraplength=460, justify="left").pack(anchor="w")
        stop = threading.Event()
        button = self.ttk.Button(window, text="Cancelar", command=stop.set)
        button.pack(anchor="e", pady=(14, 0))
        window.protocol("WM_DELETE_WINDOW", stop.set)

        def installing():
            text.set("A instalar o Add-On. Aceite a permissão do Windows, se ele a pedir.")
            button.state(["disabled"])

        def done(message, installed):
            self.updating, self.old_addons = False, bundle.outdated_addons(self.hub)
            window.destroy()
            self.write(message)
            if not installed:
                messagebox.showwarning("Graphic Sync", message, parent=self.root)

        def work():
            installed = False
            message = "O Add-On não foi instalado. Pode tentar outra vez."
            try:
                apps = archicad.running(self.hub)
                try:
                    if archicad.close(apps, stop.is_set):
                        self.messages.put(installing)
                        installed = bundle.install_addon_asking(targets)
                        if installed:
                            message = "Add-On do Archicad instalado. O menu chama-se Graphic Sync."
                except Exception as exc:
                    message = getattr(exc, "message", None) or f"Erro inesperado ({type(exc).__name__}): {exc}"
                if archicad.reopen(apps):  # também o que fechou antes de se cancelar
                    message += " Não consegui reabrir o Archicad: abra-o como costuma."
            except Exception as exc:
                message += f" ({type(exc).__name__}: {exc})"
            self.messages.put(lambda: done(message, installed))
        threading.Thread(target=work, daemon=True).start()

    def projects(self):
        """Todos os projetos, também os que ainda não têm folhas na lista: abrir a pasta e apagar."""
        window = self.dialog("Projetos")
        table = self.ttk.Treeview(window, columns=("sheets", "documents", "folder"), selectmode="browse", height=10)
        for column, text, width in (("#0", "Projeto", 170), ("sheets", "Folhas", 60), ("documents", "Ficheiros .af", 90),
                                    ("folder", "Pasta", 360)):
            table.heading(column, text=text, anchor="w")
            table.column(column, width=width, stretch=column == "folder")
        table.pack(fill="both", expand=True)
        row = self.ttk.Frame(window)
        row.pack(fill="x", pady=(14, 0))
        rows = {}

        def show(found):
            if not window.winfo_exists():
                return
            table.delete(*table.get_children())
            rows.clear()
            for project in found:
                rows[table.insert("", "end", text=project["name"], values=(
                    project["sheets"], len(project["documents"]) or "", project["root"] if project["found"] else "(não encontrada)",
                ))] = project
            choose()

        def ask():
            found = self.worker.service.projects()
            self.messages.put(lambda: show(found))

        def chosen():
            return rows.get(next(iter(table.selection()), None))

        def choose(_=None):
            for button in (folder, delete):
                button.state(["!disabled" if chosen() else "disabled"])

        def remove():
            if self.delete_project(chosen(), window):
                self.worker.do(ask)
        folder = self.ttk.Button(row, text="Abrir pasta", command=lambda: chosen()["found"] and self.open(chosen()["root"]))
        folder.pack(side="left", padx=(0, 6))
        delete = self.ttk.Button(row, text="Apagar projeto...", command=remove)
        delete.pack(side="left")
        self.ttk.Button(row, text="Fechar", command=window.destroy).pack(side="right")
        table.bind("<<TreeviewSelect>>", choose)
        choose()
        self.worker.do(ask)

    def delete_project(self, project, window):
        from tkinter import messagebox
        names = project["documents"]
        inside = ("Não tem ficheiros .af." if not names else f"Lá dentro há {len(names)} ficheiro(s) do Affinity:\n    "
                  + "\n    ".join(names[:8]) + ("\n    ..." if len(names) > 8 else ""))
        text = (f"A pasta vai inteira para a Reciclagem, com os PDFs e tudo o que lá guardou:\n{project['root']}\n\n{inside}\n\n"
                "O projeto do Archicad não é apagado." if project["found"] else "A pasta já não existe. O projeto sai só da lista.")
        if not messagebox.askokcancel("Apagar projeto", f"Apagar o projeto \"{project['name']}\"?\n\n{text}", icon="warning",
                                      default="cancel", parent=window):
            return False
        self.worker.do(self.worker.service.delete_project, project["root"])
        return True

    def new_project(self):
        from tkinter import simpledialog
        name = simpledialog.askstring("Novo projeto", "Nome do projeto:", parent=self.root)
        if name and name.strip():
            def create():
                folder = self.worker.service.new_project(name) / PDF
                self.messages.put(lambda: self.open(folder))  # a janela só se mexe a partir da linha dela
            self.worker.do(create)

    def open_folder(self):
        row = self.selected()
        self.open(row["root"] if row else self.hub)

    def add(self):
        for path in self.choose(True) or ():
            self.worker.do(self.worker.service.add, path)

    def replace(self):
        row = self.selected()
        path = row and self.choose(False)
        if path:
            self.worker.do(self.worker.service.replace_pdf, row["root"], row["name"], path)

    def forget(self):
        from tkinter import messagebox
        row = self.selected()
        if row and messagebox.askokcancel("Graphic Sync", f"Deixar de vigiar \"{row['name']}\"?\n\n"
                                          "O PDF e o documento Affinity não são apagados.", parent=self.root):
            self.worker.do(self.worker.service.forget, row["root"], row["name"])

    def dialog(self, title):
        window = self.tk.Toplevel(self.root, padx=16, pady=14)
        window.title(title)
        window.transient(self.root)
        window.geometry(f"+{self.root.winfo_rootx() + 40}+{self.root.winfo_rooty() + 40}")
        return window

    def help(self):
        window = self.dialog("Preparar o Affinity (uma vez)")
        self.ttk.Label(window, text=HELP.format(hub=self.hub), wraplength=560, justify="left").pack(anchor="w")
        row = self.ttk.Frame(window)
        row.pack(fill="x", pady=(14, 0))

        def copy():
            self.root.clipboard_clear()
            self.root.clipboard_append(str(self.hub))
            button.configure(text="Copiado")
        button = self.ttk.Button(row, text="Copiar o caminho da pasta", command=copy)
        button.pack(side="left")
        bundle.deliver(bundle.SCRIPT, self.hub)
        self.ttk.Button(row, text="Abrir a pasta", command=lambda: self.open(self.hub)).pack(side="left", padx=6)
        guide = bundle.asset(bundle.GUIDE)
        if guide:
            self.ttk.Button(row, text="Guia completo", command=lambda: self.open(
                bundle.deliver(bundle.GUIDE, self.hub))).pack(side="left")
        self.ttk.Button(row, text="Fechar", command=window.destroy).pack(side="right")

    def open(self, path):
        if os.name == "nt":
            os.startfile(path)
        else:
            self.write(str(path))

    def archicad(self):
        window = self.dialog("Add-On do Archicad 30 (opcional)")
        self.ttk.Label(window, wraplength=520, justify="left", text="Com o Add-On, publica os Layouts a partir do Archicad "
                       "e eles aparecem aqui sozinhos. Sem ele, exporte o PDF como sempre.\n\nSe o Archicad estiver "
                       "aberto, fecha (pergunta primeiro se quer guardar) e volta a abrir. O Windows vai pedir permissão de "
                       "administrador.\n\nSe já o tinha adicionado no Gestor de "
                       "Add-Ons a partir de outra pasta, retire esse primeiro.").pack(anchor="w")
        row = self.ttk.Frame(window)
        row.pack(fill="x", pady=(14, 0))

        def install():
            window.destroy()
            self.update_addon(bundle.installed_addons(self.hub), first=True)

        def save():
            if bundle.deliver(bundle.ADDON, self.hub):
                self.open(self.hub)
        self.ttk.Button(row, text="Instalar", command=install).pack(side="left")
        self.ttk.Button(row, text="Guardar o ficheiro", command=save).pack(side="left", padx=6)
        self.ttk.Button(row, text="Fechar", command=window.destroy).pack(side="right")

    def conflicts(self):
        window = self.dialog("Decidir")
        self.ttk.Label(window, wraplength=600, justify="left", text="Estes objetos mudaram no Archicad, mas atualizá-los "
                       "podia desfazer trabalho seu. Até decidir, ficam como estão.").pack(anchor="w", pady=(0, 10))
        found = [(r["name"], c) for r in self.rows.values() for c in r["conflicts"]]
        for sheet, conflict in found[:12]:
            line = self.ttk.Frame(window)
            line.pack(fill="x", pady=3)
            similar, removed, broken = "layout" in conflict, conflict.get("removed"), conflict.get("restore")
            detail = ("pode voltar à última cópia boa; a seguir, sincronize no Affinity" if broken else
                      "não se sabe qual corresponde a qual; não são atualizados" if similar else
                      "foi apagado no Archicad" if removed else "mudou " + ", ".join(conflict["what"]))
            self.ttk.Label(line, text=f"{sheet}: {conflict['name']}\n{detail}", wraplength=330,
                           justify="left").pack(side="left")
            choices = (("source", "Repor a cópia"),) if broken else (("source", "Usar os do PDF atual"),) if similar else (("source", "Apagar também"),) if removed else (
                ("source", "Usar o do Archicad"), ("local", "Manter o meu"))
            for keep, text in choices:
                self.ttk.Button(line, text=text, command=lambda k=keep, c=conflict, w=line: (
                    self.worker.do(self.worker.service.resolve, c, k), w.destroy())).pack(side="right", padx=(6, 0))
        if len(found) > 12:
            self.ttk.Label(window, text=f"… e mais {len(found) - 12}. Aparecem depois de decidir estes.").pack(anchor="w")
        self.ttk.Button(window, text="Fechar", command=window.destroy).pack(anchor="e", pady=(12, 0))

    def close(self):
        """Acaba o que estiver a ser escrito antes de sair."""
        if self.updating and not self.restarting:  # deixava o Archicad fechado
            self.root.bell()
            return
        self.root.withdraw()
        self.worker.stopped.set()
        self.worker.join(timeout=60)
        self.root.destroy()


def main(arguments=None):
    paths = sys.argv[1:] if arguments is None else arguments
    if paths[:1] == [bundle.INSTALL]:
        try:
            bundle.install_addon(paths[1:])
        except GraphicSyncError:
            sys.exit(1)  # a janela que pediu confirma pelo ficheiro e explica
        return
    hub = default_hub()
    hub.mkdir(parents=True, exist_ok=True)
    if sys.stderr is None:  # pythonw não tem consola: os erros inesperados ficam num ficheiro
        sys.stdout = sys.stderr = open(hub / "erros.txt", "a", encoding="utf-8", buffering=1)
    if getattr(sys, "frozen", False):  # para o Add-On conseguir abrir o programa
        (hub / "programa.txt").write_text(str(Path(sys.executable)), encoding="utf-8")
    if paths == [update.NOW]:
        found = update.check()
        if found:
            update.swap(update.download(found, sys.executable), sys.executable)
            update.restart(sys.executable)
        return
    only_one = OnlyOne(hub)
    if paths[:1] == [update.AFTER]:  # a versão anterior está a fechar
        paths, limit = paths[1:], time.monotonic() + 90
        while not only_one.first and time.monotonic() < limit:
            only_one.file.close()
            time.sleep(0.5)
            only_one = OnlyOne(hub)
    if not only_one.first:
        only_one.send(paths)
        return
    if os.name == "nt":
        with contextlib.suppress(Exception):  # letras nítidas em ecrãs de alta densidade
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
    window = Window(hub, paths)
    window.refresh(only_one)
    window.root.mainloop()


if __name__ == "__main__":
    main()
