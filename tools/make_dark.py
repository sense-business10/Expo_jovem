"""Gera static/css/dark.css a partir de static/css/style.css.

Cada cor é convertida pela função que tem (fundo, texto, linha, sombra), em OKLCH, para o tema escuro.
Todas as declarações de cor são repetidas com o prefixo html[data-theme="escuro"], para a ordem e a
especificidade das regras se manterem iguais às do tema claro.

Correr de novo sempre que o style.css mudar:  python3 tools/make_dark.py
"""
import math
import re
import sys
from pathlib import Path

import tinycss2

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / "static/css/style.css", ROOT / "static/css/dark.css"
PREFIX = 'html[data-theme="escuro"]'

# Zonas que já são escuras ou de cor própria e não mudam (abertura, faixas ameixa, fotos)
SKIP = re.compile(r"\.car[-\s.{:]|\.car$|\.lb[-\s.{]|\.lb$|\.cv-pick|\.cv-cam|\.ps-cover|\.pf-cover|\.rx-burst|#splash|\.sl[-\s.{]|\.sl$|splash|\.pf-band|appbar-plum|auth-photo|photo-|\.welcome-art|"
                  r"\.fair-card|login-btn|::selection|\.sw-claro|\.sw-escuro|\.sw-auto|\.pvw|\.wp-|\.sug|\.xg-card\.has-img|\.onr|\.ps-active|\.lgx|\.org-badge|\.rso-|\.bp\b|\.sl-|\.as-av|\.is-me \.as-bub|\.as-send|\.as-link|\.as-dot|\.mn-list|\.mn-tt|\.tt-|\.mn-short|\.mn-go|\.mn-grab|\.mn-sheet|\.mn-view|\.mn-head|\.mn-title|\.mn-back|\.mn-intro|\.mn-body|\.asw-|\.vbadge|\.ch-official|\.msg-official|\.asv|\.asv-|\.fb-|\.legal-tabs|\.pr-|\.as-prof|\.mn-asw|\.ntc|\.post-why|\.hp|\.hp-|\.ntc-|\.pf-mail|\.on-|\.hm-online|\.hm-on-dot|\.ls-more|\.pp-|\.ann-|\.as-who|\.as-say|\.as-name-v|\.as-voice-btn|\.as-face|\.as-mic|\.as-play|\.as-listen|\.drawer-body|\.drawer-me|\.drawer-out|\.acct-tabs|\.sec-ok|\.sec-todo|\.ph-count|\.ph-num|\.ph-tile\.is-pick|\.ph-noprev|\.xg-img|\.avz|\.rv[-\s.{:]|\.rv$|\.dir-cta")

# Valores escuros escolhidos à mão para as variáveis principais
ROOT_VARS = {
    "--ink": "#f3ecf1", "--ink-2": "#d9ced6", "--muted": "#a99ca6", "--line": "#3a2d3b", "--bg": "#151016",
    "--surface": "#211823", "--soft": "#2a2030", "--brand-50": "#33202c", "--brand-100": "#3e2635",
    "--brand-200": "#5a3049", "--brand-700": "#e7a6c8", "--brand-900": "#f5d9e8", "--success": "#3fb67f",
    "--warning": "#e0a243", "--danger": "#ef6b5e", "--info": "#6ea8e6",
    "--shadow": "0 1px 2px rgba(0, 0, 0, .3), 0 6px 20px rgba(0, 0, 0, .25)",
    "--shadow-lg": "0 20px 50px rgba(0, 0, 0, .45)",
    # paleta dos gráficos: passos escuros da mesma paleta validada
    "--s1": "#338ced", "--s2": "#e76624", "--s3": "#00a888", "--s4": "#d28e05", "--s5": "#e24d8b", "--an-surface": "#211823",
}

COLOR_PROPS = ("color", "background", "background-color", "background-image", "border", "border-top", "border-right",
               "border-bottom", "border-left", "border-color", "border-top-color", "border-right-color",
               "border-bottom-color", "border-left-color", "outline", "outline-color", "box-shadow", "text-shadow",
               "fill", "stroke", "caret-color", "text-decoration-color", "text-decoration", "column-rule", "filter")

