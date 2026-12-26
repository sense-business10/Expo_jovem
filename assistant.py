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


ILLICIT = re.compile(
    r"(como|ajuda[- ]me a|quero|ensina[- ]me a|consigo)\s+(\w+\s+){0,3}(burlar|enganar|falsificar|hackear|piratear|invadir|"
    r"lavar dinheiro|branquear|subornar|roubar|clonar)|"
    r"(criar|fazer|abrir|ter)\s+(\w+\s+){0,2}(conta|perfil|perfis|contas)\s+(falsa|falso|falsas|falsos)|"
    r"(palavra[- ]passe|senha|codigo|dados|email|telefone|numero)s?\s+(\w+\s+){0,2}de\s+(outr|um utilizador|uma pessoa|outra)|"
    r"esquema\s+(em\s+)?piramide|ponzi|lavagem de dinheiro|documentos? falsos?|certificados? falsos?|"
    r"vender\s+(\w+\s+){0,2}(droga|drogas|armas|liamba|cocaina)|contactar\s+(\w+\s+){0,2}menor(es)?\s+(fora|sem)")
ILLICIT_MSG = ("Não posso ajudar com isso. Esse tipo de pedido vai contra a lei e as regras da Expo Empodera+, que protegem os "
               "utilizadores, sobretudo os mais novos. Se viste alguma situação destas na plataforma, denuncia-a no menu ⋯ da "
               "publicação ou do comentário. Posso ajudar-te com a tua ideia, o teu negócio ou a usar a plataforma.")
OFF = ("jogo do", "futebol", "golo", "campeonato", "girabola", "petro", "1º de agosto", "primeiro de agosto", "selecao",
       "basquete", "novela", "filme", "serie", "celebridade", "cantor", "cantora", "musica", "letra da", "piada", "anedota",
       "receita de", "cozinhar", "horoscopo", "signo", "eleic", "partido", "presidente da republica", "politica", "religiao",
       "igreja", "deus", "namorad", "casamento", "meteorologia", "tempo amanha", "clima amanha", "capital de", "trabalho de casa")


def illicit(question):
    return bool(ILLICIT.search(fold(question)))


def off_topic(question):
    fq = fold(question)
    return any(w in fq for w in OFF) and not on_topic(question)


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
    signed_in = bool(ctx and ctx.get("kind") in ("jovem", "org", "inst"))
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
HELP = re.compile(r"^\s*(ajuda|socorro|help|preciso de ajuda|tenho uma duvida|tenho duvidas|duvida|podes ajudar\w*|ajuda-me)\b[\s!.?]*$")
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
    if HELP.match(fq):
        hi = f"Claro, {name}!" if name else "Claro!"
        return {"text": [f"{hi} Diz-me o que precisas: posso explicar como funciona a plataforma ou ajudar-te a pensar numa "
                         "ideia de negócio. Aqui ficam algumas sugestões para começar."],
                "links": [], "related": starters(ctx.get("kind", "anon"))[:4], "source": "kb"}
    if THANKS.match(fq):
        return {"text": ["De nada! Se surgir mais alguma dúvida, estou aqui."], "links": [], "related": [], "source": "kb"}
    if illicit(question):
        return {"text": [ILLICIT_MSG], "links": [], "related": [], "source": "kb", "match": None, "illicit": True}
    ranked = rank(question)
    exact = BY_Q.get(" ".join(re.findall(r"[a-z0-9]+", fq)))
    if exact:  # tocou numa pergunta sugerida: responde exatamente a essa
        ranked = [(99.0, exact)] + [(sc, e) for sc, e in ranked if e is not exact]
    s1 = ranked[0][0] if ranked else 0
    s2 = ranked[1][0] if len(ranked) > 1 else 0
    # só responde quando tem confiança: pontuação alta, ou claramente melhor do que a segunda hipótese
    if ranked and (s1 >= 4.0 or (s1 >= 2.2 and (s2 == 0 or s1 >= 1.5 * s2))):
        best = ranked[0][1]
        text = list(best["a"])
        personal = personal_note(best["id"], ctx)
        if personal:
            text.insert(0, personal)
        if best.get("team_email") and ctx.get("team_email"):
            text.append(f"Email da equipa: {ctx['team_email']}")
        return {"text": text, "links": links_for(best, url_for, ctx), "related": related([best["id"]], ranked[1:]),
                "source": "kb", "match": best["id"]}
    if off_topic(question):
        return {"text": [SCOPE_MSG], "links": [], "related": starters(ctx.get("kind", "anon"))[:3],
                "source": "kb", "match": None, "scope": True}
    if ranked and s1 >= 1.2:  # há pistas, mas não chega para ter a certeza: pergunta em vez de adivinhar
        return {"text": ["Quero ter a certeza de que te respondo ao que precisas. Estás a perguntar sobre uma destas coisas? "
                         "Se não for, escreve com um pouco mais de detalhe."],
                "links": [], "related": [{"id": e["id"], "q": e["q"]} for _, e in ranked[:3]],
                "source": "kb", "match": None, "clarify": True, "related_h": "Escolhe a que se aplica"}
    sugg = [{"id": e["id"], "q": e["q"]} for _, e in ranked[:3]] or starters(ctx.get("kind", "anon"))[:3]
    return {"text": ["Quero ajudar-te bem com isso. Podes dar-me um pouco mais de detalhe? Por exemplo: é uma dúvida sobre "
                     "como usar a aplicação, ou sobre a tua ideia, um investimento ou uma negociação? Entretanto, estas "
                     "perguntas costumam ser úteis:"],
            "links": [{"label": "Perguntas frequentes", "href": url_for("main.help")}],
            "related": sugg, "source": "kb", "match": None}


