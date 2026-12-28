"""Escada (sequencias), colunas (media), caixas (repartir) e semana (calendario)."""
from __future__ import annotations

import random

from app.exatas.nucleo import F, NADA, Alternativa, Opcao, Passo, Problema, Refazer, alternativas, coisa, cortar, numero

ABORDAGENS = coisa("abordagem", "abordagens")
AUTOS = coisa("auto", "autos")
ALFABETO = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


# ------------------------------------------------------------- escada
def _escada(termos, saltos=()) -> dict:
    return {"tipo": "escada", "termos": tuple(str(t) for t in termos), "saltos": tuple(saltos), "proximo": "?"}


def _seq_problema(termos, saltos, primeiro, certo, conta, porque, erradas, regra, mostra_saltos) -> Problema:
    alts = alternativas(F(certo), porque, erradas, NADA, inteiro=True)
    dita = ", ".join(str(t) for t in termos)
    fim = Passo(pede="Então, qual é o próximo número?", resposta=F(certo), conta=conta, porque=porque,
                erros={k: v for k, v in ((F(a), b) for a, b in erradas) if k != certo and k > 0}, empurrao="Aplique o salto que você achou.",
                mostra={"proximo": str(certo)})
    return Problema(f"Observe a sequência: {dita}, ... Mantido o padrão, o próximo número é:", (primeiro, fim), alts, _escada(termos),
                    regra)


def sequencia(s: random.Random) -> Problema:
    """O proximo termo. O sorteio decide o tipo de padrao."""
    return s.choice((_soma, _vezes, _cresce, _intercalada, _letras))(s)


def _soma(s):
    a, d, n = s.randint(2, 30), s.choice((3, 4, 6, 7, 8, 9, 11, 12, -3, -4, -6, -7)), 5
    termos = [a + d * i for i in range(n)]
    if min(termos) <= abs(d) or d < 0 and a + d * n <= 0:
        raise Refazer
    if d < 0:
        termos = [x + 40 for x in termos]
    certo, u = termos[-1] + d, termos[-1]
    sinal = f"+{d}" if d > 0 else str(d)
    primeiro = Passo(pede="Qual é o tamanho do salto de um número para o outro?", resposta=F(abs(d)), conta=f"{termos[1]} - {termos[0]} = {d}" if d > 0 else f"{termos[0]} - {termos[1]} = {-d}",
                     porque="O salto é sempre o mesmo." + ("" if d > 0 else " Aqui a sequência desce."), erros={F(termos[0]): "Esse é o primeiro número. O salto é a diferença entre vizinhos."},
                     empurrao=f"Faça a diferença entre {termos[1]} e {termos[0]}, e confira no par seguinte.", mostra={"saltos": tuple([sinal] * (n - 1))})
    return _seq_problema(termos, [], primeiro, certo, f"{u} {'+' if d > 0 else '-'} {abs(d)} = {certo}", f"O salto é sempre {sinal}.", [
        (u + d + (1 if d > 0 else -1), "Errou o salto por um."), (u + 2 * d, "Pulou um número: esse seria o seguinte."),
        (u - d, "Andou para o lado errado."), (u + d - (1 if d > 0 else -1), "Errou o salto por um."), (u + d + 10, "Escorregou na dezena."), (u * 2, "Dobrou, mas o padrão é de soma.")],
        "Escreva os saltos embaixo. Se são todos iguais, é só repetir.", None)


def _vezes(s):
    a, r = s.randint(2, 7), s.choice((2, 3))
    n = 5 if r == 2 else 4
    termos = [a * r**i for i in range(n)]
    u, certo = termos[-1], termos[-1] * r
    dif = termos[-1] - termos[-2]
    primeiro = Passo(pede="Os saltos crescem rápido demais para ser soma. Cada número é o anterior vezes quanto?", resposta=F(r), conta=f"{termos[1]} ÷ {termos[0]} = {r}",
                     porque=f"Confira no fim: {termos[-2]} × {r} = {termos[-1]}.", erros={F(termos[1] - termos[0]): "Essa é a diferença. Ela muda a cada passo: teste a divisão."},
                     empurrao=f"Divida {termos[1]} por {termos[0]}.", mostra={"saltos": tuple([f"×{r}"] * (n - 1))})
    return _seq_problema(termos, [], primeiro, certo, f"{u} × {r} = {certo}", f"Cada número é o anterior vezes {r}.", [
        (u + dif, f"Repetiu a última diferença ({dif}). Ela também multiplica."), (u + r, f"Somou {r} em vez de multiplicar."),
        (certo + r, "Multiplicou e ainda somou."), (certo * r, "Pulou um número: esse seria o seguinte."), (certo - a, "Escorregou na multiplicação."), (u + a, "Somou o primeiro número.")],
        "Se os saltos crescem sem parar, teste a multiplicação.", None)


