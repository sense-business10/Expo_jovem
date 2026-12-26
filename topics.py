"""Temas profissionais: o assunto de cada publicação e de cada perfil, para o Início recomendar o que bate certo.

Uma publicação recebe temas de duas fontes:
  - a IA (Groq, modelo de visão), que vê a foto de capa e lê o título e o texto (topics_ai.py) — é a mais fiável;
  - as palavras do título, do resumo e da descrição, comparadas com a lista de cada tema abaixo.
Um perfil recebe temas da área/curso, do serviço, do interesse, da apresentação e do que a pessoa costuma gostar.

As palavras de cada tema são inícios de palavra já sem acentos (e com «ct» como «t»: electricista = eletricista).
Evitam-se raízes curtas que apanham palavras de outro assunto: «programa» (de fidelidade) não é programação e
«informações» não é informática.
"""
import re

from routes.search import norm

TOPICS = {
    "tecnologia": ("Tecnologia e programação", (
        "informatic", "programac", "programad", "programar", "software", "aplicativ", "app", "apps", "website", "websites",
        "site", "sites", "web", "codig", "computad", "tecnolog", "digital", "robotic", "desenvolvedor", "developer",
        "frontend", "backend", "fullstack", "python", "javascript", "java", "flutter", "android", "html", "css", "internet",
        "ciberseg", "hardware", "telemove", "smartphone", "startup tecnolog", "inteligencia artificial", "base de dados",
        "redes de computadores", "sistemas de informacao")),
    "eletricidade": ("Eletricidade e energia", (
        "eletric", "eletrotec", "eletron", "energi", "solar", "solares", "fotovolt", "gerador", "geradores", "voltag",
        "instalac eletric", "painel solar", "paineis solares", "iluminac", "lampad")),
    "beleza": ("Beleza e estética", (
        "manicur", "pedicur", "unha", "unhas", "maquilh", "maquiag", "makeup", "estetic", "cabeleir", "cabelo", "cabelos",
        "tranca", "trancas", "penteado", "barbear", "barbeir", "barbearia", "beleza", "cosmet", "sobrancelh", "pestan",
        "depilac", "salao", "saloes", "perfum", "skincare", "=pele")),
    "moda": ("Moda e costura", (
        "moda", "costur", "alfaiat", "roupa", "roupas", "vestuar", "vestido", "tecido", "tecidos", "panos", "sapato",
        "calcad", "estilist", "fashion", "bijuter", "malas")),
    "culinaria": ("Culinária e alimentação", (
        "culinar", "cozinh", "comida", "comidas", "receita", "bolo", "bolos", "pastel", "padar", "pao", "paes", "doces",
        "restaurant", "catering", "chef", "gastronom", "salgad", "sumo", "sumos", "alimentac", "alimentos", "refeic",
        "funge", "muamba", "churrasc")),
    "agricultura": ("Agricultura e pecuária", (
        "agricult", "agro", "agrop", "agron", "agroneg", "agricola", "agricolas", "lavoura", "cultivo", "cultivar", "horta", "hortic", "plantac",
        "sement", "pecuar", "gado", "avicult", "galinh", "aves", "piscicult", "=pesca", "=pescas", "pescad", "fazend", "colheit",
        "mandioc", "milho", "fertiliz", "irrigac", "veterinar", "cooperativa agricola", "suinicult", "apicult")),
    "saude": ("Saúde", (
        "saude", "medicin", "=medico", "=medica", "=medicos", "medicament", "enferm", "hospital", "clinic", "farmac", "doenc", "nutric", "nutricion", "psicolog", "fisioter",
        "odont", "dentist", "primeiros socorros", "malaria", "vacin", "sanitar", "bem-estar")),
    "educacao": ("Educação e ensino", (
        "educac", "ensino", "ensinar", "escola", "escolas", "escolar", "professor", "explicac", "explicador", "aula", "aulas",
        "alfabetiz", "bolsa de estudo", "bolsas de estudo", "universid", "pedagog", "docent", "estudantes",
        "manuais escolares", "biblioteca")),
    "direito": ("Direito e justiça", (
        "direito", "juridic", "jurist", "advog", "lei", "leis", "justic", "tribunal", "notari", "cidadania")),
    "financas": ("Finanças e contabilidade", (
        "financ", "contabil", "econom", "banco", "bancos", "bancar", "credito", "microcredit", "poupanc", "investiment",
        "investidor", "fiscal", "impost", "auditor", "orcament", "seguros", "pagamento")),
    "comercio": ("Comércio e vendas", (
        "comerci", "venda", "vendas", "vender", "vendedor", "loja", "lojas", "kitanda", "mercado", "mercados", "revenda",
        "grossista", "retalh", "encomend", "e-commerce", "ecommerce", "importac", "exportac")),
    "marketing": ("Marketing e comunicação", (
        "marketing", "publicid", "redes sociais", "social media", "comunicac", "branding", "jornal", "jornalis", "radio",
        "televis", "influenc", "podcast", "conteudo digital", "criador de conteudo")),
    "design": ("Design e artes", (
        "design", "designer", "grafic", "ilustrac", "desenho", "pintur", "pintor", "artes", "arte", "artesan", "escultur",
        "logotip", "artista")),
    "fotografia": ("Fotografia e vídeo", (
        "fotograf", "video", "videos", "filmag", "cinema", "audiovisual", "camera", "edicao de video", "curta-metragem")),
    "musica": ("Música e dança", (
        "music", "cantor", "cantora", "cantar", "cancao", "cancoes", "=banda", "=bandas", "kuduro", "semba", "kizomba", "danca", "dancar",
        "dancarin", "dj", "batuque", "instrument", "rap", "rapper", "guitarr", "batera", "coral")),
    "desporto": ("Desporto", (
        "desport", "futebol", "basquet", "andebol", "atletism", "ginasio", "fitness", "treino", "treinador", "xadrez",
        "natac", "boxe", "karate", "capoeira", "corrida")),
    "construcao": ("Construção e engenharia civil", (
        "construc", "obra", "obras", "pedreir", "engenharia civil", "arquitet", "canaliz", "carpint", "serralh", "soldad",
        "cimento", "tijol", "imobil", "casas sociais", "pintura de casas", "marcenar")),
    "mecanica": ("Mecânica e automóveis", (
        "mecanic", "automov", "carro", "carros", "=motor", "=motores", "viatura", "viaturas", "oficina", "bate-chapa", "moto",
        "motos", "motorizad", "pneu", "pneus")),
    "transporte": ("Transporte e logística", (
        "transport", "logistic", "entrega", "entregas", "taxi", "taxis", "motorist", "mototaxi", "kupapata", "camiao",
        "frete", "mudanc", "estafet", "delivery", "condutor", "boleia")),
    "ambiente": ("Ambiente e reciclagem", (
        "ambient", "reciclag", "reciclar", "reciclad", "lixo", "residuo", "sustentab", "ecolog", "=clima", "climatic", "mudancas climaticas",
        "florest", "arvore", "arvores", "agua potavel", "saneamento", "plastico", "limpeza")),
    "turismo": ("Turismo e eventos", (
        "turism", "turist", "hotel", "hoteis", "hotelar", "hospedag", "viagens", "evento", "eventos", "casament", "festa",
        "festas", "decorac", "animac", "cerimon")),
    "social": ("Ação social e comunidade", (
        "voluntari", "solidar", "comunidad", "acao social", "ong", "caridad", "doac", "orfan", "idoso", "idosos", "inclusao",
        "deficien", "igualdade", "violencia domestica", "apoio social")),
    "ciencia": ("Ciência e investigação", (
        "cienci", "cientific", "investigac", "pesquis", "laboratori", "quimic", "fisica", "biolog", "matemat", "astronom")),
    "minas": ("Minas e recursos naturais", (
        "miner", "mineracao", "diamant", "geolog", "garimp", "petrol", "petroleo", "gas natural", "ouro")),
    "linguas": ("Línguas e tradução", (
        "lingua", "linguas", "idioma", "idiomas", "ingles", "frances", "tradu", "interpret", "kikongo", "umbundu", "kimbundu",
        "cokwe", "tchokwe")),
    "escrita": ("Escrita e literatura", (
        "livro", "livros", "poesi", "poema", "poemas", "escritor", "escritora", "literat", "leitura", "=conto", "=contos",
        "romance")),
    "jogos": ("Jogos e gaming", (
        "jogo digital", "jogos digitais", "videojogo", "gamer", "gaming", "esports", "playstation", "xbox")),
    "seguranca": ("Segurança", (
        "seguranca privada", "vigilan", "videovigil", "guarda", "alarme", "alarmes")),
}
LABEL = {k: v[0] for k, v in TOPICS.items()}