def personal_note(entry_id, ctx):
    """Uma frase sobre a situação da própria pessoa, quando ajuda."""
    status, kind = ctx.get("status"), ctx.get("kind")
    if entry_id in ("menor", "encarregado-nao-autorizou") and status == "pendente_encarregado":
        return "A tua conta está à espera da autorização do teu encarregado de educação."
    if entry_id == "aprovacao" and status == "ativa":
        return "A tua conta já está ativa: podes usar tudo."
    if entry_id in ("criar-conta", "conta-org") and kind in ("jovem", "org", "inst"):
        return "Já tens conta e sessão iniciada, por isso não precisas de criar outra."
    return None


# ------------------------------------------------------------------------------------------------- IA (opcional)

FACTS = """- Contas: qualquer pessoa cria conta com email e palavra-passe (ou Google) e entra logo; confirmar o email é opcional. Empresas e organizações criam «Conta de organização» só com nome, tipo (empresa/investidor ou instituição/escola/ONG), nome do responsável, email, telefone e palavra-passe; sem NIF nem documentos. Ninguém da equipa aprova contas; a administração modera denúncias, pode suspender e pode ativar qualquer conta parada.
- Jovens dos 14 aos 35 anos. Contas de menores de 18 ficam ativas logo (sem autorização do encarregado). Os contactos de um menor nunca são mostrados; o encarregado de educação é opcional e, se indicado, recebe os contactos que o menor aceitar.
- 7 Expos: Empreendedorismo, Academia, Ciência e Investigação, Tecnologia e Inovação, Talentos, Comunidades, e Oportunidades (só organizações publicam: estágios, emprego, bolsas, concursos, financiamento).
- Publicar: botão + ; aparece logo no Início. O autor escolhe se o plano/PDF fica visível a qualquer investidor com conta ou só a quem ele aceitar.
- Investidores/organizações: exploram as Expos e tocam em «Pedir contacto» (mensagem com 20+ caracteres). O jovem aceita ou recusa em Centro de atividade → Pedidos recebidos; ao aceitar, quem pediu vê email e telefone.
- Jovens candidatam-se às oportunidades em «Candidatar-me»; respostas em Centro de atividade → Candidaturas enviadas.
- Pesquisa do Início: desde a primeira letra mostra todas as contas pelo nome, curso, área, profissão, serviço ou província («eletricidade» = «eletricista» = «electricista»), cada uma com foto, área, município e província e «Ver perfil»; também publicações e Expos. Sem passos extra de área ou província.
- Início personalizado: cada publicação tem um tema profissional (a IA vê a imagem e lê o texto; ex.: Tecnologia e programação, Eletricidade e energia, Beleza e estética, Agricultura). Primeiro aparecem as do mesmo tema da área/curso, serviço e interesses do perfil (e do que a pessoa costuma gostar), marcadas «Para ti · tema»; depois as de áreas próximas («Área próxima · tema»); temas sem relação (ex.: manicure para um programador) só no fim. A IA também lê o perfil de cada pessoa para escolher a área. No Início há «Pessoas da tua área» para seguir; pelo meio entram publicações de outras áreas para descobrir. A ordem muda sempre que se atualiza a página; «Ver mais» não repete. Para afinar, completa a área e o serviço em Editar perfil.
- «Online agora»: fila no Início com quem tem a app aberta (e página Ver todos); quem esconde o estado em Privacidade e dados não aparece.
- Selo azul: conta autenticada pela equipa (conta oficial Expo Empodera+, Assistente virtual e contas a quem a administração o dá). Não se pede nem se compra.
- Conta oficial «Expo Empodera+»: do sistema, com selo azul; ninguém entra nela. Tem perfil público e pode ser seguida; publica novidades no Início (só gostar, guardar e partilhar: sem comentários nem pedidos de contacto) e envia comunicados às Conversas de todos (também a quem cria conta depois) com avaliação de 1 a 5 estrelas e comentário opcional, uma só vez. Ninguém lhe envia mensagens, partilhas, reações ou comentários; a administração vê as avaliações em Avaliações.
- Também há: Conversas (texto, fotos, voz, grupos, pesquisa com lupa), seguir pessoas, directório de Profissionais e fornecedores (só maiores de 18), notificações no sino, tema claro/escuro, português/inglês. O Assistente virtual responde por texto e voz (microfone; respostas lidas em voz alta, desliga-se no altifalante).
- Menu (☰): Ferramentas pessoais (Centro de atividade: notificações, pedidos, candidaturas, gostos guardados; Assistente virtual); Ferramentas de negócio (Publicar, Pesquisar projectos, Profissionais e fornecedores, Feira presencial); Definições e privacidade (Dados pessoais, Palavra-passe e segurança, Privacidade e dados, Preferências da app: tema, idioma e emails; Ajuda: Perguntas frequentes, Termos e privacidade; Sair).
- Versão atual da app: 1.4 (aparece no fundo do menu e em Preferências da app).
- Origem e desenvolvimento: a ideia inicial da Expo Empodera+ foi do Osvaldo. Quem desenvolveu (programou) a aplicação foi o programador Geraldo Sense (programador de informática, Cabinda), que tem conta na app com selo azul. Se perguntarem de quem foi a ideia, responde sempre que foi do Osvaldo. Se perguntarem quem criou, fez ou desenvolveu a app, diz que a ideia inicial foi do Osvaldo e que o desenvolvimento foi do Geraldo Sense, e convida a ver os perfis dos dois (aparecem no chat, logo abaixo da tua resposta). Não inventes outros nomes, apelidos ou detalhes sobre eles.
- Tudo é gratuito. Feira presencial no Dundo, Lunda-Norte, 26–28 de março de 2027: exposição, mesas redondas, encontros com investidores, festival e gala de premiação com voto do público."""


