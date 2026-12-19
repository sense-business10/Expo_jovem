"""Tradução da interface para English, feita na página já pronta (antes de ser enviada).

O texto da interface é procurado no catálogo (i18n_en.py). Números, títulos entre «» e tempos
relativos ("há 3 dias") são tratados como partes variáveis. O que não está no catálogo fica como está:
é o conteúdo escrito pelas pessoas (títulos, nomes, comentários).
"""
import html
import re
from html.parser import HTMLParser

from i18n_en import CATALOG, GREETINGS, JS, MONTHS, PATTERNS, WEEKDAYS

NUM = re.compile(r"\d+(?:[.,]\d+)?")
QUOTE = re.compile(r"«[^»]*»")
REL = [  # tempo relativo -> inglês
    (re.compile(r"\b[Hh]á (\d+) min\b"), lambda m: f"{m.group(1)} min ago"),
    (re.compile(r"\b[Hh]á (\d+) h\b"), lambda m: f"{m.group(1)} h ago"),
    (re.compile(r"\b[Hh]á 1 semana\b"), lambda m: "1 week ago"),
    (re.compile(r"\b[Hh]á (\d+) semanas\b"), lambda m: f"{m.group(1)} weeks ago"),
    (re.compile(r"\b[Hh]á (\d+) dias\b"), lambda m: f"{m.group(1)} days ago"),
    (re.compile(r"\b[Oo]ntem\b"), lambda m: "yesterday"),
    (re.compile(r"\b[Aa]gora mesmo\b"), lambda m: "just now"),
]
MONTH_ABBR = {"jan": "Jan", "fev": "Feb", "mar": "Mar", "abr": "Apr", "mai": "May", "jun": "Jun", "jul": "Jul",
              "ago": "Aug", "set": "Sep", "out": "Oct", "nov": "Nov", "dez": "Dec"}
DATE = re.compile(r"\b(\d{1,2}) (jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez) (\d{4})\b")
_PATTERNS = [(re.compile(rx), tpl) for rx, tpl in PATTERNS]
_cache = {}


def _fill(template, nums, quotes, rels):
    out = template
    for q in quotes:
        out = out.replace("«{q}»", q, 1)
    for n in nums:
        out = out.replace("{n}", n, 1)
    for r in rels:
        out = out.replace("{t}", r, 1)
    return out


def _lookup(core):
    if core in CATALOG:
        return CATALOG[core]
    # tempos relativos -> {t}
    rels = []

    def take(m, fn):
        rels.append(fn(m))
        return "{t}"
    key = core
    for rx, fn in REL:
        key = rx.sub(lambda m, fn=fn: take(m, fn), key)
    # datas "19 dez 2026"
    key = DATE.sub(lambda m: f"{m.group(1)} {m.group(2)} {m.group(3)}", key)
    quotes = QUOTE.findall(key)
    key = QUOTE.sub("«{q}»", key)
    nums = NUM.findall(key)
    key = NUM.sub("{n}", key)
    if key in CATALOG:
        out = _fill(CATALOG[key], nums, quotes, rels)
        if key.startswith("{t}") and out:
            out = out[0].upper() + out[1:]
        return out
    if key == "{t}" and rels:
        return rels[0][0].upper() + rels[0][1:]
    return None


def _pattern(core):
    for rx, tpl in _PATTERNS:
        m = rx.fullmatch(core)
        if not m:
            continue
        g = m.groups()
        out = tpl
        if "{g}" in out:
            out = out.replace("{g}", GREETINGS.get(g[0], g[0]))
        if "{mo3}" in out:
            out = out.replace("{mo3}", MONTHS.get(g[1], g[1]))
        if "{mo2}" in out:
            out = out.replace("{mo2}", MONTHS.get(g[1], g[1]))
        if "{wd}" in out:
            out = out.replace("{wd}", WEEKDAYS.get(g[0], g[0])).replace("{mo}", MONTHS.get(g[2], g[2]))
        for i, part in enumerate(g):
            out = out.replace(f"{{{i}t}}", translate(part) or part).replace(f"{{{i}}}", part or "")
        return out
    return None


def translate(core):
    """Tradução de um texto já sem espaços à volta; None se não houver."""
    if core in _cache:
        return _cache[core]
    out = _lookup(core) or _pattern(core)
    if out is None:
        for sep in (" · ", " — ", " | "):
            if sep in core:
                parts = core.split(sep)
                tr = [translate(p.strip()) for p in parts]
                if any(tr):
                    out = sep.join(t if t else p for t, p in zip(tr, parts))
                break
    if out is None:
        d = DATE.fullmatch(core)
        if d:
            out = f"{d.group(1)} {MONTH_ABBR[d.group(2)]} {d.group(3)}"
    if len(_cache) < 20000:
        _cache[core] = out
    return out


