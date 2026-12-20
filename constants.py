"""Listas fixas usadas em formulários, filtros e validação."""

# As 7 Expos da EXPO JOVEM ONLINE — Mercado Digital de Ideias, Iniciativas e Oportunidades
EXPOS = {
    "empreendedorismo": {
        "name": "Expo Empreendedorismo", "short": "Empreendedorismo",
        "desc": "Negócios, startups, produtos e serviços.",
        "subtypes": {"negocio": "Negócio", "startup": "Startup", "produto": "Produto", "servico": "Serviço"},
    },
    "academia": {
        "name": "Expo Academia", "short": "Academia",
        "desc": "Universidades, estudantes, trabalhos de fim de curso e projectos académicos.",
        "subtypes": {"tfc": "Trabalho de fim de curso", "projeto_academico": "Projecto académico",
                     "universidade": "Iniciativa universitária"},
    },
    "ciencia": {
        "name": "Expo Ciência e Investigação", "short": "Ciência",
        "desc": "Descobertas, pesquisas e soluções científicas.",
        "subtypes": {"pesquisa": "Pesquisa", "descoberta": "Descoberta", "solucao_cientifica": "Solução científica"},
    },
    "tecnologia": {
        "name": "Expo Tecnologia e Inovação", "short": "Tecnologia",
        "desc": "Soluções digitais, aplicações e novas tecnologias.",
        "subtypes": {"solucao_digital": "Solução digital", "aplicacao": "Aplicação", "nova_tecnologia": "Nova tecnologia"},
    },
    "talentos": {
        "name": "Expo Talentos", "short": "Talentos",
        "desc": "Criatividade, cultura, arte e competências profissionais.",
        "subtypes": {"arte": "Arte", "cultura": "Cultura", "criatividade": "Criatividade",
                     "competencias": "Competências profissionais"},
    },
    "oportunidades": {
        "name": "Expo Oportunidades", "short": "Oportunidades",
        "desc": "Estágios, emprego, bolsas, concursos e financiamento.",
        "subtypes": {"estagio": "Estágio", "emprego": "Emprego", "bolsa": "Bolsa", "concurso": "Concurso",
                     "financiamento": "Financiamento"},
    },
    "comunidades": {
        "name": "Expo Comunidades", "short": "Comunidades",
        "desc": "Iniciativas locais, projectos comunitários e negócios com potencial de expansão.",
        "subtypes": {"iniciativa_local": "Iniciativa local", "projeto_comunitario": "Projecto comunitário",
                     "negocio_expansao": "Negócio em expansão"},
    },
}

# Compatibilidade: muitos templates usam CATEGORIES (slug -> nome curto da Expo)
CATEGORIES = {k: v["short"] for k, v in EXPOS.items()}
EXPO_NAMES = {k: v["name"] for k, v in EXPOS.items()}
SUBTYPES = {k: label for v in EXPOS.values() for k, label in v["subtypes"].items()}
OPPORTUNITY = "oportunidades"

# Categorias da primeira versão -> (expo, subtipo)
LEGACY_CATEGORIES = {
    "startup": ("empreendedorismo", "startup"),
    "academico": ("academia", "projeto_academico"),
    "ambiente": ("comunidades", "projeto_comunitario"),
    "conteudos": ("talentos", "criatividade"),
    "cultura": ("talentos", "cultura"),
}

PHASES = {
    "ideia": "Ideia",
    "prototipo": "Protótipo",
    "a_funcionar": "Já a funcionar",
}
PHASE_LABELS = {**PHASES, "aberta": "Candidaturas abertas"}

LOOKING_FOR = {
    "investimento": "Investimento",
    "mentoria": "Mentoria",
    "parceiros": "Parceiros",
    "stand": "Espaço na feira",
    "clientes": "Primeiros clientes",
}

PROVINCES = [
    "Bengo", "Benguela", "Bié", "Cabinda", "Cuando", "Cubango", "Cuanza Norte",
    "Cuanza Sul", "Cunene", "Huambo", "Huíla", "Icolo e Bengo", "Luanda",
    "Lunda Norte", "Lunda Sul", "Malanje", "Moxico", "Moxico Leste", "Namibe",
    "Uíge", "Zaire",
]

OCCUPATIONS = {
    "empreendedor": "Empreendedor/a",
    "trabalhador": "Trabalhador/a",
    "estudante": "Estudante",
    "investigador": "Investigador/a",
    "criador": "Criador/a de conteúdos",
    "outra": "Outra",
}

INSTITUTION_TYPES = {
    "universidade": "Universidade",
    "centro_formacao": "Centro de formação",
    "incubadora": "Incubadora / aceleradora",
    "associacao": "Associação",
    "ong": "ONG",
    "empresa": "Empresa formadora",
}

ROLE_LABELS = {
    "jovem": "Jovem",
    "instituicao": "Organização parceira",
    "investidor": "Investidor / Empresa",
    "admin": "Administração",
}

STATUS_LABELS = {
    "rascunho": "Rascunho",
    "em_revisao": "Em revisão",
    "aprovado": "Publicado",
    "rejeitado": "Rejeitado",
    "arquivado": "Arquivado",
    "pendente_email": "Email por confirmar",
    "pendente_encarregado": "À espera do encarregado",
    "pendente_aprovacao": "À espera de aprovação",
    "ativa": "Ativa",
    "suspensa": "Suspensa",
    "eliminada": "Eliminada",
    "pendente": "Pendente",
    "aceite": "Aceite",
    "recusado": "Recusado",
}

ALLOWED_IMAGE_EXT = {"jpg", "jpeg", "png", "webp"}
ALLOWED_PDF_EXT = {"pdf"}
MAX_IMAGES = 10  # fotos e vídeos por publicação
MAX_VIDEOS = 2
ALLOWED_VIDEO_EXT = {"mp4", "mov", "m4v", "webm"}
ALLOWED_AUDIO_EXT = {"m4a", "webm", "ogg"}  # mensagens de voz gravadas no navegador


# Motivos para denunciar uma publicação
POST_REPORT_REASONS = {
    "burla": "Burla ou oferta falsa",
    "ofensivo": "Conteúdo ofensivo ou discriminatório",
    "spam": "Spam ou publicidade enganosa",
    "copia": "Copia o trabalho de outra pessoa",
    "outro": "Outro motivo",
}
