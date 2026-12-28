"""Junta as palavras e as linhas em que o PDF parte os textos.

O Archicad escreve cada palavra em separado, mas a seguinte começa onde a anterior acaba.
Com a largura real das letras, a distância entre duas palavras da mesma linha dá um número
certo de espaços; entre textos vizinhos (cotas, colunas) não. Só se junta o que é seguido na
ordem de pintura e tem o mesmo estilo.
"""
import math

MAX_SPACES = 2
TOLERANCE = 0.1            # em espaços; num Layout real os pares certos dão 1,0 e os outros 3,7 ou mais
LINE_STEP = (0.9, 1.6)     # distância entre linhas de um parágrafo, em alturas de letra
STYLE = ("font", "family", "size_mm", "angle", "x_scale", "fill", "stroke")
MEASURES = ("_advance", "_space")  # largura do texto e de um espaço, em mm; não saem deste módulo


def joinable(a, b):
    return (a["type"] == b["type"] == "text" and not any(i.get("unsupported") or i.get("clip") for i in (a, b))
            and all(a[k] == b[k] for k in STYLE))


def offset(a, b):
    """Posição de b vista de a: ao longo da linha e para baixo dela, em mm."""
    angle = math.radians(a["angle"])
    dx, dy = b["x"] - a["x"], b["y"] - a["y"]
    return dx * math.cos(angle) + dy * math.sin(angle), dy * math.cos(angle) - dx * math.sin(angle)


def union(a, b):
    return [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]


def spaces_between(line, word):
    """Número de espaços entre o fim da linha e a palavra, ou None se não forem do mesmo texto."""
    if not joinable(line, word) or not line.get("_advance") or not word.get("_advance") or not line.get("_space"):
        return None
    along, down = offset(line, word)
    if abs(down) > 0.02 * line["size_mm"] + 0.002:
        return None
    gap = (along - line["_advance"]) / line["_space"]
    spaces = round(gap)
    return spaces if 0 <= spaces <= MAX_SPACES and abs(gap - spaces) <= TOLERANCE else None


def join_words(objects):
    result = []
    for item in objects:
        spaces = spaces_between(result[-1], item) if result else None
        if spaces is None:
            result.append(item)
            continue
        line = result[-1]
        result[-1] = {**line, "text": line["text"] + " " * spaces + item["text"],
                      "bounds": union(line["bounds"], item["bounds"]),
                      "_advance": offset(line, item)[0] + item["_advance"]}
    return result


def join_lines(objects):
    result, steps, last = [], [], None  # last: a última linha do parágrafo em result[-1]
    for item in objects:
        if last is not None and joinable(last, item):
            along, down = offset(last, item)
            size, slack = item["size_mm"], 0.02 * item["size_mm"] + 0.002
            if (abs(along) <= slack and LINE_STEP[0] * size <= down <= LINE_STEP[1] * size
                    and (not steps or abs(down - steps[0]) <= slack)):
                steps.append(down)
                paragraph = result[-1]
                result[-1] = {**paragraph, "text": f"{paragraph['text']}\n{item['text']}",
                              "bounds": union(paragraph["bounds"], item["bounds"]),
                              "leading_mm": round(sum(steps) / len(steps), 3)}
                last = item
                continue
        result.append(item)
        steps, last = [], item
    return result


def merge_texts(objects):
    return join_lines(join_words(objects))


def without_measures(objects):
    return [{k: v for k, v in item.items() if k not in MEASURES} for item in objects]
