"""Converte o pacote da pagina de estudos em arquivos de app/conteudo.

    .venv/Scripts/python scripts/importar_pacote.py caminho/para/conteudo.json

O pacote (`conteudo.json`, 58 assuntos) NAO fica no repositorio: traz links
do Drive do usuario. So os arquivos gerados entram, um por assunto do pacote,
com a chave `pacote-<id>` e `origem: pacote`.

O que a conversao faz, e por que:

  - um assunto do pacote costuma cobrir varios do edital. O mapa `ASSUNTOS`
    diz quais: o primeiro vira `assunto`, os outros `tambem`. Os nomes sao os
    dos seeds, letra por letra; tests/test_conteudo.py confere.
  - o pacote cita a fonte e comenta, mas nao traz a citacao literal. Nada de
    `trecho` e inventado: o arquivo sai com `aviso` dizendo isso.
  - as alternativas sao reordenadas para o gabarito se espalhar pelas letras
    (no pacote ele vem como foi escrito). O app embaralha de novo a cada prova.
  - HTML simples do pacote (<b>, <br>, <mark>, <sup>...) vira texto. No enunciado e nas
    alternativas a quebra de linha e o destaque ficam ("\n" e `**...**`): "o termo
    destacado" e os itens I, II e III dependem deles.
  - `comentario_alternativas`, `conferido` e `motivo_a_conferir` (pacote de Itaitinga de
    28/12/2026) acompanham a questao; os comentarios seguem a troca de lugar das
    alternativas.
  - `aulas_estrategia` (links do Drive) fica de fora.

Os simulados completos do pacote (campo `simulados`) viram app/simulados/<id>.yaml,
um por prova. Neles a conversao e outra, porque prova tem ordem fixa:

  - as alternativas NAO sao reordenadas e o gabarito fica na letra do pacote;
  - a quebra de linha (<br>) e o destaque (<b>) sao mantidos, como "\n" e
    `**...**`: enunciado com itens I, II, III e "o termo destacado" dependem deles;
  - a materia de cada questao passa a ser a da regra de aprovacao da prova
    (`MATERIA_NA_REGRA`); a original fica em `area`;
  - `conferido: false` acompanha a questao e vira selo no gabarito.

Rodar de novo sobrescreve os arquivos `pacote-*.yaml` e os de app/simulados.
Os ids de questao e de cartao sao os do pacote (`q01`, `c01`...), entao o
progresso do usuario sobrevive a uma segunda importacao.
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "app" / "conteudo"
DESTINO_SIMULADOS = RAIZ / "app" / "simulados"
LETRAS = "ABCDE"

AVISO = (
    "Conteúdo importado da página de estudos em {data}. As questões passaram por segunda "
    "leitura e citam a fonte, mas não trazem a citação literal conferida contra o texto "
    "oficial. Na dúvida, vale o texto da lei."
)

AVISO_SIMULADO = (
    "Simulado importado da página de estudos em {data}. As questões citam a fonte e trazem "
    "comentário, mas não a citação literal conferida contra o texto oficial. Na dúvida, vale "
    "o texto da lei."
)

# Quando a regra de aprovacao da prova junta materias, cada questao precisa
# dizer em qual grupo da regra ela conta. Jaguaribe (edital 002/2026) so tem
# dois grupos; Itaitinga usa na regra os mesmos nomes das questoes.
MATERIA_NA_REGRA: dict[str, dict[str, str]] = {
    "sim-j": {
        "Português": "Conhecimentos gerais",
        "Matemática e lógica": "Conhecimentos gerais",
        "Informática": "Conhecimentos gerais",
        "Direito": "Conhecimentos gerais",
        "Específicos": "Conhecimentos específicos",
    },
}

ROTULO = {
    "CTB, a letra da lei": "CTB",
    "CTB": "CTB",
    "Português": "Português",
    "Lógica e matemática": "Lógica",
    "Matemática": "Lógica",
    "Informática": "Informática",
    "Resoluções do Contran": "Resoluções do Contran",
    "Manuais de sinalização": "Manuais de sinalização",
    "Guarda municipal": "Guarda municipal",
    "Direito comum aos dois cargos": "Direito",
    "Direito administrativo": "Direito",
    "Itaitinga": "Itaitinga",
}
# "Fecham o programa" junta direito e guarda: o id diz de qual e
ROTULO_POR_ID = {"di": "Direito", "gu": "Guarda municipal"}

# id do pacote -> assuntos dos seeds que ele cobre (o primeiro e o principal)
ASSUNTOS: dict[str, list[str]] = {
    "normas": ["Normas gerais de circulacao e conduta (art. 26-67)"],
    "infracoes": [
        "Infracoes de transito: classificacao (art. 161-255)",
        "Penalidades (art. 256-268)",
        "Medidas administrativas e processo de autuacao (art. 269-290)",
    ],
    "habilitacao": ["Habilitacao: categorias, CNH e processo (art. 140-160)"],
    "sinalizacao": ["Sinalizacao de transito e ordem de prevalencia (art. 80-90)"],
    "crimes": ["Crimes de transito (art. 291-312)"],
    "snt": ["Disposicoes preliminares e Sistema Nacional de Transito (art. 1-25)"],
    "anexo1": ["CTB Anexo I - Conceitos e definicoes"],
    "res1": [
        "Res. CONTRAN 1031/2026 - Alcoolemia e substancias psicoativas",
        "Res. CONTRAN 798/2020 - Fiscalizacao de velocidade",
        "Res. CONTRAN 940/2022 - Capacete de seguranca",
        "Res. CONTRAN 819/2021 - Transporte de criancas menores de 10 anos",
        "Res. CONTRAN 798 e 810/2020 (810 exceto art. 14) e 819/2021",
        "Res. CONTRAN 1020/2025, 1025/2026 e 1031/2026 (novas no edital)",
    ],
    "res2": [
        "Res. CONTRAN 969/2022 - Placas de identificacao de veiculos",
        "Res. CONTRAN 911/2022 - Veiculos novos antes do registro",
        "Res. CONTRAN 965/2022 - Areas de estacionamento",
        "Res. CONTRAN 1020/2025 - Formacao de condutores",
        "Res. CONTRAN 926, 940, 948, 951, 965 e 969/2022",
    ],
    "res3": [
        "Res. CONTRAN 985/2022 - Manual de Fiscalizacao (parte geral, sem fichas)",
        "Res. CONTRAN 993/2023 - Equipamentos obrigatorios",
        "Res. CONTRAN 960/2022 - Vidros: transmitancia luminosa e peliculas",
        "Res. CONTRAN 996/2023 - Ciclomotores, bicicletas eletricas e autopropelidos",
    ],
    "res4": [
        "Res. CONTRAN 916/2022 - Modificacoes em veiculos",
        "Res. CONTRAN 955/2022 - Carga nas partes externas do veiculo",
        "Res. CONTRAN 968/2022 - Identificacao de veiculos (VIN e vidros)",
    ],
    "pt1": [
        "Compreensao e interpretacao de textos",
        "Semantica: sentido dos vocabulos e campos semanticos",
    ],
    "pt2": ["Ortografia, acentuacao e emprego da crase", "Pontuacao"],
    "pt3": ["Concordancia nominal e verbal", "Regencia de nomes e verbos e transitividade"],
    "pt4": [
        "Classes de palavras e flexao verbal e nominal",
        "Vozes verbais: ativa e passiva",
        "Emprego de tempos e modos dos verbos",
    ],
    "pt5": ["Colocacao pronominal"],
    "gu1": ["Lei 13.022/2014 - Estatuto Geral das Guardas Municipais"],
    "gu2": ["Seguranca Publica: art. 144 e EC 104/2019"],
    "gu3": ["Crimes contra a pessoa (art. 121 ao 154)", "Crimes contra o patrimonio (art. 155 ao 183)"],
    "gu4": [
        "Lei 11.340/2006 - Lei Maria da Penha",
        "Lei 8.069/1990 - Estatuto da Crianca e do Adolescente",
    ],
    "gu5": [
        "Lei 13.869/2019 - Lei de Abuso de Autoridade",
        "Lei 10.826/2003 - Estatuto do Desarmamento",
        "Lei 11.343/2006 - Lei de Drogas",
    ],
    "gu6": [
        "Lei 9.605/1998 - Crimes contra o meio ambiente",
        "Lei 7.716/1989 - Crimes de preconceito de raca ou de cor",
    ],
    "di1": [
        "Direito Administrativo: conceito, fontes e principios",
        "Ato administrativo: conceito, requisitos, atributos e especies",
        "Poderes administrativos (com foco no poder de policia)",
        "Servidores publicos: regimes, cargo, emprego e funcao publica",
    ],
    "di2": [
        "Direitos e garantias fundamentais (art. 5)",
        "Organizacao politico-administrativa e Municipios (art. 18-31)",
        "Administracao Publica na CF/88 (art. 37 ao 41)",
    ],
    "di3": ["Crimes contra a Administracao Publica (art. 312 ao 337-A)"],
    "di4": [
        "Inquerito policial (CPP art. 4 ao 23)",
        "Acao penal: especies",
        "Prisao, medidas cautelares e flagrante (CPP art. 282 ao 310)",
    ],
    "it1": [
        "Historia, emancipacao e fundacao de Itaitinga",
        "Geografia, municipios vizinhos e economia de Itaitinga",
        "Administracao municipal e datas comemorativas de Itaitinga",
    ],
    "it2": ["Lei Organica do Municipio de Itaitinga"],
    "it3": ["Lei Organica do Municipio de Itaitinga"],
    "it4": ["Estatuto dos Servidores de Itaitinga (Lei 386/2010)"],
    "it5": ["Estatuto dos Servidores de Itaitinga (Lei 386/2010)"],
    "it6": ["Estatuto dos Servidores de Itaitinga (Lei 386/2010)"],
    "it7": ["Estatuto dos Servidores de Itaitinga (Lei 386/2010)"],
    "it8": ["Lei Organica do Municipio de Itaitinga"],
    "it9": ["Administracao municipal e datas comemorativas de Itaitinga"],
    "it10": [
        "Geografia, municipios vizinhos e economia de Itaitinga",
        "Historia, emancipacao e fundacao de Itaitinga",
    ],
    "lo1": ["Raciocinio logico e nocoes de logica"],
    "lo2": ["Raciocinio logico e nocoes de logica", "Sequencias, padroes e progressoes (PA e PG)"],
    "lo3": ["Regra de tres simples e porcentagem", "Conjuntos numericos e operacoes fundamentais"],
    "lo4": ["Equacoes e sistemas do 1 e 2 graus", "Sequencias, padroes e progressoes (PA e PG)"],
    "lo5": [
        "Contagem: principios, arranjos, combinacoes e permutacoes",
        "Nocoes de probabilidade",
    ],
    "lo6": ["Geometria basica", "Sistema monetario brasileiro e sistema de medidas"],
    "in1": [
        "Arquitetura de computadores e fundamentos de hardware",
        "Arquivos, pastas, backup e recuperacao contra desastres",
    ],
    "in2": ["Sistemas operacionais: Windows 11 e Ubuntu Linux"],
    "in3": [
        "Aplicativos de escritorio: Microsoft Office e Google Workspace",
        "LibreOffice: Writer, Calc e Impress",
    ],
    "in4": [
        "LibreOffice: Writer, Calc e Impress",
        "Aplicativos de escritorio: Microsoft Office e Google Workspace",
    ],
    "in5": [
        "Redes de computadores, Internet e Intranet",
        "Navegadores, correio eletronico e mensageria",
        "Computacao em nuvem: IaaS, PaaS e SaaS",
    ],
    "in6": [
        "Seguranca da informacao: malware, antivirus e firewall",
        "Protecao de dados pessoais e de documentos",
    ],
    "di5": [
        "Tipicidade, ilicitude, culpabilidade e punibilidade",
        "Infracao penal: elementos, especies e sujeitos",
        "Erro de tipo, erro de proibicao e imputabilidade penal",
        "Concurso de pessoas",
        "Dos crimes: teoria do crime (CP art. 13 ao 25)",
    ],
    "di6": [
        "Prova: disposicoes gerais (CPP art. 155 ao 157)",
        "Prova: corpo de delito, cadeia de custodia e pericias (CPP art. 158-184)",
        "Busca e apreensao (CPP art. 240 ao 250)",
    ],
    "di7": ["Etica profissional, postura e respeito a diversidade"],
    "gu7": [
        "Crimes contra a dignidade sexual (art. 213 ao 218-C)",
        "Crimes contra a fe publica (art. 289 ao 311)",
    ],
    "gu8": [
        "Direitos Humanos: conceito, caracteristicas, categorias e geracoes",
        "Principios fundamentais (art. 1 ao 4)",
        "Direitos sociais (art. 6 ao 11)",
        "Nacionalidade e direitos politicos (art. 12 ao 16)",
        "Politica urbana (art. 182 e 183)",
        "Familia, crianca, adolescente, jovem e idoso (art. 226 ao 230)",
    ],
    "ja1": ["Licitacoes e contratos administrativos"],
    "ja2": [
        "Improbidade administrativa",
        "Servicos publicos e orgaos publicos",
        "Processo administrativo",
    ],
    "jr1": [
        "Res. CONTRAN 882/2021 e 906, 912 e 918/2022",
        "Res. CONTRAN 882/2021 e 906, 911, 912 e 918/2022",
        "Res. CONTRAN 810/2020 (exceto art. 14)",
        "Res. CONTRAN 1025/2026",
    ],
    "jr2": [
        "Res. CONTRAN 24, 26 e 36/1998 e 110/2000",
        "Res. CONTRAN 508/2014 e 738/2018",
        "Res. CONTRAN 926, 948 e 951/2022",
    ],
    "jm1": ["MBST I - Sinalizacao vertical de regulamentacao", "MBST IV - Sinalizacao horizontal"],
    "jm2": ["MBST V - Sinalizacao semaforica", "MBST VIII - Sinalizacao cicloviaria"],
    "jc1": [
        "Veiculos: classificacao, seguranca e equipamentos obrigatorios (art. 96-119)",
        "Conducao de veiculos por motoristas profissionais (art. 67-A a 67-E)",
        "Pedestres e conducao de veiculos nao motorizados (art. 68-71)",
        "Do cidadao e da educacao para o transito (art. 72-79)",
        "Engenharia de trafego, operacao, fiscalizacao e policiamento (art. 91-95)",
        "Registro, licenciamento e conducao de escolares (art. 120-139)",
    ],
    "jp1": ["Termos da oracao, coordenacao e subordinacao"],
    "jp2": [
        "Tipos e generos textuais",
        "Figuras de linguagem e reescrita de frases",
        "Variedade linguistica e adequacao comunicativa",
    ],
    "jx1": ["Conjuntos numericos e operacoes fundamentais", "Fundamentos de estatistica"],
    "ji1": [
        "Aplicativos de escritorio: Microsoft Office e Google Workspace",
        "Computacao em nuvem: IaaS, PaaS e SaaS",
    ],
}

_SOBRE = str.maketrans("0123456789+-n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ")
_SUB = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
_REFERENCIA_NO_FIM = re.compile(r"\s*\[([^\[\]]+)\]\s*$")


def limpar(texto: str) -> str:
    """HTML simples do pacote -> texto de uma linha."""
    texto = re.sub(r"<sup>(.*?)</sup>", lambda m: m.group(1).translate(_SOBRE), texto, flags=re.S)
    texto = re.sub(r"<sub>(.*?)</sub>", lambda m: m.group(1).translate(_SUB), texto, flags=re.S)
    texto = re.sub(r"<br\s*/?>", " ", texto)
    texto = re.sub(r"</?(b|i|mark|strong|em|u)>", "", texto)
    if re.search(r"<\w", texto):
        raise ValueError(f"HTML que a conversao nao conhece: {texto[:120]!r}")
    return " ".join(html.unescape(texto).split())


def _ponto(item: str) -> dict:
    """"Circula-se pela direita. [art. 29, I]" -> texto + base."""
    texto = limpar(item)
    achado = _REFERENCIA_NO_FIM.search(texto)
    if achado and texto[: achado.start()].strip():
        return {"texto": texto[: achado.start()].strip(), "base": achado.group(1).strip()}
    return {"texto": texto}


def _resumo(assunto: dict) -> list[dict]:
    secoes = []
    if assunto.get("como_a_banca_cobra"):
        secoes.append(
            {"titulo": "Como a banca cobra", "pontos": [_ponto(assunto["como_a_banca_cobra"])]}
        )
    for sec in assunto.get("resumo") or []:
        secoes.append({"titulo": limpar(sec["titulo"]), "pontos": [_ponto(i) for i in sec["itens"]]})
    for tabela in assunto.get("tabelas") or []:
        colunas = [limpar(c) for c in tabela["colunas"]]
        pontos = []
        for linha in tabela["linhas"]:
            celulas = [limpar(str(c)) for c in linha]
            resto = "; ".join(f"{col}: {val}" for col, val in zip(colunas[1:], celulas[1:]) if val)
            pontos.append({"texto": f"{celulas[0]} — {resto}" if resto else celulas[0]})
        if tabela.get("nota"):
            pontos.append(_ponto(tabela["nota"]))
        secoes.append({"titulo": limpar(tabela["titulo"]), "pontos": pontos})
    if assunto.get("trocas_para_vigiar"):
        secoes.append(
            {"titulo": "Trocas para vigiar", "pontos": [_ponto(t) for t in assunto["trocas_para_vigiar"]]}
        )
    return secoes


def _numero(ident: str) -> str:
    """"normas-q7" -> "q07". Letra e numero sao os do pacote (q = questao,
    c = cartao novo, d = cartao do baralho do usuario): nao mudam entre
    importacoes."""
    n = re.search(r"-([a-z])(\d+)$", ident)
    if not n:
        raise ValueError(f"id fora do padrao: {ident!r}")
    return f"{n.group(1)}{int(n.group(2)):02d}"


def _comentarios(q: dict, letras: str) -> list[str]:
    """Um comentario por alternativa, na ordem das letras; vazio se nao houver."""
    brutos = q.get("comentario_alternativas") or []
    if brutos and [c["letra"] for c in brutos] != list(letras):
        raise ValueError(f"{q.get('id')}: comentarios fora de ordem")
    return [limpar(c["texto"]) for c in brutos]


def _questoes(assunto: dict) -> tuple[list[dict], dict[str, str]]:
    textos: dict[str, str] = {}
    saida = []
    for i, q in enumerate(assunto["questoes"]):
        alternativas = [em_linhas(a["texto"]) for a in q["alternativas"]]
        letras = LETRAS[: len(alternativas)]
        if [a["letra"] for a in q["alternativas"]] != list(letras):
            raise ValueError(f"{q['id']}: letras fora de ordem")
        # espalha o gabarito: a certa troca de lugar com a da letra da vez
        de, para = letras.index(q["gabarito"]), i % len(letras)
        alternativas[de], alternativas[para] = alternativas[para], alternativas[de]
        comentarios = _comentarios(q, letras)
        if comentarios:
            comentarios[de], comentarios[para] = comentarios[para], comentarios[de]
        nova = {"id": _numero(q["id"])}
        if q.get("texto_base"):
            apoio = limpar(q["texto_base"])
            chave = next((k for k, v in textos.items() if v == apoio), f"t{len(textos) + 1}")
            textos[chave] = apoio
            nova["texto"] = chave
        explicacao = limpar(q["comentario"])
        if q.get("dica"):
            explicacao += f" Dica: {limpar(q['dica'])}"
        nova.update(
            enunciado=em_linhas(q["enunciado"]),
            alternativas=alternativas,
            correta=letras[para],
            base=limpar(q["fonte"]),
            explicacao=explicacao,
        )
        if comentarios:
            nova["comentarios"] = comentarios
        if q.get("conferido") is False:
            nova["conferido"] = False
            if q.get("motivo_a_conferir"):
                nova["motivo"] = limpar(q["motivo_a_conferir"])
        saida.append(nova)
    return saida, textos


def converter(assunto: dict, gerado_em: str) -> dict:
    ident = assunto["id"]
    nomes = ASSUNTOS[ident]
    rotulo = ROTULO.get(assunto["materia"]) or ROTULO_POR_ID[ident[:2]]
    data = f"{gerado_em[8:10]}/{gerado_em[5:7]}/{gerado_em[:4]}"
    aviso = AVISO.format(data=data)
    if assunto.get("falta_ou_atencao"):
        aviso += " " + limpar(assunto["falta_ou_atencao"])
    questoes, textos = _questoes(assunto)
    fontes = assunto["fontes"]
    nome_fonte = "; ".join(limpar(f["nome"]) for f in fontes[:3])
    if len(fontes) > 3:
        nome_fonte += f" e mais {len(fontes) - 3}"
    titulo = limpar(assunto["nome"])
    if assunto.get("norma"):
        titulo += f" ({limpar(assunto['norma'])})"
    saida = {
        "chave": f"pacote-{ident}",
        "origem": "pacote",
        "nome": titulo,
        "assunto": nomes[0],
    }
    if nomes[1:]:
        saida["tambem"] = nomes[1:]
    saida.update(
        rotulo=rotulo,
        fonte={"nome": nome_fonte, "url": fontes[0]["url"], "conferido_em": gerado_em},
        aviso=aviso,
    )
    if textos:
        saida["textos"] = textos
    saida.update(
        resumo=_resumo(assunto),
        flashcards=[
            {
                "id": _numero(c["id"]),
                "frente": limpar(c["pergunta"]),
                "verso": limpar(c["resposta"]),
                "base": limpar(c["fonte"]),
            }
            for c in assunto["cards"]
        ],
        questoes=questoes,
    )
    return saida


def em_linhas(texto: str) -> str:
    """Como `limpar`, mas guarda a quebra de linha e o destaque: <br> vira
    "\n" e <b>x</b> vira **x**. Texto de prova depende dos dois."""
    if "**" in texto:
        raise ValueError(f"texto ja traz '**', que aqui marca destaque: {texto[:120]!r}")
    texto = re.sub(r"<b>(.*?)</b>", r"**\1**", texto, flags=re.S)
    linhas = [limpar(linha) for linha in re.split(r"<br\s*/?>", texto)]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(linhas)).strip()


def converter_simulado(simulado: dict, gerado_em: str) -> dict:
    ident = simulado["id"]
    quantas = int(simulado["alternativas"])
    letras = LETRAS[:quantas]
    na_regra = {r["materia"] for r in simulado["regra"]}
    mapa = MATERIA_NA_REGRA.get(ident, {})
    data = f"{gerado_em[8:10]}/{gerado_em[5:7]}/{gerado_em[:4]}"
    textos: dict[str, str] = {}
    questoes = []
    for q in simulado["questoes"]:
        onde = f"{ident} questao {q['numero']}"
        if [a["letra"] for a in q["alternativas"]] != list(letras):
            raise ValueError(f"{onde}: esperava as letras {letras}")
        if q["gabarito"] not in letras:
            raise ValueError(f"{onde}: gabarito {q['gabarito']!r} fora de {letras}")
        area = q["materia"]
        materia = area if area in na_regra else mapa.get(area)
        if materia not in na_regra:
            raise ValueError(f"{onde}: materia {area!r} sem lugar na regra; veja MATERIA_NA_REGRA")
        nova = {"numero": int(q["numero"]), "materia": materia}
        if area != materia:
            nova["area"] = area
        nova["assunto"] = q["assunto"]
        if q.get("texto_base"):
            apoio = em_linhas(q["texto_base"])
            chave = next((k for k, v in textos.items() if v == apoio), f"t{len(textos) + 1}")
            textos[chave] = apoio
            nova["texto"] = chave
        nova.update(
            enunciado=em_linhas(q["enunciado"]),
            alternativas=[em_linhas(a["texto"]) for a in q["alternativas"]],
            gabarito=q["gabarito"],
            comentario=em_linhas(q["comentario"]),
        )
        if q.get("dica"):
            nova["dica"] = em_linhas(q["dica"])
        nova["fonte"] = em_linhas(q["fonte"])
        nova["conferido"] = bool(q.get("conferido"))
        comentarios = _comentarios(q, letras)
        if comentarios:
            nova["comentarios"] = comentarios
        questoes.append(nova)
    saida = {
        "chave": ident,
        "nome": limpar(simulado["nome"]),
        "banca": limpar(simulado["banca"]),
        "alternativas": quantas,
        "duracao_minutos": int(simulado["duracao_minutos"]),
        "total_de_pontos": simulado["total_de_pontos"],
        "minimo_total": simulado["minimo_total"],
    }
    if simulado.get("observacao"):
        saida["observacao"] = limpar(simulado["observacao"])
    saida.update(
        conferido_em=gerado_em,
        aviso=AVISO_SIMULADO.format(data=data),
        regra=[
            {
                "materia": limpar(r["materia"]),
                "questoes": int(r["questoes"]),
                "pontos_cada": r["pontos_cada"],
                "minimo_de_acertos": int(r["minimo_de_acertos"]),
            }
            for r in simulado["regra"]
        ],
    )
    if textos:
        saida["textos"] = textos
    saida["questoes"] = questoes
    return saida


class _ComBlocos(yaml.SafeDumper):
    """Texto com quebra de linha sai em bloco (|), legivel no arquivo e no diff."""


def _texto_em_bloco(dumper: yaml.SafeDumper, valor: str):
    estilo = "|" if "\n" in valor else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", valor, style=estilo)


_ComBlocos.add_representer(str, _texto_em_bloco)


def gravar_simulados(pacote: dict) -> int:
    DESTINO_SIMULADOS.mkdir(exist_ok=True)
    cabecalho = (
        "# Gerado por scripts/importar_pacote.py a partir do pacote da pagina de estudos.\n"
        "# Nao edite a mao: corrija no pacote e importe de novo. A ordem das questoes e\n"
        "# das alternativas e a da prova.\n"
    )
    simulados = pacote.get("simulados") or []
    for simulado in simulados:
        dados = converter_simulado(simulado, pacote["gerado_em"])
        (DESTINO_SIMULADOS / f"{dados['chave']}.yaml").write_text(
            cabecalho
            + yaml.dump(dados, Dumper=_ComBlocos, allow_unicode=True, sort_keys=False, width=110),
            encoding="utf-8",
            newline="\n",
        )
    return len(simulados)


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    pacote = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    ids = [a["id"] for a in pacote["assuntos"]]
    sem_mapa = [i for i in ids if i not in ASSUNTOS]
    if sem_mapa:
        sys.exit(f"Assunto do pacote sem mapa em ASSUNTOS: {sem_mapa}")
    for assunto in pacote["assuntos"]:
        dados = converter(assunto, pacote["gerado_em"])
        destino = DESTINO / f"{dados['chave']}.yaml"
        cabecalho = (
            "# Gerado por scripts/importar_pacote.py a partir do pacote da pagina de estudos.\n"
            "# Nao edite a mao o que veio do pacote: corrija la e importe de novo.\n"
        )
        destino.write_text(
            cabecalho + yaml.safe_dump(dados, allow_unicode=True, sort_keys=False, width=110),
            encoding="utf-8",
            newline="\n",
        )
    print(f"{len(ids)} arquivos em {DESTINO}")
    print(f"{gravar_simulados(pacote)} simulados em {DESTINO_SIMULADOS}")


if __name__ == "__main__":
    main()
