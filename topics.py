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
        "ambient", "reciclag", "reciclar", "reciclad", "lixo", "residuo", "sustentab", "ecolog", "clima", "climatic",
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

# para cada tema: as palavras soltas (início de palavra) e as expressões (várias palavras, procuradas no texto todo)
_ROOTS = {k: tuple(r for r in v[1] if " " not in r) for k, v in TOPICS.items()}
# «=palavra»: só a palavra inteira (ou com «s»), para «banda» não apanhar «bandeira» nem «motor» apanhar «motorista»
_PHRASES = {k: tuple(r for r in v[1] if " " in r) for k, v in TOPICS.items()}


def _words(text):
    return [w for w in re.split(r"[^a-z0-9-]+", norm(text or "")) if w]


def classify(text):
    """{tema: quantas vezes aparece} para um texto."""
    if not text:
        return {}
    words = _words(text)
    flat = " " + " ".join(words) + " "
    out = {}
    for key, roots in _ROOTS.items():
        n = 0
        for w in words:
            for r in roots:
                # raiz curta (até 4 letras, como «app», «moda», «pao») ou marcada com «=» só vale como palavra inteira
                whole = r.startswith("=") or len(r) <= 4
                rr = r.lstrip("=")
                if (w == rr or w == rr + "s") if whole else w.startswith(rr):
                    n += 1
                    break
        for ph in _PHRASES[key]:
            if " " + ph in flat:
                n += 2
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
