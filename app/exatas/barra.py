"""A maquina da barra: porcentagem e proporcao viram um comprimento.

A barra inteira e o todo (100%). Tudo sai do bloco de 10%, que se acha de
cabeca, e nenhuma formula precisa ser decorada.
"""
from __future__ import annotations

import random
from fractions import Fraction

from app.exatas.nucleo import (
    F, PORCENTO, REAIS, Opcao, Palpite, Passo, Problema, Refazer, alternativas, coisa, cortar, exato, numero,
)

VEICULOS = coisa("veículo", "veículos")
VIATURAS = coisa("viatura", "viaturas")
ALUNOS = coisa("aluno", "alunos")
MULTAS = coisa("multa", "multas")
CONES = coisa("cone", "cones")
LITROS = coisa("litro", "litros")
KM = coisa("km", "km")
DIAS = coisa("dia", "dias")
HORAS = coisa("hora", "horas")
AGENTES = coisa("agente", "agentes")
COLETES = coisa("colete", "coletes")

ANCORAS = {
    0: "nada", 10: "a décima parte", 25: "um quarto", 50: "a metade", 75: "três quartos", 90: "nove décimos", 100: "tudo",
}

# (texto com {T} e {p}, pergunta pela parte, pergunta pelo resto, nome da parte,
#  nome do resto, unidade, totais)
CONTAGENS = (
    ("Na blitz de sábado, foram parados {T}. Desses, {p} tinham alguma irregularidade.",
     "Quantos tinham irregularidade?", "Quantos estavam em ordem?", "irregulares", "em ordem", VEICULOS, range(80, 601, 20)),
    ("A frota da cidade tem {T}. Nesta semana, {p} delas estão na oficina.",
     "Quantas estão na oficina?", "Quantas estão rodando?", "na oficina", "rodando", VIATURAS, (20, 40, 60, 80, 120)),
    ("Um curso de formação começou com {T}. Até o fim, {p} desistiram.",
     "Quantos desistiram?", "Quantos terminaram?", "desistiram", "terminaram", ALUNOS, range(40, 401, 20)),
    ("Em um mês, foram registradas {T}. Dessas, {p} foram por excesso de velocidade.",
     "Quantas foram por excesso de velocidade?", "Quantas foram por outros motivos?", "velocidade", "outros motivos", MULTAS,
     range(120, 901, 20)),
    ("O depósito recebeu {T} novos. Na primeira semana, {p} foram para a rua.",
     "Quantos foram para a rua?", "Quantos ficaram no depósito?", "na rua", "no depósito", CONES, range(60, 501, 20)),
)
COMPRAS = (
    ("Um capacete", (160, 200, 240, 280, 320, 360, 400)), ("Um colete refletivo", (40, 60, 80, 120)),
    ("Um jogo de pneus", (800, 1200, 1400, 1600)), ("Uma apostila", (60, 80, 120, 140)),
    ("Um rádio comunicador", (300, 400, 500, 700)), ("Uma câmera de ré", (180, 220, 260, 340)),
)
PORCENTOS = (15, 20, 30, 35, 40, 45, 55, 60, 65, 70, 80, 85)


def _risco(em, cima, baixo) -> dict:
    return {"em": float(em), "cima": cima, "baixo": baixo}


def _faixa(de, ate, cor, texto="") -> dict:
    return {"de": float(de), "ate": float(ate), "cor": cor, "texto": texto}


def _chave(de, ate, texto) -> dict:
    return {"de": float(de), "ate": float(ate), "texto": texto}


def _blocos(p: int, dez, unidade) -> str:
    """A conta de p% pelos blocos de 10%: "3 × 24 + 12 = 84"."""
    dezenas, meio = divmod(p, 10)
    total = numero(dez * p / 10)
    if not meio:
        return f"{dezenas} × {numero(dez)} = {total}"
    if not dezenas:
        return f"{numero(dez)} ÷ 2 = {total}"
    return f"{dezenas} × {numero(dez)} + {numero(dez / 2)} = {total}"


def _dito_dos_blocos(p: int) -> str:
    dezenas, meio = divmod(p, 10)
    if not dezenas:
        return f"{p}% é meio bloco de 10%."
    inteiros = {1: "um bloco", 2: "dois blocos", 3: "três blocos", 4: "quatro blocos", 5: "cinco blocos", 6: "seis blocos",
                7: "sete blocos", 8: "oito blocos", 9: "nove blocos"}[dezenas]
    return f"{p}% são {inteiros} de 10%" + (" e mais meio bloco, que é 5%." if meio else ".")