# ---------------------------------------------------------------- cor
HEX = re.compile(r"#([0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{4}|[0-9a-fA-F]{3})\b")
RGB = re.compile(r"rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)")
NAMED = {"white": (255, 255, 255, 1), "black": (0, 0, 0, 1)}


def parse_color(tok):
    m = HEX.fullmatch(tok)
    if m:
        h = m.group(1)
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h)
        a = int(h[6:8], 16) / 255 if len(h) == 8 else 1
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a
    m = RGB.fullmatch(tok)
    if m:
        a = m.group(4)
        a = 1 if a is None else (float(a[:-1]) / 100 if a.endswith("%") else float(a))
        return float(m.group(1)), float(m.group(2)), float(m.group(3)), a
    return NAMED.get(tok.lower())


def _lin(c):
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gam(c):
    c = max(0.0, min(1.0, c))
    return 255 * (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055)


def to_oklch(r, g, b):
    r, g, b = _lin(r), _lin(g), _lin(b)
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    L = 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s
    A = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    B = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    return L, math.hypot(A, B), math.degrees(math.atan2(B, A)) % 360


def from_oklch(L, C, H):
    A, B = C * math.cos(math.radians(H)), C * math.sin(math.radians(H))
    l = (L + 0.3963377774 * A + 0.2158037573 * B) ** 3
    m = (L - 0.1055613458 * A - 0.0638541728 * B) ** 3
    s = (L - 0.0894841775 * A - 1.2914855480 * B) ** 3
    r = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    b = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return _gam(r), _gam(g), _gam(b)


def fmt(r, g, b, a):
    r, g, b = (int(round(x)) for x in (r, g, b))
    if a >= 0.999:
        return f"#{r:02x}{g:02x}{b:02x}"
    return f"rgba({r}, {g}, {b}, {round(a, 3)})"


def convert(col, role):
    r, g, b, a = col
    L, C, H = to_oklch(r, g, b)
    if role == "bg":
        if L > 0.84:          # superfícies claras -> superfícies escuras (as mais claras continuam por cima)
            L, C = 0.15 + (L - 0.84) * 0.56, min(C * 1.4, 0.05)
        elif C < 0.06:        # cinzentos médios ou escuros usados como acento
            L = 0.27 if L < 0.45 else 1.08 - L
        # cores saturadas (botões da marca, ícones) ficam iguais
    elif role == "text":
        if L < 0.62:
            if C >= 0.1:      # texto colorido escuro -> versão clara da mesma cor
                L, C = 0.78, C * 0.8
            else:
                L, C = 0.97 - L * 0.55, min(C, 0.05)
    elif role == "line":
        if L > 0.78:
            L, C = 0.30 + (1 - L) * 0.4, min(C * 1.3, 0.05)
        elif C < 0.06:
            L = max(0.42, 1 - L * 0.9)
    elif role == "shadow":
        if L > 0.84:          # anéis claros à volta de avatares e cartões -> cor da superfície escura
            return convert(col, "bg")
        return fmt(0, 0, 0, min(a * 2.2, 0.6))
    return fmt(*from_oklch(L, C, H), a)


def role_for(prop):
    if prop in ("color", "caret-color", "text-decoration-color", "text-decoration"):
        return "text"
    if prop.startswith("border") or prop.startswith("outline") or prop == "column-rule":
        return "line"
    if prop in ("box-shadow", "text-shadow"):
        return "shadow"
    return "bg"


COLOR_TOKEN = re.compile(HEX.pattern + r"|" + RGB.pattern + r"|\b(?:white|black)\b")


def convert_value(value, role, prop):
    def rep(m):
        tok = m.group(0)
        col = parse_color(tok)
        if not col:
            return tok
        if prop in ("fill", "stroke"):
            L = to_oklch(*col[:3])[0]
            return convert(col, "text" if L < 0.75 else "bg")
        return convert(col, role)
    return COLOR_TOKEN.sub(rep, value)