def _cresce(s):
    a, d, c = s.randint(1, 15), s.randint(1, 6), s.randint(1, 4)
    saltos = [d + c * i for i in range(4)]
    termos = [a]
    for x in saltos:
        termos.append(termos[-1] + x)
    prox = saltos[-1] + c
    u, certo = termos[-1], termos[-1] + prox
    if len({termos[i + 1] * termos[i - 1] == termos[i]**2 for i in range(1, 4)}) == 1 and termos[2] * termos[0] == termos[1]**2:
        raise Refazer
    ditos = ", ".join(f"+{x}" for x in saltos)
    primeiro = Passo(pede="Os saltos não são iguais, mas têm padrão. Qual será o próximo salto?", resposta=F(prox), conta=f"{ditos}, +{prox}",
                     porque=f"Cada salto é {c} maior que o anterior.", erros={F(saltos[-1]): "Esse foi o último salto. O próximo é maior.", F(certo): "Esse já é o próximo número. Aqui pede o salto."},
                     empurrao=f"Os saltos foram {ditos}. Quanto cada um cresce?", mostra={"saltos": tuple(f"+{x}" for x in saltos)})
    return _seq_problema(termos, [], primeiro, certo, f"{u} + {prox} = {certo}", f"Os saltos foram {ditos}. O próximo é +{prox}.", [
        (u + saltos[-1], "Repetiu o último salto. Ele também cresce."), (certo + c, "Cresceu o salto duas vezes."), (certo + 1, "Errou por um."),
        (certo - 1, "Errou por um."), (u + c, f"Somou só o quanto o salto cresce ({c})."), (certo + 10, "Escorregou na dezena.")],
        "Salto diferente? Olhe o salto dos saltos.", None)


def _intercalada(s):
    a, b, da, db = s.randint(2, 9), s.randint(20, 60), s.randint(2, 6), s.choice((3, 5, 10, -2, -3, -5))
    termos = [a, b, a + da, b + db, a + 2 * da, b + 2 * db]
    certo, u = a + 3 * da, termos[-1]
    if min(termos) < 1 or certo >= b + 3 * db - 3 or db == da:
        raise Refazer
    primeiro = Passo(pede=f"São duas filas misturadas. Olhe só {a}, {a + da}, {a + 2 * da}: de quanto é o salto?", resposta=F(da), conta=f"{a + da} - {a} = {da}",
                     porque=f"A outra fila é {b}, {b + db}, {b + 2 * db}. Agora é a vez da primeira.", erros={F(abs(b - a)): "Esses são vizinhos de filas diferentes. Pule de dois em dois."},
                     empurrao="Olhe um sim, um não.", mostra={"saltos": ("", "", "", "", ""), "filas": True})
    return _seq_problema(termos, [], primeiro, certo, f"{a + 2 * da} + {da} = {certo}", f"É a vez da primeira fila, que anda de {da} em {da}.", [
        (b + 3 * db, "Continuou a fila errada: agora é a vez da outra."), (u + da, "Somou o salto no número da outra fila."),
        (certo + da, "Pulou um número da fila."), (certo + 1, "Errou por um."), (certo - 1, "Errou por um."), (u + abs(db), "Seguiu a segunda fila.")],
        "Sobe e desce sem lógica? Podem ser duas filas. Olhe de dois em dois.", None)


