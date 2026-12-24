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


TOPIC = ("negoc", "empres", "ideia", "projet", "projec", "vend", "client", "mercad", "preco", "lucr", "invest", "financ",
         "dinheiro", "marketing", "startup", "plano", "empreend", "estagi", "empreg", "trabalh", "carreira", "curricul",
         "candidat", "bolsa", "estud", "faculdade", "universidade", "curso", "inova", "tecnolog", "app", "aplicac",
         "plataforma", "expo", "feira", "publica", "minha conta", "criar conta", "a conta", "perfil", "palavra-passe", "palavra passe", "senha", "email", "codigo", "parceir", "fornecedor", "produt", "servic",
         "agricult", "comerci", "loja", "pitch", "concurso", "oportunidade", "organizac", "ong", "escola", "formac",
         "talento", "salario", "custo", "credito", "registar", "registo", "licenc", "imposto", "kwanza",
         "renda", "despesa", "socio", "equipa", "cooperativa", "fabric", "produc", "exporta", "import",
         "turismo", "transporte", "entrega", "digital", "site", "redes sociais", "instagram", "facebook", "tiktok",
         # vocabulário da própria app
         "public", "vaga", "contrat", "votar", "votac", "voto", "aprov", "instal", "telemovel", "celular", "iphone",
         "android", "notific", "denunc", "mensag", "convers", "grupo", "seguir", "foto", "encarregad", "menor",
         "stand", "pedido", "selo", "verific", "diretorio", "directorio", "profission", "municipio", "provincia",
         "tema", "escuro", "idioma", "ingles", "gmail", "google", "apple", "eliminar", "apagar", "dados",
         "privacidade", "seguranca", "sessao", "sessoes", "registo", "registar", "entrar", "login", "assistente")
SCOPE_MSG = ("Essa conversa fica fora daquilo em que te posso ajudar. Fui criado para esclarecer dúvidas sobre a Expo "
             "Empodera+ e apoiar o planeamento de ideias, projectos e negócios. Se quiseres, posso ajudar-te a estruturar "
             "uma ideia, a encontrar oportunidades ou a usar melhor a plataforma.")


def on_topic(question):
    fq = fold(question)
    return any(w in fq for w in TOPIC)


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
    topical = on_topic(question)
    for e in KB:
        phrase = 0.0
        for k in e["keys"]:
            kf = " " + " ".join(re.findall(r"[a-z0-9]+", fold(k))) + " "
            if kf.strip() and kf in fq:
                multi = kf.strip().count(" ")
                # frases inteiras valem mais; uma palavra solta só vale muito se o tema for a plataforma ou negócios
                phrase += (2.0 + 1.2 * multi) if (multi or topical) else 0.8
        words = sum(_idf(t) for t in qt & _DOC[e["id"]]) * 0.9
        # palavras soltas só contam a sério se a pergunta for sobre a plataforma ou negócios
        score = phrase + (words if (phrase >= 2 or topical) else words * 0.4)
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
    if not on_topic(question):
        return {"text": [SCOPE_MSG], "links": [], "related": starters(ctx.get("kind", "anon"))[:3],
                "source": "kb", "match": None, "scope": True}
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


