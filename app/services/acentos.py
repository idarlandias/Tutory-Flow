"""Acentos na TELA para texto que o banco e os seeds guardam sem acento.

Os nomes de disciplina e de assunto ficam gravados sem acento ("Infracoes de
transito") e NAO podem ser renomeados: o progresso de um plano para o outro e
casado pelo nome. Entao o acento entra so na hora de mostrar, pelo filtro
`pt` dos templates:

    {{ assunto.nome|pt }}   ->   Infrações de trânsito

Nada aqui grava no banco nem muda chave, URL ou valor de formulario. O filtro
e para texto que a pessoa LE; nunca para `value=`, `href=` ou nome de campo.

Duas partes:
  - sufixos sem excecao pratica em portugues: -cao/-coes (ação, ações),
    -ao (não, cartão), -oes (questões);
  - um dicionario para o resto. So entra palavra que nao tem outra leitura
    sem acento no texto do app. Ficam de fora, de proposito, as que mudam de
    sentido: "e"/"é", "esta"/"está", "tem"/"têm", "as"/"às", "pode"/"pôde".
"""
from __future__ import annotations

import re

# -cao/-coes com C duro: o C nao vira cedilha.
C_DURO = {"cao", "balcao", "balcoes", "vulcao", "vulcoes"}

PALAVRAS = {
    "agua": "água", "aguas": "águas", "alcool": "álcool", "alem": "além",
    "almoco": "almoço", "amanha": "amanhã", "analise": "análise",
    "analises": "análises", "antivirus": "antivírus", "apos": "após",
    "area": "área", "areas": "áreas", "ate": "até", "atras": "atrás",
    "atraves": "através",
    "basica": "básica", "basicas": "básicas", "basico": "básico",
    "basicos": "básicos", "brasilia": "brasília",
    "cabeca": "cabeça", "calendario": "calendário",
    "caracteristicas": "características", "carater": "caráter",
    "ceara": "ceará", "cicloviaria": "cicloviária",
    "classificatoria": "classificatória", "classificatorio": "classificatório",
    "codigo": "código", "codigos": "códigos", "coerencia": "coerência",
    "combinatoria": "combinatória", "comeca": "começa", "comecam": "começam",
    "comecar": "começar", "comeco": "começo", "comecou": "começou",
    "competencia": "competência", "competencias": "competências",
    "comprobatoria": "comprobatória", "concluida": "concluída",
    "concluidas": "concluídas", "concluido": "concluído",
    "concluidos": "concluídos", "concordancia": "concordância",
    "confianca": "confiança", "consequencia": "consequência",
    "consequencias": "consequências", "contemporanea": "contemporânea",
    "conteudo": "conteúdo", "conteudos": "conteúdos", "crianca": "criança",
    "criancas": "crianças", "criterio": "critério", "criterios": "critérios",
    "cronometro": "cronômetro", "custodia": "custódia",
    "diaria": "diária", "diarias": "diárias", "diario": "diário",
    "diarios": "diários", "dificeis": "difíceis", "dificil": "difícil",
    "disponiveis": "disponíveis", "disponivel": "disponível",
    "duvida": "dúvida", "duvidas": "dúvidas",
    "eletrica": "elétrica", "eletricas": "elétricas",
    "eletronica": "eletrônica", "eletronico": "eletrônico",
    "eliminatoria": "eliminatória", "eliminatorio": "eliminatório",
    "endereco": "endereço", "equivalencia": "equivalência",
    "equivalencias": "equivalências", "esferografica": "esferográfica",
    "esforco": "esforço", "espaco": "espaço", "especie": "espécie",
    "especies": "espécies", "especifica": "específica",
    "especificas": "específicas", "especifico": "específico",
    "especificos": "específicos", "estatistica": "estatística",
    "etica": "ética", "exercicio": "exercício", "exercicios": "exercícios",
    "explicito": "explícito", "explicitos": "explícitos",
    "faceis": "fáceis", "facil": "fácil", "familia": "família",
    "fisica": "física", "fisico": "físico", "forca": "força",
    "formula": "fórmula", "formulas": "fórmulas",
    "funcionario": "funcionário", "funcionarios": "funcionários",
    "genero": "gênero", "generos": "gêneros", "grafico": "gráfico",
    "graficos": "gráficos", "gramatica": "gramática",
    "gravissima": "gravíssima",
    "ha": "há", "hipotese": "hipótese", "hipoteses": "hipóteses",
    "historia": "história", "historico": "histórico", "horario": "horário",
    "horarios": "horários",
    "indice": "índice", "indices": "índices", "informatica": "informática",
    "inicio": "início", "inquerito": "inquérito",
    "introdutorias": "introdutórias",
    "ja": "já", "juridica": "jurídica", "juridico": "jurídico",
    "justica": "justiça",
    "legitima": "legítima", "lingua": "língua", "linguistica": "linguística",
    "logica": "lógica", "logicas": "lógicas", "logico": "lógico",
    "logicos": "lógicos",
    "manha": "manhã", "matematica": "matemática", "matematico": "matemático",
    "materia": "matéria", "materias": "matérias", "matricula": "matrícula",
    "maxima": "máxima", "maximas": "máximas", "maximo": "máximo",
    "media": "média", "medias": "médias", "medica": "médica",
    "medico": "médico", "medio": "médio", "memoria": "memória", "mes": "mês",
    "minima": "mínima", "minimo": "mínimo", "minimos": "mínimos",
    "monetario": "monetário", "municipio": "município",
    "municipios": "municípios",
    "niveis": "níveis", "nivel": "nível", "numerico": "numérico",
    "numericos": "numéricos", "numero": "número", "numeros": "números",
    "obrigatoria": "obrigatória", "obrigatorias": "obrigatórias",
    "obrigatorio": "obrigatório", "obrigatorios": "obrigatórios",
    "organica": "orgânica", "orgao": "órgão", "orgaos": "órgãos",
    "pagina": "página", "paginas": "páginas", "patrimonio": "patrimônio",
    "pedaco": "pedaço", "pedacos": "pedaços", "pelicula": "película",
    "peliculas": "películas", "pendencia": "pendência",
    "pendencias": "pendências", "penitenciario": "penitenciário",
    "pericia": "perícia", "pericias": "perícias", "periodo": "período",
    "periodos": "períodos", "policia": "polícia", "politica": "política",
    "politicas": "políticas", "politico": "político", "politicos": "políticos",
    "portugues": "português", "possivel": "possível", "pratica": "prática",
    "praticas": "práticas", "prevalencia": "prevalência",
    "principio": "princípio", "principios": "princípios",
    "propria": "própria", "proprio": "próprio", "provaveis": "prováveis",
    "provavel": "provável", "provisoria": "provisória",
    "provisorio": "provisório", "proxima": "próxima", "proximas": "próximas",
    "proximo": "próximo", "proximos": "próximos",
    "psicologica": "psicológica", "publica": "pública", "publicas": "públicas",
    "publico": "público", "publicos": "públicos",
    "raca": "raça", "raciocinio": "raciocínio", "rapida": "rápida",
    "rapido": "rápido", "reforcar": "reforçar", "reforco": "reforço",
    "regencia": "regência", "relatorio": "relatório", "rodizio": "rodízio",
    "sabado": "sábado", "salario": "salário", "seguranca": "segurança",
    "semaforica": "semafórica", "semantica": "semântica",
    "semanticos": "semânticos", "sequencia": "sequência",
    "sequencias": "sequências", "servico": "serviço", "servicos": "serviços",
    "silaba": "sílaba", "silabas": "sílabas", "simbolo": "símbolo",
    "simbolos": "símbolos", "sindicancia": "sindicância",
    "sintatica": "sintática", "so": "só", "substancia": "substância",
    "substancias": "substâncias",
    "tambem": "também", "tematica": "temática", "tenis": "tênis",
    "termino": "término", "tipico": "típico", "titulo": "título",
    "titulos": "títulos", "toxicologico": "toxicológico", "trafego": "tráfego",
    "transito": "trânsito", "transmitancia": "transmitância", "tras": "trás",
    "tres": "três",
    "ultima": "última", "ultimas": "últimas", "ultimo": "último",
    "ultimos": "últimos", "unica": "única", "unico": "único", "uteis": "úteis",
    "util": "útil",
    "veiculo": "veículo", "veiculos": "veículos",
    "videoconferencia": "videoconferência", "virus": "vírus",
    "vocabulos": "vocábulos", "voce": "você", "voces": "vocês",
}