# Áreas próximas: o que também interessa a quem é de um tema (um eletricista vê construção e mecânica; um programador
# vê design, marketing digital e ciência), sem cair em temas que não têm nada a ver (manicure para um programador).
ADJACENT = {
    "tecnologia": ("eletricidade", "design", "marketing", "ciencia", "jogos", "fotografia"),
    "eletricidade": ("tecnologia", "construcao", "mecanica", "ambiente", "seguranca"),
    "beleza": ("moda", "saude"),
    "moda": ("beleza", "design", "comercio"),
    "culinaria": ("agricultura", "turismo", "comercio"),
    "agricultura": ("ambiente", "culinaria", "comercio", "ciencia"),
    "saude": ("ciencia", "social", "desporto"),
    "educacao": ("ciencia", "linguas", "escrita", "social"),
    "direito": ("financas", "social"),
    "financas": ("comercio", "direito", "tecnologia"),
    "comercio": ("financas", "marketing", "transporte"),
    "marketing": ("design", "comercio", "fotografia", "tecnologia"),
    "design": ("marketing", "fotografia", "moda", "tecnologia"),
    "fotografia": ("design", "marketing", "musica"),
    "musica": ("fotografia", "turismo"),
    "desporto": ("saude", "educacao"),
    "construcao": ("eletricidade", "mecanica", "minas"),
    "mecanica": ("transporte", "eletricidade", "construcao"),
    "transporte": ("mecanica", "comercio"),
    "ambiente": ("agricultura", "ciencia", "social"),
    "turismo": ("culinaria", "musica", "comercio"),
    "social": ("educacao", "saude", "ambiente"),
    "ciencia": ("tecnologia", "educacao", "saude", "ambiente"),
    "minas": ("construcao", "ambiente", "ciencia"),
    "linguas": ("educacao", "escrita"),
    "escrita": ("educacao", "linguas"),
    "jogos": ("tecnologia", "design"),
    "seguranca": ("tecnologia", "eletricidade"),
}


