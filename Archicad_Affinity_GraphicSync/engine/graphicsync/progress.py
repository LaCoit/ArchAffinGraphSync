"""O que está a entrar no Affinity ou a ser lido, em palavras e numa fração, para a janela que fica por cima."""
import contextlib
import json
from pathlib import Path

FILE = "progress.json"  # escrito pelo script do Affinity em <projeto>/affinity
SHOWN_AFTER_DONE = 10
GIVE_UP = 15 * 60  # sem notícias: o Affinity foi fechado a meio


def latest(roots, since):
    """O progresso mais recente escrito pelo script depois de `since`, ou None."""
    found = None
    for root in roots:
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
            path = Path(root) / "affinity" / FILE
            changed = path.stat().st_mtime
            if changed >= since and (found is None or changed > found["changed"]):
                row = json.loads(path.read_text(encoding="utf-8-sig"))
                found = {**row, "step": str(row["step"]), "changed": changed}
    return found


def describe(row):
    """(texto, detalhe, fração de 0 a 1, acabou)."""
    def number(key, default):
        value = row.get(key)
        return value if isinstance(value, int) and not isinstance(value, bool) else default
    total = max(number("total", 1), 1)
    sheet = min(max(number("sheet", 1), 1), total)
    which, name = f"folha {sheet} de {total}", str(row.get("name") or "")
    of = max(number("of", 0), 0)
    done = min(max(number("done", 0), 0), of)
    step = row["step"]
    if step == "done":
        placed = number("placed", total)
        return (f"Pronto: {placed} de {total} folha(s)." if "placed" in row else "Pronto.",
                "Se o Affinity ainda não responder, está a finalizar: espere sem clicar.", 1.0, True)
    if step == "failed":
        return "A importação parou.", "Veja a mensagem no Affinity.", (sheet - 1) / total, True
    text, part, detail = {
        "read": (f"A ler a publicação do Archicad: {which}", 0, name),
        "plan": (f"A preparar a {which}", 0.05, name),
        "apply": (f"A colocar a {which}", 0.1 + 0.8 * (done / of if of else 0), f"{name} · {done} de {of} objetos" if of else name),
        "confirm": (f"A registar a {which}", 0.95, name),
    }.get(step, ("A trabalhar...", 0, name))
    return text, detail, (sheet - 1 + part) / total, False