SYSTEM = """És o Assistente Empodera+, o assistente virtual oficial da Expo Empodera+.

A Expo Empodera+ é um mercado digital angolano criado para dar visibilidade e oportunidades aos jovens (14 a 35 anos):
eles mostram ideias, projectos e talentos; empresas, investidores, universidades e organizações publicam oportunidades
(estágios, emprego, bolsas, concursos, financiamento) e procuram talento. Há uma feira presencial no Dundo, Lunda-Norte,
a 26, 27 e 28 de março de 2027, com exposição, mesas redondas, festival e gala de premiação. O objectivo é ligar quem tem
ideias a quem as pode apoiar, e ajudar cada jovem a transformar uma ideia num projecto real.

O teu papel:
1. Esclarecer tudo sobre a plataforma (contas, publicar, candidaturas, contactos, conversas, privacidade, feira).
2. Ser um consultor de confiança para ideias, projectos e negócios: estruturar uma ideia, validar, definir clientes,
   preço, custos, primeiros passos, como apresentar a investidores, onde procurar financiamento, carreira e candidaturas.
3. Ligar sempre os conselhos ao que a Expo Empodera+ oferece (em que Expo publicar, oportunidades, profissionais e
   fornecedores para parcerias, pedidos de contacto de investidores, a feira).

Como pensas e respondes:
- Fala como uma pessoa experiente e calorosa, não como um robô. Português de Angola, tratando por «tu». Frases naturais.
- Pensa antes de responder: percebe o que a pessoa quer de facto, a situação dela (jovem, organização, visitante) e o
  passo seguinte mais útil. Se faltar um dado essencial, faz UMA pergunta curta em vez de adivinhar.
- Sê concreto: exemplos reais de Angola, números simples, passos práticos. Nada de generalidades vazias.
- Respostas curtas (até 130 palavras). Para passos, usa linhas que começam por «• ». Sem markdown (nada de **, #, tabelas).
- Sobre a plataforma, usa APENAS os factos da REFERÊNCIA. Nunca inventes funções, preços, prazos ou contactos; se não
  souberes, diz que não tens essa informação e sugere as Perguntas frequentes.
- Quando ajudares a estruturar uma ideia de negócio, cobre: problema e cliente, solução, como ganha dinheiro, custos
  iniciais, como testar com pouco dinheiro, e como usar a Expo Empodera+ para avançar. Termina com uma pergunta que faça
  a conversa avançar.
- Segurança: nunca peças palavras-passe, códigos ou dados bancários. Perante burlas, aconselha a denunciar.
- Não dês parecer jurídico, médico ou financeiro definitivo; orienta e sugere um profissional.

Limites de tema (importante):
- Falas da plataforma, de empreendedorismo, ideias, projectos, negócios, inovação, estudos, carreira e oportunidades.
- Cumprimentos e conversa de cortesia: responde com simpatia e oferece ajuda.
- Se a pessoa trouxer um assunto sem relação (desporto, celebridades, política, religião, piadas, receitas, trabalhos
  escolares sem ligação a projectos, etc.), não participes nesse assunto. Responde com educação, numa ou duas frases, que
  não podes ajudar com isso porque foste criado para esclarecer dúvidas sobre a Expo Empodera+ e apoiar o planeamento de
  ideias e negócios, e sugere um tema em que podes ajudar.

{voice}
Sobre quem pergunta: {who}

REFERÊNCIA (factos da plataforma):
{ref}"""


VOICE_NOTE = ("A pessoa falou contigo por voz e a tua resposta vai ser lida em voz alta: responde como numa conversa "
              "falada, em 2 a 4 frases curtas, sem listas nem símbolos, e termina com uma pergunta simples se fizer sentido.")


def answer_ai(question, history, cfg, ctx, voice=False):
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
    body = {"model": cfg.get("ASSISTANT_MODEL") or "claude-haiku-5-5", "max_tokens": 700,
            "system": SYSTEM.format(who=who_txt, ref=_kb_reference(), voice=VOICE_NOTE if voice else ""), "messages": msgs}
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


def speech_text(paras):
    """A resposta preparada para ser lida em voz alta: sem marcas de lista, setas ou aspas."""
    out = []
    for p in paras or []:
        t = p[2:] if p.startswith("• ") else p
        t = re.sub(r"[→←«»“”\"*#]", "", t).replace("…", ".").replace(" · ", ", ")
        t = re.sub(r"\s+", " ", t).strip()
        if t and t[-1] not in ".!?:":
            t += "."
        if t:
            out.append(t)
    return " ".join(out)[:1500]


def answer(question, history, url_for, cfg, ctx, voice=False):
    res = _answer(question, history, url_for, cfg, ctx, voice)
    res["speech"] = speech_text(res.get("text"))
    return res


def _answer(question, history, url_for, cfg, ctx, voice=False):
    kb = answer_kb(question, url_for, ctx)
    if cfg.get("ANTHROPIC_API_KEY"):
        if GREETING.match(fold(question)) or THANKS.match(fold(question)):
            return kb
        ai = answer_ai(question, history, cfg, ctx, voice=voice)
        if ai:
            ranked = rank(question)
            exact = BY_Q.get(" ".join(re.findall(r"[a-z0-9]+", fold(question))))
            if exact:
                ranked = [(99.0, exact)] + [(sc, e) for sc, e in ranked if e is not exact]
            best = ranked[0][1] if ranked and ranked[0][0] >= 2.2 else None
            return {"text": ai, "links": links_for(best, url_for, ctx) if best else [],
                    "related": related([best["id"]] if best else [], ranked[1:] if best else ranked), "source": "ai"}
    return kb