def translate_text(text):
    core = text.strip()
    if not core or not re.search(r"[A-Za-zÀ-ÿ]", core):
        return text
    norm = re.sub(r"\s+", " ", core)
    tr = translate(norm)
    if tr is None and (norm.endswith(" ·") or norm.startswith("· ")):  # "Ciência ·", "· Nova conta"
        inner = norm.strip("· ").strip()
        t2 = translate(inner)
        if t2:
            tr = ("· " if norm.startswith("· ") else "") + t2 + (" ·" if norm.endswith(" ·") else "")
    if tr is None:
        return text
    lead = text[: len(text) - len(text.lstrip())]
    trail = text[len(text.rstrip()):]
    return lead + tr + trail


ATTRS = ("placeholder", "aria-label", "title", "alt", "data-confirm", "data-day", "data-confirm-click")
SKIP_TAGS = {"script", "style", "textarea", "code", "pre"}


class _Rewriter(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.skip = 0          # dentro de script/style/textarea
        self.no = []           # pilha de translate="no"

    def _tag(self, tag, attrs, closing):
        changed = False
        new = []
        meta_desc = tag == "meta" and dict(attrs).get("name") == "description"
        for k, v in attrs:
            if v and not self._no() and (k in ATTRS or (k == "content" and meta_desc)
                                      or (k == "value" and tag == "input" and dict(attrs).get("type") in ("submit", "button"))):
                tv = translate_text(v)
                if tv != v:
                    v, changed = tv, True
            new.append((k, v))
        if not changed:
            return self.get_starttag_text()
        parts = [f"<{tag}"]
        for k, v in new:
            parts.append(f" {k}" if v is None else f' {k}="{html.escape(v, quote=True)}"')
        parts.append(" />" if closing else ">")
        return "".join(parts)

    VOID = {"br", "img", "input", "meta", "link", "hr", "source", "wbr", "area", "base", "col", "embed", "track", "param"}

    def _no(self):
        return bool(self.no) and self.no[-1][1]

    def handle_starttag(self, tag, attrs):
        self.out.append(self._tag(tag, attrs, False))
        if tag in SKIP_TAGS:
            self.skip += 1
        if tag not in self.VOID:
            self.no.append((tag, dict(attrs).get("translate") == "no" or self._no()))

    def handle_startendtag(self, tag, attrs):
        self.out.append(self._tag(tag, attrs, True))

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self.skip:
            self.skip -= 1
        for i in range(len(self.no) - 1, -1, -1):  # fecha até ao elemento com o mesmo nome
            if self.no[i][0] == tag:
                del self.no[i:]
                break
        self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if self.skip:
            self.out.append(data)  # conteúdo de script/style/textarea vai como veio
            return
        if self._no():
            self.out.append(html.escape(data, quote=False))
            return
        self.out.append(html.escape(translate_text(data), quote=False))

    def handle_comment(self, data):
        self.out.append(f"<!--{data}-->")

    def handle_decl(self, decl):
        self.out.append(f"<!{decl}>")

    def handle_pi(self, data):
        self.out.append(f"<?{data}>")

    def unknown_decl(self, data):
        self.out.append(f"<![{data}]>")


def translate_html(page):
    p = _Rewriter()
    p.feed(page)
    p.close()
    return "".join(p.out)


def init_app(app):
    import json
    from flask import request

    @app.after_request
    def _english(resp):
        if request.cookies.get("ej_lang") != "en" or resp.direct_passthrough:
            return resp
        if resp.mimetype == "text/html":
            resp.set_data(translate_html(resp.get_data(as_text=True)))
        elif resp.mimetype == "application/json" and request.headers.get("X-Requested-With") == "fetch":
            # respostas da folha de comentários e dos gostos: traduz os campos de texto conhecidos
            try:
                data = json.loads(resp.get_data(as_text=True))
            except ValueError:
                return resp

            def walk(o):
                if isinstance(o, dict):
                    return {k: (translate_html(v) if k == "html" and isinstance(v, str)
                                else walk(v) if k not in ("body", "name", "initials", "avatar", "delete_url", "title",
                                                          "post_url", "login_url") else v) for k, v in o.items()}
                if isinstance(o, list):
                    return [walk(x) for x in o]
                if isinstance(o, str):
                    return translate_text(o)
                return o
            resp.set_data(json.dumps(walk(data), ensure_ascii=False))
        return resp

    @app.context_processor
    def _js_strings():
        return {"js_i18n": json.dumps(JS, ensure_ascii=False) if request.cookies.get("ej_lang") == "en" else ""}