def _compile(roots):
    """Uma expressão por tema: inícios de palavra e, para as raízes curtas ou com «=», a palavra inteira (com «s»)."""
    pref, whole, phrases = [], [], []
    for r in roots:
        if " " in r:
            phrases.append(re.escape(r))
        elif r.startswith("=") or len(r) <= 4:
            whole.append(re.escape(r.lstrip("=")))
        else:
            pref.append(re.escape(r))
    alts = []
    if pref:
        alts.append(r"(?<![a-z0-9])(?:" + "|".join(sorted(pref, key=len, reverse=True)) + r")[a-z0-9-]*")
    if whole:
        alts.append(r"(?<![a-z0-9])(?:" + "|".join(sorted(whole, key=len, reverse=True)) + r")s?(?![a-z0-9])")
    single = re.compile("|".join(alts)) if alts else None
    multi = re.compile(r"(?<![a-z0-9])(?:" + "|".join(phrases) + r")(?![a-z0-9])") if phrases else None
    return single, multi


_RX = {k: _compile(v[1]) for k, v in TOPICS.items()}


def classify(text):
    """{tema: força} para um texto (cada palavra conta 1; cada expressão de várias palavras conta 2)."""
    if not text:
        return {}
    t = " ".join(re.split(r"[^a-z0-9-]+", norm(text)))
    out = {}
    for key, (single, multi) in _RX.items():
        n = len(single.findall(t)) if single else 0
        if multi:
            n += 2 * len(multi.findall(t))
        if n:
            out[key] = n
    return out


