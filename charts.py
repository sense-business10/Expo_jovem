"""Geometria simples para os gráficos do painel (SVG desenhado no servidor, sem bibliotecas externas)."""
import math


def nice_max(v):
    """Topo do eixo arredondado (1, 2, 5, 10, 20, 50...)."""
    if v <= 4:
        return 4
    step = 10 ** math.floor(math.log10(v / 4))
    for m in (1, 2, 2.5, 5, 10):
        if v / (m * step) <= 4:
            return int(4 * m * step)
    return int(math.ceil(v))


def line_chart(series, labels, width=340, height=170):
    """series: [(nome, valores, classe)] com a mesma escala (contagens). Devolve tudo pronto a desenhar."""
    left, right, top, bottom = 28, 86, 12, 24
    pw, ph = width - left - right, height - top - bottom
    vmax = nice_max(max([max(v) for _, v, _ in series] + [1]))
    n = len(labels)
    x = lambda i: left + (pw * i / (n - 1) if n > 1 else pw / 2)
    y = lambda v: top + ph - ph * v / vmax
    grid = [{"y": round(y(t), 1), "label": t} for t in (0, vmax // 2, vmax)]
    out = []
    ends = []
    for name, vals, cls in series:
        pts = [(round(x(i), 1), round(y(v), 1), v, labels[i]) for i, v in enumerate(vals)]
        out.append({"name": name, "cls": cls, "points": pts, "total": sum(vals),
                    "d": "M" + " L".join(f"{px},{py}" for px, py, _, _ in pts)})
        ends.append([pts[-1][1], len(out) - 1])
    # rótulos no fim das linhas sem se sobreporem (mínimo 13px entre eles)
    ends.sort()
    for k in range(1, len(ends)):
        if ends[k][0] - ends[k - 1][0] < 13:
            ends[k][0] = ends[k - 1][0] + 13
    for ly, idx in ends:
        out[idx]["label_y"] = round(min(ly, height - bottom), 1)
    hits = [{"x": round(x(i), 1), "label": labels[i],
             "vals": [(s["name"], s["points"][i][2]) for s in out]} for i in range(n)]
    return {"w": width, "h": height, "left": left, "right": width - right, "top": top, "bottom": height - bottom,
            "grid": grid, "series": out, "first": labels[0] if labels else "", "last": labels[-1] if labels else "",
            "hits": hits, "label_x": width - right + 8, "step": round(pw / max(n - 1, 1), 1)}


def stacked(parts):
    """parts: [(nome, valor, classe)] -> segmentos em % (largura 100) com 0,8 de folga entre eles."""
    total = sum(v for _, v, _ in parts)
    gap = 0.8
    live = [(n, v, c) for n, v, c in parts if v > 0]
    usable = 100 - gap * max(len(live) - 1, 0)
    segs, xpos = [], 0.0
    for name, v, cls in live:
        w = usable * v / total if total else 0
        segs.append({"name": name, "value": v, "cls": cls, "x": round(xpos, 2), "w": round(max(w, 0.6), 2),
                     "pct": round(100 * v / total) if total else 0})
        xpos += w + gap
    legend = [{"name": n, "value": v, "cls": c, "pct": round(100 * v / total) if total else 0} for n, v, c in parts]
    return {"total": total, "segs": segs, "legend": legend}