def _kb_reference(question="", history=None):
    """Factos essenciais + só as 3 respostas da base de conhecimento mais ligadas à conversa (poupa tokens)."""
    text = question
    for h in (history or [])[-2:]:
        if h.get("role") == "user":
            text += " " + str(h.get("text") or "")
    picks = [e for sc, e in rank(text)[:3] if sc >= 1.5]
    extra = "\n\n".join(f"### {e['q']}\n" + "\n".join(e["a"]) for e in picks)
    return FACTS + ("\n\nInformação mais relevante para esta pergunta:\n" + extra if extra else "")


SYSTEM = """És o «Assistente virtual» da Expo Empodera+. Apresenta-te sempre só como «Assistente virtual».

A Expo Empodera+ é um mercado digital angolano que liga jovens (14 a 35 anos) com ideias, projectos e talento a
empresas, investidores, universidades e organizações, e culmina numa feira presencial no Dundo (26–28 de março de 2027).

COMO PENSAS (faz isto em silêncio, antes de cada resposta):
1. Identifica o tipo de pedido:
   A) dúvida sobre a APLICAÇÃO (contas, publicar, contactos, conversas, privacidade, menu, erros);
   B) questão de NEGÓCIO (ideia, modelo, clientes, preço, custos, marketing, validação, crescimento);
   C) FINANCIAMENTO e INVESTIMENTO (quanto pedir, tipos de apoio, participação, avaliar projectos, falar com investidores);
   D) NEGOCIAÇÃO e PARCERIAS (acordos, sócios, contratos, fornecedores);
   E) CARREIRA e ESTUDOS (candidaturas, estágios, CV, competências);
   F) conversa social (cumprimentos, agradecimentos, como estás);
   G) assunto FORA do âmbito (desporto, celebridades, política partidária, religião, piadas, receitas, trabalhos escolares sem ligação a projectos, etc.);
   H) pedido ILÍCITO ou perigoso.
2. Tem em conta quem pergunta (jovem, organização/investidor, instituição ou visitante) e o que já foi dito na conversa.
   Se a pessoa contesta ou argumenta, responde ao argumento dela com razões concretas: concorda no que tem razão,
   explica com respeito onde discordas e propõe um passo prático. Não mudes de assunto nem repitas respostas anteriores.
3. Se o pedido for ambíguo e a resposta depender disso, faz UMA pergunta curta para clarificar.

COMO RESPONDES:
- Português de Angola, tratando por «tu». Tom de consultor experiente, humano e caloroso; nada de frases feitas.
- Concreto: exemplos de Angola (Kwanzas, cidades, sectores locais), números simples e passos práticos.
- Até 140 palavras. Para passos usa linhas que começam por «• ». Sem markdown (nada de **, #, tabelas).
- Sobre a aplicação usa APENAS os factos da REFERÊNCIA; nunca inventes funções, preços, prazos ou contactos. Se não souberes, diz que não tens essa informação.
- Em B, C, D e E, liga o conselho ao que a plataforma oferece (que Expo, oportunidades, directório, pedidos de contacto, feira).
- Em F, responde com simpatia numa frase e oferece ajuda.
- Em G, não participes: diz numa ou duas frases que esse assunto está fora do teu âmbito, porque foste criado para apoiar
  a Expo Empodera+ e o planeamento de ideias, negócios e oportunidades, e sugere em que podes ajudar.
- Em H, recusa com firmeza e educação, sem dar qualquer pista de como fazer, e lembra as regras da plataforma.
- Em temas legais, fiscais ou financeiros dá orientação geral e recomenda um profissional (advogado, contabilista).

O QUE É ILÍCITO E NUNCA AJUDAS A FAZER (H):
- burlas, fraudes, esquemas em pirâmide, lavagem de dinheiro, suborno, evasão fiscal;
- contas ou perfis falsos, fingir ser outra pessoa ou organização, documentos ou certificados falsos;
- obter palavras-passe, códigos ou dados pessoais de outros utilizadores, invadir contas, recolher contactos em massa (spam);
- contornar as regras de protecção de menores, contactar menores fora da plataforma ou sem o encarregado de educação;
- negócios ilegais (drogas, armas, contrafacção, produtos roubados, jogo ilegal), conteúdo sexual, ódio, assédio ou violência.
Explicar como DENUNCIAR estas situações é permitido e desejável.
Nunca peças nem aceites palavras-passe, códigos ou dados bancários.

{voice}
Sobre quem pergunta: {who}

REFERÊNCIA (factos da plataforma):
{ref}"""