def _mostra(lugar: str, p: int, T, valor, nome="") -> dict:
    """Onde o pedaco de p% aparece: no comeco da barra; na ponta direita, se vai
    ser tirado ("sai"); ou depois do 100%, se vai ser somado ("entra")."""
    pontas = [_risco(0, "0%", "0"), _risco(100, "100%", numero(T))]
    if lugar == "sai":
        return {"faixas": [_faixa(100 - p, 100, "a", nome)], "chave": _chave(100 - p, 100, f"{p}% = {numero(valor)}")}
    if lugar == "entra":
        return {"faixas": [_faixa(0, 100, "c", "preço antigo"), _faixa(100, 100 + p, "a", nome)], "riscos": pontas,
                "chave": _chave(100, 100 + p, f"{p}% = {numero(valor)}")}
    return {"faixas": [_faixa(0, p, "a", nome)], "riscos": [pontas[0], _risco(p, f"{p}%", numero(valor)), pontas[1]]}


def _passo_dez(T, unidade, lugar="") -> Passo:
    T = F(T)
    return Passo(
        pede=f"Quanto é 10% de {unidade(T)}?",
        resposta=T / 10, unidade=unidade,
        conta=f"{numero(T)} ÷ 10 = {numero(T / 10)}",
        porque="A barra inteira tem dez blocos de 10%. Um bloco é o total dividido por 10.",
        erros={
            T / 100: "Isso é 1%, porque você dividiu por 100. Para 10%, divida por 10: anda uma casa só.",
            F(10): "10 é a porcentagem. O passo pede quanto esse pedaço vale na barra.",
            T - 10: "Você tirou 10 unidades do total. 10% é um pedaço do total: divida por 10.",
            T / 5: "Isso é 20%, dois blocos. O passo pede um bloco só.",
            T / 2: "Isso é a metade, 50%. O passo pede um bloco de 10%.",
        },
        empurrao=f"Divida {numero(T)} por 10. É só andar uma casa para a esquerda.",
        mostra=_mostra(lugar, 10, T, T / 10),
    )


def _passo_parte(T, p, unidade, parte: str, lugar="") -> Passo:
    T, dez = F(T), F(T) / 10
    valor = dez * p / 10
    dezenas, meio = divmod(p, 10)
    erros = {
        F(p): f"{p} é a porcentagem. Falta transformar em quantidade, com os blocos de {numero(dez)}.",
        dez * (dezenas + 1): f"Isso já é {dezenas * 10 + 10}%.",
        T - valor: f"Isso é o que sobra, {100 - p}%. O passo pede {p}%.",
    }
    if meio and not dezenas:
        erros[F(5)] = f"5 é a porcentagem. Meio bloco vale metade de {numero(dez)}."
    elif meio:
        erros[dez * dezenas] = f"Isso é {dezenas * 10}%. Faltou o meio bloco dos 5%, que vale {numero(dez / 2)}."
        erros[dez * dezenas + 5] = f"Você somou 5 em vez de 5%. O meio bloco vale {numero(dez / 2)}, metade de {numero(dez)}."
    elif dezenas > 1:
        erros[dez * (dezenas - 1)] = f"Isso são {dezenas - 1} blocos, ou {dezenas * 10 - 10}%. Faltou um."
    erros.pop(valor, None)
    return Passo(
        pede=f"Se 10% valem {numero(dez)}, quanto valem {p}%?",
        resposta=valor, unidade=unidade, conta=_blocos(p, dez, unidade), porque=_dito_dos_blocos(p), erros=erros,
        empurrao=_dito_dos_blocos(p) + f" Cada bloco vale {numero(dez)}.",
        mostra=_mostra(lugar, p, T, valor, parte),
    )


def _entre(r: int, T, unidade) -> tuple[str, Fraction | None, Fraction | None]:
    """r% fica entre duas marcas que se ve no olho. Devolve a frase e a faixa."""
    T = F(T)
    if r in ANCORAS:
        return "", None, None
    baixo = max(a for a in ANCORAS if a < r)
    cima = min(a for a in ANCORAS if a > r)
    minimo, maximo = T * baixo / 100, T * cima / 100
    frase = f"{r}% é mais que {ANCORAS[baixo]} ({unidade(minimo)}) e menos que {ANCORAS[cima]} ({unidade(maximo)})."
    if baixo == 0:
        frase = f"{r}% é menos que {ANCORAS[cima]} ({unidade(maximo)})."
    elif cima == 100:
        frase = f"{r}% é mais que {ANCORAS[baixo]} ({unidade(minimo)}) e menos que o total ({unidade(maximo)})."
    return frase, minimo, maximo


def _figura(T, unidade, maximo=100) -> dict:
    return {"tipo": "barra", "maximo": maximo, "total": F(T), "unidade": unidade, "faixas": [],
            "riscos": [_risco(0, "0%", "0"), _risco(100, "100%", numero(T))]}


def _palpite(pede, T, certo, unidade, maximo=100) -> Palpite:
    T = F(T)
    topo = T * maximo / 100
    return Palpite(pede, F(0), topo, topo / 100, F(certo), unidade)


def _cenario_contagem(s: random.Random):
    texto, q_parte, q_resto, parte, resto, un, totais = s.choice(CONTAGENS)
    T, p = F(s.choice(list(totais))), s.choice(PORCENTOS)
    valor = T * p / 100
    if (T / 20).denominator != 1 or valor.denominator != 1:
        raise Refazer
    return texto.format(T=un(T), p=f"{p}%"), q_parte, q_resto, parte, resto, un, T, p, valor