def _letras(s):
    d, a = s.choice((2, 3, 4)), s.randint(0, 5)
    pos = [a + d * i for i in range(5)]
    if pos[-1] + 2 * d >= 26:
        raise Refazer
    termos = [ALFABETO[i] for i in pos]
    c = pos[-1] + d
    itens = [Alternativa(ALFABETO[c], True, f"De {termos[-1]}, ande {d} letras: {', '.join(ALFABETO[pos[-1] + 1:c + 1])}."),
             Alternativa(ALFABETO[c - 1], False, "Parou uma letra antes."), Alternativa(ALFABETO[c + 1], False, "Andou uma letra a mais."),
             Alternativa(ALFABETO[c + d], False, "Pulou um termo: essa seria a seguinte."), Alternativa(ALFABETO[pos[-1] + 1], False, "Pegou a letra seguinte do alfabeto, sem pular.")]
    if len({x.texto for x in itens}) < 5:
        itens[3 if d > 2 else 4] = Alternativa(ALFABETO[c + d + 1], False, "Contou letras demais.")
    itens = sorted(itens, key=lambda x: x.texto)
    if len({x.texto for x in itens}) < 5:
        raise Refazer
    ops = tuple(Opcao(x.texto, x.texto, "" if x.certa else x.porque) for x in itens)
    passos = (
        Passo(pede=f"De {termos[0]} para {termos[1]}, quantas letras você anda?", resposta=F(d), conta=f"{termos[0]} até {termos[1]}: {', '.join(ALFABETO[pos[0] + 1:pos[1] + 1])}",
              porque="Conte a letra de chegada, e não a de saída.", erros={F(d - 1): "Você contou só as do meio. A de chegada também conta.", F(d + 1): "Não conte a letra de saída."},
              empurrao="Recite o alfabeto e conte nos dedos.", mostra={"saltos": tuple([f"+{d}"] * 4)}),
        Passo(pede=f"Ande {d} letras depois de {termos[-1]}. Onde você para?", tipo="escolha", resposta=ALFABETO[c], opcoes=ops, conta=f"{termos[-1]} mais {d} letras = {ALFABETO[c]}",
              porque=f"{', '.join(ALFABETO[pos[-1] + 1:c + 1])}.", empurrao="Escreva o alfabeto na margem da prova.", mostra={"proximo": ALFABETO[c]}),
    )
    return Problema(f"Observe a sequência: {', '.join(termos)}, ... Mantido o padrão, a próxima letra é:", passos, tuple(itens), _escada(termos),
                    "Letra vira número: escreva o alfabeto e conte os pulos.")


def termo_distante(s: random.Random) -> Problema:
    """PA: o termo de um dia distante."""
    a, d, n = s.randint(5, 30), s.randint(2, 9), s.choice((8, 10, 11, 12, 15, 16, 20, 21))
    certo = a + (n - 1) * d
    alts = alternativas(F(certo), f"Até o {n}º dia são {n - 1} saltos. {a} + {n - 1} × {d} = {certo}.", [
        (F(a + n * d), f"Contou {n} saltos. Do 1º ao {n}º dia são {n - 1}."), (F((n - 1) * d), f"Esqueceu os {a} do primeiro dia."),
        (F(a * n), "Multiplicou o primeiro dia, como se nada crescesse."), (F(a + (n - 2) * d), "Contou um salto a menos."),
        (F(a + n - 1), "Somou os dias em vez dos saltos."), (F(n * d), "Só multiplicou os dois números."),
    ], ABORDAGENS)
    passos = (
        Passo(pede=f"Do 1º ao {n}º dia, quantos saltos são?", resposta=F(n - 1), conta=f"{n} - 1 = {n - 1}", porque="Do 1º ao 2º dia é um salto só. Há sempre um salto a menos que dias.",
              erros={F(n): "Do 1º ao 2º dia já se gastam dois dias para um salto. Tire um."}, empurrao="Teste pequeno: do 1º ao 3º dia são 2 saltos.",
              mostra={"saltos": (f"+{d}", f"+{d}", "...")}),
        Passo(pede=f"Cada salto vale {d}. Quanto a conta subiu ao todo?", resposta=F((n - 1) * d), conta=f"{n - 1} × {d} = {(n - 1) * d}", porque="Todos os saltos são iguais: multiplique.",
              erros={F(n * d): f"São {n - 1} saltos, não {n}."}, empurrao=f"Multiplique {n - 1} por {d}."),
        Passo(pede="Some o ponto de partida. Quantas abordagens?", resposta=F(certo), unidade=ABORDAGENS, conta=f"{a} + {(n - 1) * d} = {certo}", porque="Partida mais tudo o que subiu.",
              erros={F((n - 1) * d): "Isso é só o que subiu. Some a partida."}, empurrao=f"Some {a}.", mostra={"proximo": str(certo)}),
    )
    figura = {"tipo": "escada", "termos": (str(a), str(a + d), str(a + 2 * d), "..."), "saltos": (), "proximo": "?", "rotulo": f"{n}º dia"}
    return Problema(f"No 1º dia de uma operação, a equipe fez {a} abordagens. A cada dia, fez {d} a mais que no anterior. Quantas fez no {n}º dia?", passos, alts, figura,
                    "Partida + saltos. E os saltos são um a menos que os dias.")