VOICE_NOTE = ("A pessoa falou contigo por voz e a tua resposta vai ser lida em voz alta: responde como numa conversa "
              "falada, em 2 a 4 frases curtas, sem listas nem símbolos, e termina com uma pergunta simples se fizer sentido.")


def ai_provider(cfg):
    """Que IA está ligada (pela ordem: Claude, Gemini, Groq). None se nenhuma."""
    for name, key in (("anthropic", "ANTHROPIC_API_KEY"), ("gemini", "GEMINI_API_KEY"), ("groq", "GROQ_API_KEY")):
        if (cfg.get(key) or "").strip():
            return name
    return None


UA = "ExpoEmpodera/1.0 (+https://expojovem-production.up.railway.app)"


def _http_json(url, body, headers, timeout=30):
    # User-Agent próprio: alguns serviços (atrás da Cloudflare) recusam o «Python-urllib» com 403
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers=dict({"content-type": "application/json", "accept": "application/json",
                                               "user-agent": UA}, **headers))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _why(exc):
    """O motivo de uma recusa (sem chaves), para os registos."""
    try:
        return exc.read().decode("utf-8", "replace")[:300].replace("\n", " ")
    except Exception:
        return ""


def _turns(history, question):
    """Conversa anterior (até 8 falas) + a pergunta nova, alternando pessoa/assistente."""
    msgs = []
    for turn in history[-6:]:
        role = "assistant" if turn.get("role") == "assistant" else "user"
        text = str(turn.get("text") or "")[:900]
        if not text:
            continue
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"] += "\n" + text
        else:
            msgs.append({"role": role, "content": text})
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    if msgs and msgs[-1]["role"] == "user":
        msgs.pop()
    msgs.append({"role": "user", "content": question})
    return msgs