# Crase e verbo que o dicionario nao resolve sozinho: so frases que existem
# nos nomes dos seeds, escritas por inteiro.
FRASES = (
    ("comum as ", "comum às "),
)

PALAVRA = re.compile(r"[A-Za-zÀ-ÿ]+")
# Pedaco que e endereco, e nao texto: fica como esta.
ENDERECO = re.compile(r"://|www\.|@|\.(?:com|br|org|gov|pdf|htm)\b", re.IGNORECASE)


def _palavra(minuscula: str) -> str:
    if minuscula in PALAVRAS:
        return PALAVRAS[minuscula]
    if len(minuscula) < 3:
        return minuscula
    duro = minuscula in C_DURO
    if minuscula.endswith("coes") and not duro:
        return minuscula[:-4] + "ções"
    if minuscula.endswith("cao") and not duro:
        return minuscula[:-3] + "ção"
    if minuscula.endswith("oes"):
        return minuscula[:-3] + "ões"
    if minuscula.endswith("ao"):
        return minuscula[:-2] + "ão"
    return minuscula


def _troca(achado: re.Match) -> str:
    original = achado.group(0)
    if not original.isascii():
        return original  # ja tem acento: quem escreveu sabia o que queria
    nova = _palavra(original.lower())
    if nova == original.lower():
        return original
    if original.isupper() and len(original) > 1:
        return nova.upper()
    if original[0].isupper():
        return nova[0].upper() + nova[1:]
    return nova


def acentuar(texto) -> str:
    """Devolve `texto` com os acentos de tela. Aceita None (vira "")."""
    if texto is None:
        return ""
    texto = str(texto)
    pedacos = re.split(r"(\s+)", texto)
    pronto = "".join(
        pedaco if not pedaco.strip() or ENDERECO.search(pedaco) else PALAVRA.sub(_troca, pedaco)
        for pedaco in pedacos
    )
    for sem, com in FRASES:
        pronto = pronto.replace(sem, com)
    return pronto