def convert_var(name, value, selector):
    if selector.strip() in (":root", "html") and name in ROOT_VARS:
        return ROOT_VARS[name]
    if not COLOR_TOKEN.search(value):
        return None
    if name == "--t":
        return convert_value(value, "bg", "background")
    if name == "--d":
        return convert_value(value, "text", "color")
    if name == "--c":
        col = parse_color(value.strip())
        if col:
            L, C, H = to_oklch(*col[:3])
            if L < 0.55:
                return fmt(*from_oklch(0.66, C, H), col[3])
        return None
    return None


# ---------------------------------------------------------------- regras
def prefix_selector(sel):
    out = []
    for part in sel.split(","):
        p = part.strip()
        if not p:
            continue
        if p.startswith(":root"):
            out.append(PREFIX + p[5:])
        elif p.startswith("html"):
            out.append(PREFIX + p[4:])
        else:
            out.append(f"{PREFIX} {p}")
    return ", ".join(out)


def process_rules(rules, out, depth=0):
    for rule in rules:
        if rule.type == "qualified-rule":
            selector = tinycss2.serialize(rule.prelude).strip()
            if SKIP.search(selector):
                continue
            decls = tinycss2.parse_declaration_list(rule.content, skip_whitespace=True, skip_comments=True)
            body = []
            for d in decls:
                if d.type != "declaration":
                    continue
                name = d.lower_name
                value = tinycss2.serialize(d.value).strip()
                imp = " !important" if d.important else ""
                if name.startswith("--"):
                    new = convert_var(name, value, selector)
                    if new is not None:
                        body.append(f"{name}: {new}{imp};")
                elif name in COLOR_PROPS:
                    if "var(--ink)" in value and name.startswith("background"):
                        body.append(f"{name}: {value.replace('var(--ink)', '#3d2d3f')}{imp};")
                    elif "var(--ink)" in value and (name.startswith("border") or name.startswith("outline")):
                        body.append(f"{name}: {value.replace('var(--ink)', '#6b5a6d')}{imp};")
                    elif name == "color" and "var(--ink)" in value and "background" in rule_text(decls) and "#fff" in rule_text(decls):
                        body.append(f"{name}: {value}{imp};")
                    elif COLOR_TOKEN.search(value):
                        body.append(f"{name}: {convert_value(value, role_for(name), name)}{imp};")
                    elif "var(" in value or name in ("color", "background", "background-color", "fill", "stroke"):
                        body.append(f"{name}: {value}{imp};")  # repete para manter a ordem da cascata
            # variáveis da raiz que não aparecem escritas como cor (ex.: sombras) também mudam
            if selector.strip() == ":root":
                have = {b.split(":")[0] for b in body}
                body += [f"{k}: {v};" for k, v in ROOT_VARS.items() if k not in have]
            if body:
                out.append("  " * depth + f"{prefix_selector(selector)} {{ " + " ".join(body) + " }")
        elif rule.type == "at-rule" and rule.lower_at_keyword in ("media", "supports") and rule.content:
            inner = []
            process_rules(tinycss2.parse_rule_list(rule.content, skip_whitespace=True, skip_comments=True), inner, depth + 1)
            if inner:
                out.append(f"@{rule.lower_at_keyword} {tinycss2.serialize(rule.prelude).strip()} {{")
                out.extend(inner)
                out.append("}")


def rule_text(decls):
    return " ".join(tinycss2.serialize(d.value) for d in decls if d.type == "declaration")


def main():
    rules = tinycss2.parse_stylesheet(SRC.read_text(encoding="utf-8"), skip_whitespace=True, skip_comments=True)
    out = ["/* Gerado por tools/make_dark.py a partir de style.css — não editar à mão. */",
           f"{PREFIX} {{ color-scheme: dark; background: #151016; }}",
           f"{PREFIX} body {{ background: #151016; color: #f3ecf1; }}"]
    process_rules(rules, out)
    extra = (ROOT / "tools/dark-extra.css")
    if extra.exists():
        out.append(extra.read_text(encoding="utf-8"))
    OUT.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"dark.css: {len(out)} linhas, {OUT.stat().st_size // 1024} KB")


if __name__ == "__main__":
    sys.exit(main())