# ------------------------------------------------------------ colunas
def media(s: random.Random) -> Problema:
    n = s.choice((3, 4, 5))
    valores = [s.randint(4, 30) for _ in range(n)]
    total = sum(valores)
    m = F(total, n)
    if m.denominator != 1 or len(set(valores)) < n or m in valores:
        raise Refazer
    dias = {3: "três", 4: "quatro", 5: "cinco"}[n]
    lista = ", ".join(map(str, valores[:-1])) + f" e {valores[-1]}"
    ordem = sorted(valores)
    meio = F(ordem[n // 2]) if n % 2 else F(ordem[n // 2 - 1] + ordem[n // 2], 2)
    alts = alternativas(m, f"{total} ÷ {n} = {numero(m)}.", [
        (meio, "Pegou o valor do meio. Isso é mediana, não média."), (F(ordem[0] + ordem[-1], 2), "Fez a média só do menor com o maior."),
        (F(total, n - 1), f"Dividiu por {n - 1}. Foram {n} dias."), (F(total, n + 1), f"Dividiu por {n + 1}. Foram {n} dias."),
        (F(total), "Parou na soma. Falta repartir."), (m + 1, "Errou por um na soma ou na divisão."), (m - 1, "Errou por um na soma ou na divisão."), (F(ordem[-1]), "Pegou o maior."),
    ], ABORDAGENS, inteiro=True)
    contas = " + ".join(map(str, valores))
    figura = {"tipo": "colunas", "valores": tuple(valores), "nivel": None}
    passos = (
        Passo(pede="Junte tudo em um monte só. Quanto dá?", resposta=F(total), unidade=ABORDAGENS, conta=f"{contas} = {total}", porque="A média reparte o total por igual.",
              empurrao="Some de dois em dois, procurando dezenas.", mostra={}),
        Passo(pede=f"Reparta por igual nos {n} dias. Quanto fica em cada um?", resposta=m, unidade=ABORDAGENS, conta=f"{total} ÷ {n} = {numero(m)}",
              porque="Quem estava acima da linha cobre quem estava abaixo.", erros={F(total): "Esse é o monte todo. Reparta."}, empurrao=f"Divida {total} por {n}.", mostra={"nivel": float(m)}),
    )
    return Problema(f"Em {dias} dias, uma equipe fez {lista} abordagens. Qual foi a média por dia?", passos, alts, figura,
                    "Média é nivelar: junte tudo e reparta por igual.",
                    f"A média fica sempre entre o menor ({ordem[0]}) e o maior ({ordem[-1]}).", cortar(alts, F(ordem[0]), F(ordem[-1])))


# ------------------------------------------------------------- caixas
def repartir(s: random.Random) -> Problema:
    """Equacao do 1o grau em forma de caixas iguais."""
    return s.choice((_diferenca, _tantas_vezes))(s)


def _diferenca(s):
    x, d = s.randint(8, 45), s.randint(3, 25)
    total, maior = 2 * x + d, x + d
    quer_maior = s.random() < .6
    certo = maior if quer_maior else x
    alts = alternativas(F(certo), f"{total} - {d} = {2 * x}. Metade é {x}." + (f" A equipe A fez {x} + {d} = {maior}." if quer_maior else ""), [
        (F(total, 2), "Dividiu por 2 sem tirar a diferença antes."), (F(x if quer_maior else maior), "Essa é a outra equipe. Releia a pergunta."),
        (F(total - d), "Tirou a diferença e esqueceu de dividir."), (F(total, 2) + d, "Dividiu antes de tirar a diferença."), (F(total, 2) - d, "Dividiu antes de tirar a diferença."),
        (F(certo + 1), "Errou por um."), (F(certo - 1), "Errou por um."),
    ], AUTOS, inteiro=True)
    passos = [
        Passo(pede=f"Tire os {d} que a equipe A tem a mais. Quanto sobra?", resposta=F(2 * x), conta=f"{total} - {d} = {2 * x}", porque="Agora as duas equipes ficam iguais.",
              erros={F(total, 2): "Ainda não divida. As partes não são iguais por causa da diferença.", F(total + d): "Você somou. Tire a diferença para igualar."}, empurrao=f"Faça {total} menos {d}.",
              mostra={"soma": f"{2 * x} em duas caixas"}),
        Passo(pede="São duas caixas iguais. Quanto vale cada uma?", resposta=F(x), unidade=AUTOS, conta=f"{2 * x} ÷ 2 = {x}", porque="Essa é a equipe B.", erros={F(2 * x): "Isso são as duas juntas."},
              empurrao=f"Metade de {2 * x}.", mostra={"caixa": str(x)}),
    ]
    if quer_maior:
        passos.append(Passo(pede="Devolva a diferença. Quanto fez a equipe A?", resposta=F(maior), unidade=AUTOS, conta=f"{x} + {d} = {maior}", porque=f"Confira: {maior} + {x} = {total}.",
                            erros={F(x): "Essa é a equipe B. A equipe A tem mais."}, empurrao=f"Some {d}.", mostra={"fim": f"A = {maior}"}))
    figura = {"tipo": "caixas", "linhas": (("Equipe A", 1, f"+{d}"), ("Equipe B", 1, "")), "caixa": "?", "soma": f"juntas: {total}", "fim": ""}
    return Problema(f"As equipes A e B lavraram juntas {total} autos. A equipe A lavrou {d} a mais que a B. Quantos autos lavrou a equipe {'A' if quer_maior else 'B'}?",
                    tuple(passos), alts, figura, "Tire a diferença, divida, devolva. Desenhe uma caixa para o que você não sabe.",
                    f"A equipe {'A passa' if quer_maior else 'B fica abaixo'} da metade, {numero(F(total, 2))}.",
                    cortar(alts, F(total, 2) if quer_maior else None, None if quer_maior else F(total, 2)))


def _tantas_vezes(s):
    k, x = s.choice((2, 3, 4)), s.randint(6, 40)
    total, maior = (k + 1) * x, k * x
    nome = {2: "o dobro", 3: "o triplo", 4: "o quádruplo"}[k]
    quer_maior = s.random() < .6
    certo = maior if quer_maior else x
    alts = alternativas(F(certo), f"São {k + 1} caixas iguais: {total} ÷ {k + 1} = {x}." + (f" A equipe A tem {k}: {maior}." if quer_maior else ""), [
        (F(x if quer_maior else maior), "Essa é a outra equipe. Releia a pergunta."), (F(total, k), f"Dividiu por {k}. São {k + 1} caixas: {k} de uma e 1 da outra."),
        (F(total, 2), "Dividiu por 2, como se fossem iguais."), (F(total - k), f"Tirou {k} do total. “{nome.capitalize()}” multiplica."), (F(certo + 1), "Errou por um."),
        (F(certo - 1), "Errou por um."), (F(certo + k), "Escorregou na multiplicação."),
    ], AUTOS, inteiro=True)
    passos = [
        Passo(pede="Quantas caixas iguais há no desenho todo?", resposta=F(k + 1), conta=f"{k} + 1 = {k + 1}", porque=f"{nome.capitalize()} são {k} caixas. A equipe B é mais uma.",
              erros={F(k): "Faltou a caixa da equipe B."}, empurrao="Conte as caixas das duas linhas.", mostra={"soma": f"{total} em {k + 1} caixas"}),
        Passo(pede="Quanto vale cada caixa?", resposta=F(x), unidade=AUTOS, conta=f"{total} ÷ {k + 1} = {x}", porque="Essa é a equipe B.",
              erros={F(total, k): f"Você dividiu por {k}. São {k + 1} caixas."}, empurrao=f"Divida {total} por {k + 1}.", mostra={"caixa": str(x)}),
    ]
    if quer_maior:
        passos.append(Passo(pede=f"A equipe A tem {k} caixas. Quanto é?", resposta=F(maior), unidade=AUTOS, conta=f"{k} × {x} = {maior}", porque=f"Confira: {maior} + {x} = {total}.",
                            erros={F(x): "Essa é uma caixa só."}, empurrao=f"Multiplique {x} por {k}.", mostra={"fim": f"A = {maior}"}))
    figura = {"tipo": "caixas", "linhas": (("Equipe A", k, ""), ("Equipe B", 1, "")), "caixa": "?", "soma": f"juntas: {total}", "fim": ""}
    return Problema(f"As equipes A e B lavraram juntas {total} autos. A equipe A lavrou {nome} da equipe B. Quantos autos lavrou a equipe {'A' if quer_maior else 'B'}?",
                    tuple(passos), alts, figura, "Conte as caixas iguais, ache quanto vale uma e responda o que foi perguntado.",
                    f"A equipe {'A passa' if quer_maior else 'B fica abaixo'} da metade, {numero(F(total, 2))}.",
                    cortar(alts, F(total, 2) if quer_maior else None, None if quer_maior else F(total, 2)))


# ------------------------------------------------------------- semana
SEMANA = ("domingo", "segunda", "terça", "quarta", "quinta", "sexta", "sábado")


def calendario(s: random.Random) -> Problema:
    hoje, n = s.randrange(7), s.choice([x for x in range(16, 101) if x % 7])
    q, r = divmod(n, 7)
    certo = (hoje + r) % 7
    motivos = [((hoje + r - 1) % 7, "Contou hoje como o dia 1. O primeiro dia é amanhã."), ((hoje + r + 1) % 7, "Andou um dia a mais."),
               (hoje, "Só cairia no mesmo dia se a conta fechasse em semanas inteiras."), ((hoje + q) % 7, f"Andou {q}, que é o número de semanas. Ande o resto."),
               ((hoje - r) % 7, "Andou para trás."), ((hoje + 1) % 7, "Andou só um dia."), ((hoje + r + 2) % 7, "Andou dois dias a mais.")]
    vistos = {certo: f"{n} = {q} semanas e {r} {'dia' if r == 1 else 'dias'}. De {SEMANA[hoje]}, ande {r}."}
    for d, motivo in motivos:
        if len(vistos) < 5:
            vistos.setdefault(d, motivo)
    nome = lambda i: SEMANA[i] + ("" if i in (0, 6) else "-feira")  # noqa: E731
    alts = tuple(Alternativa(nome(d).capitalize(), d == certo, m) for d, m in sorted(vistos.items()))
    if len(alts) < 5:
        raise Refazer
    ops = tuple(Opcao(str(d), nome(d).capitalize(), "" if d == certo else vistos.get(d, f"Ande {r} {'casa' if r == 1 else 'casas'} a partir de {SEMANA[hoje]}, sem contar hoje.")) for d in range(7))
    passos = (
        Passo(pede=f"Quantas semanas inteiras cabem em {n} dias?", resposta=F(q), conta=f"{q} × 7 = {q * 7}", porque="A cada 7 dias volta o mesmo dia da semana.",
              erros={F(r): "Esse é o resto. Primeiro, as semanas inteiras."}, empurrao=f"Qual é o maior número da tabuada do 7 que não passa de {n}?"),
        Passo(pede="Quantos dias sobram?", resposta=F(r), conta=f"{n} - {q * 7} = {r}", porque="Só o que sobra muda o dia da semana.", empurrao=f"Tire {q * 7} de {n}.", mostra={"resto": r}),
        Passo(pede=f"De {nome(hoje)}, ande {r}. Que dia é?", tipo="escolha", resposta=str(certo), opcoes=ops, conta=f"{SEMANA[hoje]} mais {r} = {SEMANA[certo]}", porque="Hoje não conta: o primeiro passo cai em amanhã.",
              empurrao="Aponte para hoje e ande no desenho.", mostra={"certo": certo}),
    )
    return Problema(f"Hoje é {nome(hoje)}. Daqui a {n} dias, será:", passos, alts, {"tipo": "semana", "hoje": hoje, "resto": None, "certo": None},
                    "Divida por 7 e ande só o resto.")