# ---------------------------------------------------------- habilidades
def parte(s: random.Random) -> Problema:
    """Quanto e p% de um total."""
    historia, pergunta, _, nome, _, un, T, p, valor = _cenario_contagem(s)
    dez = T / 10
    meio = dez * (p // 10)
    alts = alternativas(valor, f"{_dito_dos_blocos(p)} {_blocos(p, dez, un)}.", [
        (T - valor, f"Esse é o resto, {100 - p}% do total. A pergunta quer os {p}%."),
        (F(p), f"Repetiu o número da porcentagem. {p}% só daria {p} se o total fosse 100."),
        (meio, f"Parou em {p // 10 * 10}% e esqueceu os 5% que faltavam."),
        (dez * (p // 10 + 1), f"Contou um bloco a mais: isso é {p // 10 * 10 + 10}%."),
        (dez, "Parou no primeiro bloco: isso é só 10%."),
        (T * p / 1000, "Andou uma casa a mais na vírgula."),
        (T - p, f"Tirou {p} unidades do total em vez de achar {p}% dele."),
    ], un, inteiro=True)
    frase, a, b = _entre(p, T, un)
    return Problema(
        f"{historia} {pergunta}", (_passo_dez(T, un), _passo_parte(T, p, un, nome)), alts, _figura(T, un),
        "Ache 10% andando uma casa. O resto é contar blocos.", frase, cortar(alts, a, b) if frase else frozenset(),
        _palpite(f"Até onde vão os {p}%? Arraste a marca.", T, valor, un),
    )


def desconto(s: random.Random) -> Problema:
    """O que sobra depois de tirar p%: desconto e "quantos nao"."""
    if s.random() < .5:
        historia, _, pergunta, nome, resto, un, T, p, valor = _cenario_contagem(s)
        falta = "Tire essa parte do total. Quanto sobra?"
    else:
        nome_item, precos = s.choice(COMPRAS)
        un, T, p = REAIS, F(s.choice(precos)), s.choice((10, 15, 20, 25, 30, 35, 40, 45))
        valor = T * p / 100
        historia = f"{nome_item} custa {un(T)} e tem {p}% de desconto à vista."
        pergunta, nome, resto = "Quanto se paga à vista?", "desconto", "você paga"
        falta = "Tire o desconto do preço. Quanto se paga?"
    fica, dez, r = T - valor, T / 10, 100 - p
    contam = un is not REAIS
    erradas = [
        (valor, f"Parou no meio: isso é a parte de {p}%. A pergunta quer o que sobra."),
        (T - p, f"Tirou {p} do total, e não {p}%. Os {p}% valem {un(valor)}."),
        (T - dez * (p // 10), f"Tirou só {p // 10 * 10}%. Faltaram os 5%, que valem {un(dez / 2)}."),
        (T - dez * (p // 10 + 1), f"Tirou {p // 10 * 10 + 10}%, um bloco a mais do que devia."),
        (T - dez, "Tirou um bloco só, 10%."),
        (T + valor, f"Somou os {p}% em vez de tirar."),
    ]
    alts = alternativas(fica, f"{p}% são {un(valor)}. {numero(T)} - {numero(valor)} = {numero(fica)}.", erradas, un, inteiro=contam)
    ultimo = Passo(
        pede=falta, resposta=fica, unidade=un, conta=f"{numero(T)} - {numero(valor)} = {numero(fica)}",
        porque=f"A barra tem 100%. Tirando {p}%, ficam {r}%.",
        erros={k: v for k, v in {
            valor: f"Essa é a parte de {p}%. O passo pede o que sobra na barra.",
            T - p: f"Você tirou {p}. O pedaço a tirar vale {numero(valor)}.",
            T + valor: "Você somou. O que sobra tem de ser menor que o total.",
            F(r): f"{r} é a porcentagem que sobra. Falta dizer quanto ela vale.",
        }.items() if k != fica},
        empurrao=f"Faça {numero(T)} menos {numero(valor)}.",
        mostra={"faixas": [_faixa(0, r, "b", resto), _faixa(r, 100, "a", nome)],
                "riscos": [_risco(0, "0%", "0"), _risco(r, f"{r}%", numero(fica)), _risco(100, "100%", numero(T))],
                "chave": _chave(0, r, f"{r}% = {un(fica)}")},
    )
    frase, a, b = _entre(r, T, un)
    if frase:
        frase = f"Tirar {p}% deixa {r}%. " + frase
        fora = cortar(alts, a, b)
    else:
        frase = f"Tirar {p}% deixa {r}%, que é {ANCORAS[r]}. Dá para achar direto: {un(fica)}."
        fora = frozenset(i for i, x in enumerate(alts) if not x.certa)
    parte_toda = () if p == 10 else (_passo_parte(T, p, un, nome, "sai"),)
    return Problema(
        f"{historia} {pergunta}", (_passo_dez(T, un, "sai"), *parte_toda, ultimo), alts, _figura(T, un),
        f"Tirar {p}% é ficar com {r}%. Leia a pergunta até o fim: ela quer a parte ou o que sobra?", frase, fora,
        _palpite("Quanto sobra? Arraste a marca até onde você acha que vai.", T, fica, un),
    )


SOBEM = (
    ("A diária do pátio", (40, 60, 80, 120)), ("O serviço de guincho", (160, 200, 240, 300)),
    ("A mensalidade de um curso", (180, 200, 220, 260)), ("O plano de rádio da equipe", (300, 400, 600)),
)


def aumento(s: random.Random) -> Problema:
    """O valor depois de subir p%."""
    nome, precos = s.choice(SOBEM)
    T, p, un = F(s.choice(precos)), s.choice((5, 10, 15, 20, 25, 30, 35, 40)), REAIS
    valor, dez = T * p / 100, T / 10
    novo = T + valor
    alts = alternativas(novo, f"{p}% são {un(valor)}. {numero(T)} + {numero(valor)} = {numero(novo)}.", [
        (T + p, f"Somou {p} reais, e não {p}%. Os {p}% valem {un(valor)}."),
        (valor, "Parou no meio: isso é só o aumento. Falta somar ao preço antigo."),
        (T - valor, f"Tirou os {p}% em vez de somar: o preço subiu."),
        (T + dez * (p // 10), f"Somou só {p // 10 * 10}%. Faltaram os 5%." if p > 10 else "Repetiu o preço antigo, sem o aumento."),
        (T + dez * (p // 10 + 1), f"Somou {p // 10 * 10 + 10}%, um bloco a mais."),
        (T + dez, "Somou um bloco só, 10%."),
        (T * 2, "Dobrou o preço: isso seria um aumento de 100%."),
    ], un)
    soma = Passo(
        pede="Some o aumento ao preço antigo. Quanto fica?", resposta=novo, unidade=un,
        conta=f"{numero(T)} + {numero(valor)} = {numero(novo)}", porque=f"O preço antigo é 100%. Com mais {p}%, vira {100 + p}%.",
        erros={k: v for k, v in {
            valor: "Esse é só o aumento. O preço novo inclui o antigo.",
            T + p: f"Você somou {p}. O aumento em reais é {numero(valor)}.",
            T - valor: "Você tirou. Aumento soma.",
        }.items() if k != novo},
        empurrao=f"Faça {numero(T)} mais {numero(valor)}.",
        mostra={"faixas": [_faixa(0, 100 + p, "b", "preço novo")],
                "riscos": [_risco(0, "0%", "0"), _risco(100, "100%", numero(T))],
                "chave": _chave(0, 100 + p, f"{100 + p}% = {un(novo)}")},
    )
    passos = [_passo_dez(T, un, "entra"), soma] if p == 10 else [
        _passo_dez(T, un, "entra"), _passo_parte(T, p, un, "", "entra"), soma]
    minimo, maximo = T, T * 3 / 2
    return Problema(
        f"{nome} custava {un(T)} e subiu {p}%. Qual é o preço novo?", tuple(passos), alts, _figura(T, un, 150),
        f"Subir {p}% é ir para {100 + p}% do preço antigo.",
        f"O preço novo é maior que {un(T)}, e o aumento não chega à metade: fica abaixo de {un(maximo)}.", cortar(alts, minimo, maximo),
        _palpite("Até onde vai o preço novo? Arraste a marca.", T, novo, un, 150),
    )


def que_porcento(s: random.Random) -> Problema:
    """A parte e que porcentagem do total."""
    historia, _, _, nome, _, un, T, p, valor = _cenario_contagem(s)
    modelos = {
        "irregulares": "Na blitz de sábado, foram parados {T}. {v} deles tinham alguma irregularidade. Que porcentagem é essa?",
        "na oficina": "A frota da cidade tem {T}, e {v} estão na oficina. Que porcentagem da frota está parada?",
        "desistiram": "Um curso de formação começou com {T}, e {v} desistiram. Qual foi a porcentagem de desistência?",
        "velocidade": "Das {T} do mês, {v} foram por excesso de velocidade. Que porcentagem é essa?",
        "na rua": "Dos {T} do depósito, {v} foram para a rua. Que porcentagem saiu?",
    }
    dez = T / 10
    blocos = valor / dez
    alts = alternativas(F(p), f"{numero(valor)} são {numero(blocos)} blocos de 10%.", [
        (F(100 - p), "Essa é a porcentagem do resto."),
        (valor if valor < 100 else F(0), f"Repetiu a quantidade. {numero(valor)} só seria {numero(valor)}% se o total fosse 100."),
        (blocos, "Parou nos blocos. Cada bloco vale 10%, falta multiplicar por 10."),
        (F(p + 10), "Contou um bloco a mais."),
        (F(p - 10), "Contou um bloco a menos."),
        (F(p + 5), "Contou meio bloco a mais."),
        (F(p - 5), "Contou meio bloco a menos."),
    ], PORCENTO)
    conta_blocos = Passo(
        pede=f"Quantos blocos de {numero(dez)} cabem em {numero(valor)}?", resposta=blocos,
        conta=f"{numero(valor)} ÷ {numero(dez)} = {numero(blocos)}", porque="Dividir é contar quantas vezes um cabe no outro.",
        erros={F(p): f"{p} já é a porcentagem. Aqui ainda conte os blocos.",
               F(blocos.numerator // blocos.denominator): f"Cabem {blocos.numerator // blocos.denominator} inteiros, e ainda sobra um pedaço. Que fração do bloco é?"}
        if blocos.denominator != 1 else {F(p): f"{p} já é a porcentagem. Aqui ainda conte os blocos."},
        empurrao=f"Vá somando {numero(dez)}: {numero(dez)}, {numero(dez * 2)}, {numero(dez * 3)}... até chegar em {numero(valor)}. Metade de um bloco conta 0,5.",
        mostra={"faixas": [_faixa(0, p, "a", nome)], "riscos": [_risco(0, "0%", "0"), _risco(p, "?", numero(valor)), _risco(100, "100%", numero(T))]},
    )
    fim = Passo(
        pede=f"Cada bloco vale 10%. Então {numero(blocos)} blocos são quantos por cento?", resposta=F(p), unidade=PORCENTO,
        conta=f"{numero(blocos)} × 10% = {p}%", porque=f"{numero(valor)} de {numero(T)} é {p}%.",
        erros={blocos: "Isso é o número de blocos. Cada um vale 10%.", F(100 - p): "Essa é a parte que ficou de fora."} if p != 50 else {},
        empurrao=f"Multiplique {numero(blocos)} por 10.", mostra=_mostra("", p, T, valor, nome),
    )
    frase, a, b = "", None, None
    if p not in ANCORAS:
        a = max(x for x in ANCORAS if x < p)
        b = min(x for x in ANCORAS if x > p)
        partes = [f"mais que {ANCORAS[a]} ({numero(T * a / 100)}), que é {a}%"] if a else []
        partes += [f"menos que {ANCORAS[b]} ({numero(T * b / 100)}), que é {b}%"] if b < 100 else []
        frase = f"{numero(valor)} de {numero(T)} é " + ", e ".join(partes) + "."
    return Problema(
        modelos[nome].format(T=un(T), v=numero(valor)), (_passo_dez(T, un), conta_blocos, fim), alts, _figura(T, un),
        "Que porcentagem é? Conte quantos blocos de 10% cabem na parte.", frase,
        cortar(alts, F(a), F(b)) if frase else frozenset(), None,
    )


def antes(s: random.Random) -> Problema:
    """O preco cheio, sabendo quanto se pagou com desconto."""
    item, precos = s.choice(COMPRAS)
    d, bloco = s.choice(((10, 10), (20, 20), (20, 10), (30, 10), (40, 20), (25, 25), (40, 10)))
    P, un = F(s.choice(precos)), REAIS
    fica = 100 - d
    pago = P * fica / 100
    vale, quantos, total = P * bloco / 100, fica // bloco, 100 // bloco
    alts = alternativas(P, f"{un(pago)} são {fica}%. Cada {bloco}% vale {un(vale)}, e {total} desses dão {un(P)}.", [
        (pago * (100 + d) / 100, f"Somou {d}% do valor pago. O desconto foi de {d}% do preço cheio, que é maior."),
        (pago + d, f"Somou {d} reais, e não {d}%."),
        (pago * (100 - d) / 100, f"Tirou {d}% outra vez. O preço cheio tem de ser maior que o pago."),
        (P + vale, f"Contou um pedaço de {bloco}% a mais."),
        (P - vale, f"Contou um pedaço de {bloco}% a menos."),
        (pago * 2, "Dobrou o valor pago: isso só valeria com 50% de desconto."),
        (vale, f"Parou no pedaço de {bloco}%."),
    ], un)
    passos = (
        Passo(pede=f"Com {d}% de desconto, você paga quantos por cento do preço cheio?", resposta=F(fica), unidade=PORCENTO,
              conta=f"100% - {d}% = {fica}%", porque=f"Os {un(pago)} não são o preço todo: são {fica}% dele.",
              erros={F(d): "Esse é o desconto. O que você paga é o resto.", F(100): "100% é o preço cheio, sem desconto.",
                     F(100 + d): "Desconto diminui: fica abaixo de 100%."},
              empurrao=f"De 100%, tire {d}%.",
              mostra={"faixas": [_faixa(0, fica, "b", "você pagou")],
                      "riscos": [_risco(0, "0%", "0"), _risco(fica, f"{fica}%", numero(pago)), _risco(100, "100%", "?")]}),
        Passo(pede=f"{numero(pago)} são {fica}%, ou {quantos} pedaços de {bloco}%. Quanto vale cada pedaço?", resposta=vale, unidade=un,
              conta=f"{numero(pago)} ÷ {quantos} = {numero(vale)}", porque=f"Cada pedaço de {bloco}% vale {un(vale)}.",
              erros={k: v for k, v in {
                  pago * bloco / 100: f"Você achou {bloco}% do valor pago. O pedaço é do preço cheio: divida por {quantos}.",
                  pago / total: f"Você dividiu por {total}. Aqui só há {quantos} pedaços."}.items() if k != vale},
              empurrao=f"Divida {numero(pago)} por {quantos}.",
              mostra={"faixas": [_faixa(0, bloco, "a"), _faixa(bloco, fica, "b")], "chave": _chave(0, bloco, f"{bloco}% = {numero(vale)}")}),
        Passo(pede=f"O preço cheio tem {total} pedaços. Quanto é?", resposta=P, unidade=un,
              conta=f"{total} × {numero(vale)} = {numero(P)}", porque=f"Confira: {d}% de {numero(P)} são {numero(P - pago)}, e {numero(P)} - {numero(P - pago)} = {numero(pago)}.",
              erros={pago: "Esse é o valor pago. O preço cheio é maior.", vale * quantos: "Conte todos os pedaços, também os do desconto."},
              empurrao=f"Multiplique {numero(vale)} por {total}.",
              mostra={"faixas": [_faixa(0, fica, "b", "você pagou"), _faixa(fica, 100, "a", "desconto")], "chave": _chave(0, 100, f"100% = {un(P)}"),
                      "riscos": [_risco(0, "0%", "0"), _risco(fica, f"{fica}%", numero(pago)), _risco(100, "100%", numero(P))]}),
    )
    figura = _figura(P, un)
    figura["riscos"] = [_risco(0, "0%", "0"), _risco(100, "100%", "?")]
    return Problema(
        f"{item} saiu por {un(pago)} com {d}% de desconto. Qual era o preço sem o desconto?", passos, alts, figura,
        "O desconto foi tirado do preço cheio. Some por cento em cima do valor pago e você erra.",
        f"O preço cheio é maior que o pago. E somar {d}% de {numero(pago)} ainda não chega: os {d}% eram de um valor maior.",
        cortar(alts, pago * (100 + d) / 100), None,
    )


def seguidos(s: random.Random) -> Problema:
    """Sobe a% e depois desce b%: o segundo e sobre o valor novo."""
    nome, _ = s.choice(SOBEM)
    T, un = F(s.choice((100, 200, 300, 400, 500, 600))), REAIS
    a, b = s.choice((10, 20, 25, 30, 50)), s.choice((10, 20, 25, 30, 50))
    if s.random() < .5:
        b = a  # a pegadinha preferida: "voltou ao comeco"
    meio = T * (100 + a) / 100
    tira = meio * b / 100
    fim = meio - tira
    if not exato(tira):
        raise Refazer
    alts = alternativas(fim, f"{numero(meio)} menos {b}% de {numero(meio)}, que são {numero(tira)}, dá {numero(fim)}.", [
        (T * (100 + a - b) / 100, f"Fez {a}% menos {b}% de uma vez. Os {b}% saem do valor já aumentado."),
        (meio, "Parou no aumento e esqueceu a baixa."),
        (T - T * b / 100, "Esqueceu o aumento e só deu o desconto."),
        (meio - b, f"Tirou {b} reais, e não {b}%."),
        (meio + tira, "Somou as duas mudanças. A segunda foi para baixo."),
        (T + a - b, "Tratou por cento como reais."),
        (T * (100 + a + b) / 100, "Somou as duas porcentagens."),
    ], un)
    passos = (
        Passo(pede=f"Depois de subir {a}%, quanto fica?", resposta=meio, unidade=un,
              conta=f"{numero(T)} + {numero(meio - T)} = {numero(meio)}", porque=f"{a}% de {numero(T)} são {numero(meio - T)}.",
              erros={k: v for k, v in {T + a: f"Você somou {a} reais. Some {a}% de {numero(T)}.", meio - T: "Esse é só o aumento. Some ao preço."}.items() if k != meio},
              empurrao=f"Ache {a}% de {numero(T)} e some.",
              mostra={"faixas": [_faixa(0, 100, "c", ""), _faixa(100, 100 + a, "a")], "chave": _chave(0, 100 + a, f"subiu para {numero(meio)}")}),
        Passo(pede=f"Agora a baixa: quanto são {b}% de {numero(meio)}?", resposta=tira, unidade=un,
              conta=f"{b}% de {numero(meio)} = {numero(tira)}", porque=f"A base mudou. Os {b}% são do valor de agora, {numero(meio)}.",
              erros={k: v for k, v in {T * b / 100: f"Você usou o preço antigo. Agora ele vale {numero(meio)}."}.items() if k != tira},
              empurrao=f"Use {numero(meio)} como total, não {numero(T)}.",
              mostra={"faixas": [_faixa(0, 100 + a, "c", ""), _faixa(float(fim / T * 100), 100 + a, "d")],
                      "chave": _chave(float(fim / T * 100), 100 + a, f"sai {numero(tira)}")}),
        Passo(pede="Tire a baixa. Qual é o preço final?", resposta=fim, unidade=un,
              conta=f"{numero(meio)} - {numero(tira)} = {numero(fim)}",
              porque="Subir e descer a mesma porcentagem não volta ao começo: fica abaixo." if a == b else "Cada porcentagem vale sobre o preço daquele momento.",
              erros={T: "Voltaria ao começo se a baixa fosse sobre o preço antigo."} if fim != T else {},
              empurrao=f"Faça {numero(meio)} menos {numero(tira)}.",
              mostra={"faixas": [_faixa(0, float(fim / T * 100), "b", "preço final")], "chave": _chave(0, float(fim / T * 100), un(fim))}),
    )
    junto = T * (100 + a - b) / 100
    return Problema(
        f"{nome} custava {un(T)}. Subiu {a}% em janeiro e baixou {b}% em fevereiro. Quanto passou a custar?", passos, alts, _figura(T, un, 160),
        "Porcentagem em seguida não se soma: a segunda é sobre o valor novo.",
        f"Se a conta fosse direta daria {un(junto)}. Como os {b}% saem de um valor maior, o final fica abaixo disso.",
        cortar(alts, None, junto), None,
    )


# ------------------------------------------------ regra de tres direta
DIRETAS = (
    ("{a} iguais custam {x}. Quanto custam {b}?", COLETES, REAIS, (15, 20, 25, 30, 40, 45), "Quanto custa 1 colete?"),
    ("Uma equipe aborda {x} em {a}. No mesmo ritmo, quantos aborda em {b}?", HORAS, VEICULOS, (6, 8, 12, 14, 15, 18), "Quantos veículos em 1 hora?"),
    ("Com {a} de combustível, uma viatura roda {x}. No mesmo consumo, quanto roda com {b}?", LITROS, KM, (8, 9, 11, 12, 13), "Quantos km com 1 litro?"),
    ("Para sinalizar {a} de obra, foram usados {x}. No mesmo espaço, quantos são precisos para {b}?", KM, CONES, (12, 15, 20, 25), "Quantos cones para 1 km?"),
)


def direta(s: random.Random) -> Problema:
    texto, ua, ux, valores, pede_um = s.choice(DIRETAS)
    um = F(s.choice(valores))
    a = s.randint(3, 8)
    b = s.randint(a + 1, min(2 * a - 1, 12))
    x, y = um * a, um * b
    m = b + max(1, a // 2)
    alts = alternativas(y, f"1 vale {numero(um)}. {b} × {numero(um)} = {numero(y)}.", [
        (x + (b - a), f"Somou a diferença ({b - a}). Cada unidade a mais vale {ux(um)}, não 1."),
        (x + um, f"Acrescentou uma unidade só. Faltava ir de {a} até {b}.") if b - a > 1 else (x, "Repetiu o valor antigo."),
        (y + um, "Contou uma unidade a mais."),
        (y - um, "Contou uma unidade a menos."),
        (x * a / b, "Inverteu: fez diminuir quando devia aumentar."),
        (x * 2, f"Dobrou, mas {b} não chega ao dobro de {a}."),
        (um, "Parou no valor de 1."),
        (x + b, "Somou números de coisas diferentes."),
    ], ux, inteiro=ux is not REAIS)
    base = [_risco(0, "0", "0"), _risco(a, str(a), numero(x))]
    passos = (
        Passo(pede=pede_um, resposta=um, unidade=ux, conta=f"{numero(x)} ÷ {a} = {numero(um)}", porque="Achar o valor de 1 resolve qualquer quantidade.",
              erros={x * a: "Você multiplicou. O valor de 1 é menor que o de todos: divida.", x - a: "Você subtraiu. Reparta o total em partes iguais: divida."},
              empurrao=f"Reparta {numero(x)} em {a} partes iguais.",
              mostra={"faixas": [_faixa(0, 1, "a")], "riscos": [_risco(0, "0", "0"), _risco(1, "1", numero(um)), _risco(a, str(a), numero(x))]}),
        Passo(pede=f"Se 1 vale {numero(um)}, quanto valem {b}?", resposta=y, unidade=ux, conta=f"{b} × {numero(um)} = {numero(y)}",
              porque=f"As duas crescem juntas: de {a} para {b}, o valor sobe também.",
              erros={k: v for k, v in {x + (b - a): f"Você somou {b - a}. Cada unidade a mais vale {numero(um)}.",
                                       y - um: "Faltou uma unidade.", y + um: "Passou uma unidade.", x: "Esse é o valor de antes."}.items() if k != y},
              empurrao=f"Multiplique {numero(um)} por {b}.",
              mostra={"faixas": [_faixa(0, a, "c"), _faixa(a, b, "b")], "riscos": [*base, _risco(b, str(b), numero(y))]}),
    )
    figura = {"tipo": "barra", "maximo": m, "grade": m, "total": um * m, "unidade": ux, "faixas": [_faixa(0, a, "c")], "riscos": base}
    enunciado = texto.format(a=ua(a), b=ua(b), x=ux(x))
    return Problema(
        enunciado[0].upper() + enunciado[1:], passos, alts, figura,
        "Ache o valor de 1. Depois multiplique pelo que a pergunta pede.",
        f"{b} é mais que {a} e menos que o dobro. A resposta fica entre {ux(x)} e {ux(2 * x)}.", cortar(alts, x, 2 * x),
        Palpite(f"Se {a} vale {numero(x)}, até onde vai {b}? Arraste a marca.", F(0), um * m, um * m / 100 if exato(um * m / 100) else um, y, ux),
    )


# ---------------------------------------------- regra de tres inversa
INVERSAS = (
    ("{a} agentes fazem o cadastro de uma feira em {d}. No mesmo ritmo, em quantos dias {b} agentes fazem o mesmo serviço?",
     "agentes", DIAS, "diárias de agente"),
    ("Com {a} máquinas iguais, a pintura das faixas de uma avenida leva {d}. Quantas horas leva com {b} máquinas?",
     "máquinas", HORAS, "horas de máquina"),
    ("A ração do canil dura {d} para {a} cães. Quantos dias a mesma ração dura para {b} cães?", "cães", DIAS, "porções de um dia"),
)


def inversa(s: random.Random) -> Problema:
    texto, quem, tempo, moeda = s.choice(INVERSAS)
    a, b, x = s.randint(3, 12), s.randint(3, 12), s.randint(3, 15)
    if a == b or (b * x) % a:
        raise Refazer
    total = b * x
    d = total // a
    if not 3 <= d <= 20 or d == x or max(a, b) >= 2 * min(a, b):
        raise Refazer
    menos = b > a
    alts = alternativas(F(x), f"O serviço todo são {total} {moeda}. {total} ÷ {b} = {x}.", [
        (F(d * b, a), "Fez como se crescessem juntas. Com " + ("mais" if menos else "menos") + f" {quem}, o tempo " + ("cai." if menos else "sobe.")),
        (F(d - (b - a)), f"Tirou ou somou a diferença ({abs(b - a)}). O que não muda é o total, {total}."),
        (F(d), "Repetiu o tempo antigo."),
        (F(x + 1), "Errou por um na divisão."), (F(x - 1), "Errou por um na divisão."),
        (F(x + 2), "Conta de divisão trocada."), (F(d + abs(b - a)), "Somou a diferença ao tempo."),
    ], tempo, inteiro=True)
    passos = (
        Passo(pede=f"Com {'mais' if menos else 'menos'} {quem}, o tempo aumenta ou diminui?", tipo="escolha", resposta="cai" if menos else "sobe",
              opcoes=(Opcao("cai", "Diminui", "" if menos else f"São menos {quem} para o mesmo total: o tempo estica."),
                      Opcao("sobe", "Aumenta", f"São mais {quem} para o mesmo total: o tempo encolhe." if menos else "")),
              conta=f"De {a} para {b} {quem}, o tempo {'diminui' if menos else 'aumenta'}.", porque="Uma sobe e a outra desce: é regra de três inversa.",
              empurrao="Pense no mesmo serviço, ou na mesma ração, repartido."),
        Passo(pede=f"Quantas {moeda} há ao todo?", resposta=F(total), conta=f"{a} × {d} = {total}",
              porque="Esse total não muda, seja quem for que divida. É a área do retângulo.",
              erros={F(a + d): "Você somou. São tantos por dia, durante tantos dias: multiplique."},
              empurrao=f"Multiplique {a} por {d}.", mostra={"total": total}),
        Passo(pede=f"Reparta {total} por {b}. Quanto tempo dá?", resposta=F(x), unidade=tempo, conta=f"{total} ÷ {b} = {x}",
              porque=f"Mesma área, outro formato: {b} × {x} também dá {total}.",
              erros={F(d): "Esse é o tempo de antes."}, empurrao=f"Que número vezes {b} dá {total}?", mostra={"b": b, "x": x}),
    )
    limite = F(d, 2) if menos else F(2 * d)
    return Problema(
        texto.format(a=a, b=b, d=tempo(d)), passos, alts,
        {"tipo": "area", "a": a, "d": d, "b": None, "x": None, "quem": quem, "tempo": tempo.muitos, "total": None},
        "Pergunte primeiro: uma sobe e a outra desce? Então o que não muda é a multiplicação.",
        f"Com {'mais' if menos else 'menos'} {quem}, o tempo fica {'abaixo' if menos else 'acima'} de {tempo(d)}.",
        cortar(alts, None if menos else F(d), F(d) if menos else None), None,
    )