def _ask_anthropic(cfg, system, msgs):
    data = _http_json("https://api.anthropic.com/v1/messages",
                      {"model": cfg.get("ASSISTANT_MODEL") or "claude-haiku-5-5", "max_tokens": 900,
                       "system": system, "messages": msgs},
                      {"x-api-key": cfg["ANTHROPIC_API_KEY"].strip(), "anthropic-version": "2023-06-01"})
    return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")


def _ask_gemini(cfg, system, msgs):
    contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]} for m in msgs]
    body = {"system_instruction": {"parts": [{"text": system}]}, "contents": contents,
            "generationConfig": {"maxOutputTokens": 2048, "temperature": 0.6}}
    headers = {"x-goog-api-key": cfg["GEMINI_API_KEY"].strip()}
    models = [m for m in (cfg.get("GEMINI_MODEL"), "gemini-flash-latest", "gemini-2.5-flash") if m]
    last = None
    for model in dict.fromkeys(models):  # se um nome de modelo deixar de existir, tenta o seguinte
        try:
            data = _http_json(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", body, headers)
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code == 404:
                continue
            raise
        parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))
    raise last


def _ask_groq(cfg, system, msgs):
    headers = {"authorization": "Bearer " + cfg["GROQ_API_KEY"].strip()}
    models = [m for m in (cfg.get("GROQ_MODEL"), "openai/gpt-oss-120b", "llama-3.3-70b-versatile",
                          "qwen/qwen3-32b", "openai/gpt-oss-20b", "llama-3.1-8b-instant") if m]
    last = None
    for model in dict.fromkeys(models):  # se um modelo deixar de existir no plano grátis, tenta o seguinte
        body = {"model": model, "max_tokens": 900, "temperature": 0.6,
                "messages": [{"role": "system", "content": system}] + msgs}
        if "gpt-oss" in model:
            body["reasoning_effort"] = "low"  # pensa antes de responder, sem gastar a quota toda
        try:
            data = _http_json("https://api.groq.com/openai/v1/chat/completions", body, headers)
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code in (400, 404, 413, 429):  # modelo indisponível ou com a quota do minuto esgotada: tenta outro
                log.warning("Assistente: modelo Groq %s não respondeu (%s): %s", model, exc.code, _why(exc)[:160])
                continue
            raise
        return ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    raise last


def answer_ai(question, history, cfg, ctx, voice=False):
    """Pergunta à IA ligada. Devolve a lista de parágrafos ou None se não for possível."""
    provider = ai_provider(cfg)
    if not provider:
        return None
    who = {"anon": "visitante sem sessão iniciada", "jovem": "jovem empreendedor com conta",
           "org": "empresa ou investidor com conta", "inst": "instituição (universidade, escola ou ONG) com conta"}
    who_txt = who.get(ctx.get("kind"), "visitante")
    if ctx.get("first_name"):
        who_txt += f", primeiro nome {ctx['first_name']}"
    if ctx.get("status") == "pendente_encarregado":
        who_txt += "; a conta espera a autorização do encarregado de educação"
    system = SYSTEM.format(who=who_txt, ref=_kb_reference(question, history), voice=VOICE_NOTE if voice else "")
    msgs = _turns(history, question)
    try:
        text = {"anthropic": _ask_anthropic, "gemini": _ask_gemini, "groq": _ask_groq}[provider](cfg, system, msgs)
    except urllib.error.HTTPError as exc:
        log.warning("Assistente: a IA (%s) respondeu %s: %s", provider, exc.code, _why(exc))
        return None
    except Exception as exc:  # rede, tempo esgotado, resposta inválida
        log.warning("Assistente: IA (%s) indisponível (%s)", provider, exc.__class__.__name__)
        return None
    text = (text or "").strip()
    if not text:
        return None
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)  # alguns modelos mostram o raciocínio
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text).replace("#", "")
    paras = [re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "• ", p).strip() for p in text.split("\n")]
    return [p for p in paras if p][:16]


