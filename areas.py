"""Áreas (cursos e profissões): escolher da lista ou escrever a sua, sem duplicados por acentos ou maiúsculas."""
import re
import unicodedata

from constants import AREA_GROUP_OF, AREAS


def key(text):
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text).strip().lower()


_INDEX = {key(a): a for a in AREAS}


def match_area(text):
    """Devolve o nome da lista quando coincide (Electricista = electricista = ELECTRICISTA); senão, o texto limpo."""
    text = re.sub(r"\s+", " ", (text or "")).strip()[:80]
    if not text:
        return ""
    found = _INDEX.get(key(text))
    if found:
        return found
    return text[0].upper() + text[1:]


def group_of(area):
    return AREA_GROUP_OF.get(area or "", "Outras áreas")


def clean_place(text):
    """Município escrito à mão: espaços arrumados e iniciais maiúsculas (ex.: «cacuso» → «Cacuso»)."""
    text = re.sub(r"\s+", " ", (text or "")).strip()[:80]
    small = {"de", "do", "da", "dos", "das", "e"}
    return " ".join(w if (i and w.lower() in small) else w[:1].upper() + w[1:] for i, w in enumerate(text.split(" ")))


def name_from_email(email):
    """Nome provisório até a pessoa escrever o seu (ana.kiluange@… → Ana Kiluange)."""
    local = (email or "").split("@")[0]
    parts = [p for p in re.split(r"[._\-+0-9]+", local) if len(p) > 1]
    name = " ".join(p.capitalize() for p in parts[:3])
    return name if len(name) >= 3 else "Novo membro"


# Para contas antigas (criadas antes de se escolher a área no registo): descobrir o curso ou a profissão a partir do que
# a pessoa escreveu em «Área de interesse» e na apresentação. A ordem conta: o mais específico vem primeiro.
_RULES = [
    (r"engenh\w* (?:de |em )?informat|engenharia de software", "Engenharia Informática"),
    (r"engenh\w* (?:de |em )?(?:electr|eletr)", "Engenharia Electrotécnica"),
    (r"engenh\w* (?:de |em )?mecan", "Engenharia Mecânica"),
    (r"engenh\w* (?:de |em )?minas|engenh\w* de minas", "Engenharia de Minas"),
    (r"petrol", "Engenharia de Petróleos"),
    (r"engenh\w* (?:de |em )?quimic|quimica industrial", "Engenharia Química"),
    (r"agronom", "Engenharia Agronómica"),
    (r"engenh\w* (?:do |de )?ambient", "Engenharia do Ambiente"),
    (r"construc\w* civil|engenh\w* civil|\bcivil\b", "Engenharia Civil"),
    (r"arquitect|arquitet", "Arquitectura"),
    (r"programa|desenvolvedor|developer|software|\bweb\b|\bapps?\b|aplicativ", "Programação e desenvolvimento"),
    (r"redes|telecom", "Redes e telecomunicações"),
    (r"ciencia de dados|data science|analise de dados|\bdados\b", "Ciência de dados"),
    (r"informatic|tecnologias? de informac|\btic\b|computador", "Suporte informático"),
    (r"design", "Design gráfico"),
    (r"marketing|redes sociais", "Marketing digital"),
    (r"fotograf|videograf|filmag|\bvideo", "Fotografia e vídeo"),
    (r"electricist|eletricist|electricidade|eletricidade", "Electricista"),
    (r"canaliz", "Canalizador"), (r"pedreir", "Pedreiro"), (r"carpint|marcenar", "Carpinteiro"),
    (r"serralh", "Serralheiro"), (r"soldad|soldadur", "Soldador"),
    (r"frio|climatiz|ar condicionado", "Técnico de frio e climatização"),
    (r"electronic|eletronic", "Técnico de electrónica"),
    (r"mecanic", "Mecânico auto"), (r"minas|mineir|diamant", "Técnico de minas"), (r"topograf", "Topógrafo"),
    (r"medicina dentaria|dentist|estomatolog", "Medicina dentária"),
    (r"medicin|\bmedic[oa]\b", "Medicina"), (r"enferm", "Enfermagem"), (r"analises clinicas|laborat", "Análises clínicas"),
    (r"farmac", "Farmácia"), (r"psicolog", "Psicologia"), (r"fisioterap", "Fisioterapia"), (r"nutri", "Nutrição"),
    (r"contab|financ", "Contabilidade e finanças"), (r"econom", "Economia"), (r"recursos humanos", "Recursos humanos"),
    (r"secretari", "Secretariado e administração"), (r"logistic", "Logística"),
    (r"gestao|administrac\w* de empresas|empreendedor|negocio", "Gestão de empresas"),
    (r"comerci|vendas|vendedor", "Comércio e vendas"), (r"direito|advog|jurist", "Direito"),
    (r"ciencias da educac|pedagog", "Ciências da educação"), (r"professor|ensino|explicac|explicador", "Ensino e explicações"),
    (r"servico social|assistente social", "Serviço social"), (r"sociolog", "Sociologia"),
    (r"traduc|tradutor|linguas|idiomas", "Línguas e tradução"), (r"jornal|comunicacao social", "Jornalismo e comunicação"),
    (r"relacoes publicas", "Relações públicas"),
    (r"catering|restaura", "Catering e restauração"), (r"cozinh|culinar|chef\b|pastel", "Cozinha e pastelaria"),
    (r"transporte de mercador|camiao|frete", "Transporte de mercadorias"), (r"taxi|transporte", "Transporte de pessoas"),
    (r"motorista", "Motorista"), (r"grafica|impress", "Gráfica e impressão"), (r"limpeza", "Limpeza"),
    (r"seguranca", "Segurança privada"), (r"evento|decorac", "Eventos e decoração"),
    (r"\bmoda\b|costur|alfaiat|estilist", "Moda e costura"), (r"cabeleir|estetic|barbear|maquilh", "Cabeleireiro e estética"),
    (r"hotel|turism", "Hotelaria e turismo"),
    (r"pecuar|criacao de gado|avicult", "Agropecuária"), (r"agricult|agro\b|lavoura|horta", "Agricultura"),
    (r"pesca", "Pescas"), (r"veterin", "Veterinária"), (r"geolog", "Geologia"), (r"ambient", "Ambiente"),
    (r"musica|music|cantor|cantora|\bdj\b", "Música"), (r"artes plasticas|pintur|pintor|escultur", "Artes plásticas"),
    (r"danca|dancar|bailarin", "Dança"), (r"teatro|cinema|actor|atriz|ator\b", "Teatro e cinema"),
    (r"artesan", "Artesanato"), (r"desport|futebol|basquet|atleta", "Desporto"),
]
_RULES = [(re.compile(rx), area) for rx, area in _RULES]


def infer_area(interest="", bio=""):
    """Curso ou profissão mais provável. Primeiro o que a pessoa escreveu como área; depois a apresentação.
    Se a área escrita não corresponder à lista, fica como a pessoa a escreveu (ex.: «Apicultura»)."""
    for text in (interest, bio):
        k = key(text)
        if not k:
            continue
        exact = _INDEX.get(k)
        if exact:
            return exact
        for rx, area in _RULES:
            if rx.search(k):
                return area
    first = re.split(r"[,;/]| e ", (interest or "").strip())[0].strip(" .")
    return match_area(first) if len(first) >= 3 else None