def weigh(*parts):
    """Junta vários textos, cada um com o seu peso: weigh((titulo, 3), (resumo, 2), …)."""
    total = {}
    for text, w in parts:
        for k, n in classify(text).items():
            total[k] = total.get(k, 0) + w * min(n, 3)
    return total


def post_topics(p):
    """Temas de uma publicação: os que a IA viu na imagem e no texto pesam mais; as palavras do texto completam."""
    keys = p.keys() if hasattr(p, "keys") else p
    get = lambda k: (p[k] if k in keys else None) or ""
    scores = weigh((get("title"), 3), (get("summary"), 2), (get("looking_for"), 1), (get("description"), 1))
    scores = {k: v for k, v in scores.items() if v >= 2}  # uma só palavra na descrição não chega
    for k in [t for t in get("topics_ai").split(",") if t in TOPICS]:
        scores[k] = scores.get(k, 0) + 5
    return scores


def user_topics(user, liked=None):
    """Temas de um perfil: área/curso e serviço pesam mais; a apresentação e o que costuma gostar ajudam."""
    if not user:
        return {}
    keys = user.keys() if hasattr(user, "keys") else user
    get = lambda k: (user[k] if k in keys else None) or ""
    scores = weigh((get("area"), 3), (get("service"), 3), (get("interest_area"), 2), (get("bio"), 1))
    for t, n in (liked or {}).items():
        scores[t] = scores.get(t, 0) + min(n, 4) * 0.75
    return {k: v for k, v in scores.items() if v >= 2}


def labels(keys):
    return [LABEL[k] for k in keys if k in LABEL]


# ------------------------------------------------------------------ temas guardados de cada perfil
def profile_sig(user):
    """O texto do perfil que dá os temas; quando muda, os temas são refeitos (e a IA volta a ler o perfil)."""
    keys = user.keys() if hasattr(user, "keys") else user
    return "|".join(str((user[k] if k in keys else "") or "").strip() for k in ("area", "service", "interest_area", "bio"))


def near_of(main):
    near = []
    for t in main:
        for n in ADJACENT.get(t, ()):
            if n not in main and n not in near:
                near.append(n)
    return near


def refresh_user(db, user, on_change=None):
    """Garante que users.topics/topics_near correspondem ao perfil atual. Devolve (temas, próximos)."""
    sig = profile_sig(user)
    keys = user.keys()
    if "topics_src" in keys and user["topics_src"] == sig:
        main = [t for t in (user["topics"] or "").split(",") if t in TOPICS]
        near = [t for t in (user["topics_near"] or "").split(",") if t in TOPICS]
        return main, near
    scores = user_topics(user)
    main = [k for k, _ in sorted(scores.items(), key=lambda x: -x[1])][:4]
    near = near_of(main)
    db.execute("UPDATE users SET topics = ?, topics_near = ?, topics_src = ?, topics_ai_at = NULL WHERE id = ?",
               (",".join(main), ",".join(near), sig, user["id"]))
    db.commit()
    if on_change and sig.strip("|"):
        on_change(user["id"])
    return main, near


def refresh_all(db):
    """Ao arrancar: temas de todos os perfis que ainda não os têm ou que mudaram."""
    n = 0
    for u in db.execute("SELECT id, area, service, interest_area, bio, topics, topics_near, topics_src FROM users "
                        "WHERE official = 0").fetchall():
        if u["topics_src"] != profile_sig(u):
            refresh_user(db, u)
            n += 1
    return n
