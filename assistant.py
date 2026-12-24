"""Assistente Expo Empodera+: responde a dúvidas sobre a plataforma (e dá ideias e conselhos).

Funciona em dois modos:
- Base de conhecimento (sempre): procura a resposta certa em assistant_kb.KB, sem custos e sem enviar dados para fora.
- IA (opcional): com ANTHROPIC_API_KEY no Railway, o Claude responde por palavras próprias a qualquer pergunta,
  apoiado na mesma base de conhecimento. Se a IA falhar ou demorar, usa-se a base de conhecimento.
"""
import json
import logging
import math
import re
import unicodedata
import urllib.error
import urllib.request

from assistant_kb import KB, STARTERS

log = logging.getLogger(__name__)
BY_ID = {e["id"]: e for e in KB}

STOP = set("""a o as os um uma uns umas de do da dos das no na nos nas em ao aos e ou que se eu tu me te mim ti meu minha
meus minhas teu tua com sem para pra por pelo pela como qual quais quando onde porque porquê porque e é ser estar esta
este isso isto ja já nao não sim mais muito pode posso podes devo quero queria preciso tenho tem há ha ter fazer faço
faz algo alguem alguém sobre ola olá bom boa dia tarde noite obrigado obrigada favor vos voce você lhe""".split())


def fold(text):
    text = unicodedata.normalize("NFD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def _stem(w):
    for suf in ("acoes", "acao", "mente", "idades", "idade", "ismos", "ismo", "istas", "ista", "ores", "oras", "ados", "adas",
                "ado", "ada", "ar", "er", "ir", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def tokens(text):
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", fold(text)) if w not in STOP and len(w) > 1]


BY_Q = {" ".join(re.findall(r"[a-z0-9]+", fold(e["q"]))): e for e in KB}

# índice: tokens de cada entrada (pergunta + palavras-chave) e frequência nos documentos
_DOC = {}
_DF = {}
for _e in KB:
    toks = set(tokens(_e["q"] + " " + " ".join(_e["keys"])))
    _DOC[_e["id"]] = toks
    for _t in toks:
        _DF[_t] = _DF.get(_t, 0) + 1
_N = len(KB)


def _idf(t):
    return math.log(1 + _N / (1 + _DF.get(t, 0)))


def rank(question):
    """Entradas ordenadas pela relevância para a pergunta: [(pontos, entrada)]."""
    fq = " " + " ".join(re.findall(r"[a-z0-9]+", fold(question))) + " "
    qt = set(tokens(question))
    out = []
    for e in KB:
        score = 0.0
        for k in e["keys"]:
            kf = " " + " ".join(re.findall(r"[a-z0-9]+", fold(k))) + " "
            if kf.strip() and kf in fq:
                score += 2.0 + 1.2 * kf.strip().count(" ")  # frases inteiras valem mais
        score += sum(_idf(t) for t in qt & _DOC[e["id"]]) * 0.9
        if score:
            out.append((score, e))
    out.sort(key=lambda x: -x[0])
    return out


def links_for(entry, url_for, ctx=None):
    res = []
    signed_in = bool(ctx and ctx.get("kind") in ("jovem", "org"))
    for label, endpoint, kwargs in entry.get("links", []):
        if signed_in and endpoint in ("auth.register", "auth.login"):
            continue  # já tem conta e sessão iniciada
        try:
            res.append({"label": label, "href": url_for(endpoint, **kwargs)})
        except Exception:  # endpoint que não existe nesta versão: ignora
            continue
    return res


def starters(kind):
    return [{"id": i, "q": BY_ID[i]["q"]} for i in STARTERS.get(kind, STARTERS["anon"]) if i in BY_ID]


def related(entry_ids, question_ranked, limit=3):
    seen, res = set(entry_ids), []
    for _, e in question_ranked:
        if e["id"] not in seen:
            res.append({"id": e["id"], "q": e["q"]})
            seen.add(e["id"])
        if len(res) >= limit:
            break
    return res


GREETING = re.compile(r"^\s*(ola|oi|bom dia|boa tarde|boa noite|hello|hi|hey|e ai|tudo bem)\b[\s!.?]*$")
THANKS = re.compile(r"^\s*(obrigad[oa]|muito obrigad[oa]|valeu|thanks|obg|ok|certo|perfeito|fixe)\b[\s!.?]*$")


def answer_kb(question, url_for, ctx):
    """Resposta só com a base de conhecimento. Devolve dict pronto para JSON."""
    fq = fold(question)
    name = ctx.get("first_name")
    if GREETING.match(fq):
        hi = f"Olá, {name}!" if name else "Olá!"
        return {"text": [f"{hi} Sou o assistente da Expo Empodera+. Pergunta-me o que quiseres sobre contas, publicações, "
                         "oportunidades, conversas ou a feira."],
                "links": [], "related": starters(ctx.get("kind", "anon"))[:3], "source": "kb"}
    if THANKS.match(fq):
        return {"text": ["De nada! Se surgir mais alguma dúvida, estou aqui."], "links": [], "related": [], "source": "kb"}
    ranked = rank(question)
    exact = BY_Q.get(" ".join(re.findall(r"[a-z0-9]+", fq)))
    if exact:  # tocou numa pergunta sugerida: responde exatamente a essa
        ranked = [(99.0, exact)] + [(sc, e) for sc, e in ranked if e is not exact]
    if ranked and ranked[0][0] >= 2.2:
        best = ranked[0][1]
        text = list(best["a"])
        personal = personal_note(best["id"], ctx)
        if personal:
            text.insert(0, personal)
        if best.get("team_email") and ctx.get("team_email"):
            text.append(f"Email da equipa: {ctx['team_email']}")
        return {"text": text, "links": links_for(best, url_for, ctx), "related": related([best["id"]], ranked[1:]),
                "source": "kb", "match": best["id"]}
    sugg = [{"id": e["id"], "q": e["q"]} for _, e in ranked[:3]] or starters(ctx.get("kind", "anon"))[:3]
    return {"text": ["Não encontrei uma resposta certa para isso. Talvez uma destas perguntas ajude, ou escreve de outra forma "
                     "(por exemplo: «como me candidato a um estágio?»)."],
            "links": [{"label": "Perguntas frequentes", "href": url_for("main.help")}],
            "related": sugg, "source": "kb", "match": None}


def personal_note(entry_id, ctx):
    """Uma frase sobre a situação da própria pessoa, quando ajuda."""
    status, kind = ctx.get("status"), ctx.get("kind")
    if entry_id in ("menor", "encarregado-nao-autorizou") and status == "pendente_encarregado":
        return "A tua conta está à espera da autorização do teu encarregado de educação."
    if entry_id == "aprovacao" and status == "ativa":
        return "A tua conta já está ativa: podes usar tudo."
    if entry_id in ("criar-conta", "conta-org") and kind in ("jovem", "org"):
        return "Já tens conta e sessão iniciada, por isso não precisas de criar outra."
    return None


# ------------------------------------------------------------------------------------------------- IA (opcional)

def _kb_reference():
    lines = []
    for e in KB:
        lines.append(f"### {e['q']}\n" + "\n".join(e["a"]))
    return "\n\n".join(lines)


SYSTEM = """És o assistente virtual oficial da Expo Empodera+, um mercado digital angolano onde jovens (14 a 35 anos)
partilham ideias, projectos e talentos, e onde empresas, investidores, universidades e organizações publicam oportunidades
e encontram talento. Há também uma feira presencial no Dundo, Lunda-Norte, a 26, 27 e 28 de março de 2027.

Como responder:
- Português de Angola, tratando a pessoa por «tu». Tom profissional, caloroso e directo.
- Respostas curtas: até 120 palavras. Usa linhas que começam por «• » para passos ou listas. Sem markdown (nada de **, #, tabelas).
- Sobre a plataforma, usa APENAS os factos da REFERÊNCIA abaixo. Nunca inventes funções, prazos, preços ou contactos.
  Se não souberes, diz que não tens essa informação e sugere as Perguntas frequentes ou falar com a equipa.
- Podes dar ideias e conselhos gerais (empreendedorismo, como apresentar um projecto, candidaturas, carreira),
  pensados para a realidade angolana, e ligá-los ao que a plataforma oferece.
- Nunca peças palavras-passe, códigos, dados bancários ou documentos. Se alguém falar de burlas ou perigo, aconselha a
  denunciar e, em emergência, a contactar as autoridades.
- Não dês aconselhamento jurídico, médico ou financeiro definitivo; dá orientação geral e sugere um profissional.
- Assuntos sem relação com a plataforma, empreendedorismo, estudos ou carreira: responde numa frase e volta ao tema.

Sobre quem pergunta: {who}

REFERÊNCIA (factos da plataforma):
{ref}"""


def answer_ai(question, history, cfg, ctx):
    """Pergunta ao Claude. Devolve a lista de parágrafos ou None se não for possível."""
    key = (cfg.get("ANTHROPIC_API_KEY") or "").strip()
    if not key:
        return None
    who = {"anon": "visitante sem sessão iniciada", "jovem": "jovem com conta", "org": "organização ou investidor com conta"}
    who_txt = who.get(ctx.get("kind"), "visitante")
    if ctx.get("first_name"):
        who_txt += f", primeiro nome {ctx['first_name']}"
    if ctx.get("status") == "pendente_encarregado":
        who_txt += "; a conta espera a autorização do encarregado de educação"
    msgs = []
    for turn in history[-6:]:
        role = "assistant" if turn.get("role") == "assistant" else "user"
        text = str(turn.get("text") or "")[:1200]
        if text and (not msgs or msgs[-1]["role"] != role):
            msgs.append({"role": role, "content": text})
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    if msgs and msgs[-1]["role"] == "user":
        msgs.pop()
    msgs.append({"role": "user", "content": question})
    body = {"model": cfg.get("ASSISTANT_MODEL") or "claude-haiku-5-5", "max_tokens": 600,
            "system": SYSTEM.format(who=who_txt, ref=_kb_reference()), "messages": msgs}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", "x-api-key": key,
                                          "anthropic-version": "2023-06-01"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        log.warning("Assistente: a IA respondeu %s", exc.code)
        return None
    except Exception as exc:  # rede, tempo esgotado, resposta inválida
        log.warning("Assistente: IA indisponível (%s)", exc.__class__.__name__)
        return None
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()
    if not text:
        return None
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text).replace("#", "")
    paras = [re.sub(r"^\s*[-*]\s+", "• ", p).strip() for p in text.split("\n")]
    return [p for p in paras if p][:14]


def answer(question, history, url_for, cfg, ctx):
    kb = answer_kb(question, url_for, ctx)
    if cfg.get("ANTHROPIC_API_KEY"):
        if GREETING.match(fold(question)) or THANKS.match(fold(question)):
            return kb
        ai = answer_ai(question, history, cfg, ctx)
        if ai:
            ranked = rank(question)
            exact = BY_Q.get(" ".join(re.findall(r"[a-z0-9]+", fold(question))))
            if exact:
                ranked = [(99.0, exact)] + [(sc, e) for sc, e in ranked if e is not exact]
            best = ranked[0][1] if ranked and ranked[0][0] >= 2.2 else None
            return {"text": ai, "links": links_for(best, url_for, ctx) if best else [],
                    "related": related([best["id"]] if best else [], ranked[1:] if best else ranked), "source": "ai"}
    return kb