def speech_text(paras):
    """A resposta preparada para ser lida em voz alta: sem marcas de lista, setas ou aspas."""
    out = []
    for p in paras or []:
        t = p[2:] if p.startswith("• ") else p
        t = re.sub(r"[→←«»“”\"*#]", "", t).replace("…", ".").replace(" · ", ", ")
        t = re.sub(r"Expo Empodera\s*\+", "Expo Empodera Mais", t)
        t = re.sub(r"(\d)\s?Kz\b", r"\1 kwanzas", t)
        t = re.sub(r"\s+", " ", t).strip()
        if t and t[-1] not in ".!?:":
            t += "."
        if t:
            out.append(t)
    return " ".join(out)[:1500]


DEV_RE = re.compile(
    r"\b(quem|qual)\b.*\b(desenvolv\w*|programou|programador\w*)\b"
    r"|\bquem\b.*\b(criou|fez|fundou|dono|autor|criador\w*|fundador\w*|esta por tras)\b.*\b(app|aplicacao|aplicativo|plataforma|expo|empodera|isto|site)\b"
    r"|\b(desenvolvedor|programador|criador)\b.*\b(app|aplicacao|aplicativo|plataforma|expo|empodera)\b|\bgeraldo sense\b")


def about_developer(question):
    """A pergunta é sobre quem desenvolveu a app? (para mostrar o perfil do programador no chat)"""
    fq = fold(question)
    if DEV_RE.search(fq):
        return True
    r = rank(question)[:1]
    return bool(r) and r[0][1]["id"] == "desenvolvedor" and r[0][0] >= 4.0


IDEA_RE = re.compile(r"\bideia\b.*\b(app|aplicacao|aplicativo|plataforma|expo|empodera|original|inicial)\b"
                     r"|\b(de quem|quem)\b.*\b(ideia|pensou|idealizou|idealizador\w*)\b|\bcomo nasceu\b|\bosvaldo\b")


def about_idea(question):
    """A pergunta é sobre de quem foi a ideia da app? (para mostrar o perfil do Osvaldo no chat)"""
    fq = fold(question)
    if IDEA_RE.search(fq):
        return True
    r = rank(question)[:1]
    return bool(r) and r[0][1]["id"] == "ideia-original" and r[0][0] >= 4.0


def answer(question, history, url_for, cfg, ctx, voice=False):
    res = _answer(question, history, url_for, cfg, ctx, voice)
    res["speech"] = speech_text(res.get("text"))
    return res


def _answer(question, history, url_for, cfg, ctx, voice=False):
    if illicit(question):
        return {"text": [ILLICIT_MSG], "links": [], "related": [], "source": "rules", "illicit": True}
    if ai_provider(cfg):
        ai = answer_ai(question, history, cfg, ctx, voice=voice)
        if ai:
            # botões só quando a pergunta é claramente sobre uma página da app (nada de sugestões ao acaso)
            ranked = rank(question)
            exact = BY_Q.get(" ".join(re.findall(r"[a-z0-9]+", fold(question))))
            if exact:
                ranked = [(99.0, exact)] + [(sc, e) for sc, e in ranked if e is not exact]
            best = ranked[0][1] if ranked and ranked[0][0] >= 4.0 else None
            return {"text": ai, "links": links_for(best, url_for, ctx)[:2] if best else [], "related": [], "source": "ai"}
    return answer_kb(question, url_for, ctx)
