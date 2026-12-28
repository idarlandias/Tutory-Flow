"""A maquina dos circulos: conjuntos e "todo, algum, nenhum".

Nas frases, quem decide a alternativa certa nao e o texto deste arquivo: e
`vale_sempre`, que percorre todos os mundos possiveis (que regioes tem gente e
quais estao vazias) e so aceita a conclusao que nao falha em nenhum.
"""
from __future__ import annotations

import random
from functools import lru_cache
from itertools import product

from app.exatas.barra import AGENTES, VEICULOS
from app.exatas.nucleo import (
    F, Alternativa, Opcao, Passo, Problema, Refazer, alternativas, coisa, cortar, cortar_frases, embaralhadas,
)

MORADORES = coisa("morador", "moradores")
CANDIDATOS = coisa("candidato", "candidatos")

# (historia, nome A, nome B, pergunta "nenhum", pergunta "so um", unidade)
CENAS = (
    ("Em uma blitz, foram parados {N} veículos: {A} estavam com um farol queimado, {B} sem o triângulo e {C} com os dois problemas.",
     "farol queimado", "sem triângulo", "Quantos não tinham nenhum dos dois problemas?", "Quantos tinham só um dos dois problemas?", VEICULOS),
    ("De {N} agentes, {A} fizeram o curso de primeiros socorros, {B} o de direção defensiva e {C} fizeram os dois.",
     "socorros", "direção", "Quantos não fizeram nenhum dos dois?", "Quantos fizeram só um dos dois?", AGENTES),
    ("Em uma pesquisa com {N} moradores, {A} disseram que usam ônibus, {B} que usam bicicleta e {C} que usam os dois.",
     "ônibus", "bicicleta", "Quantos não usam nenhum dos dois?", "Quantos usam só um dos dois?", MORADORES),
    ("Entre {N} candidatos, {A} estudam por videoaula, {B} por apostila e {C} pelos dois jeitos.",
     "videoaula", "apostila", "Quantos não usam nenhum dos dois?", "Quantos usam só um dos dois?", CANDIDATOS),
)


def _sorteio_dos_conjuntos(s: random.Random):
    so_a, so_b, c, nenhum = (s.randint(4, 40), s.randint(4, 40), s.randint(3, 20), s.randint(5, 40))
    if so_a == so_b or len({so_a, so_b, c, nenhum}) < 4:
        raise Refazer
    if s.random() < .7:  # total redondo, como nas provas
        nenhum += -(so_a + so_b + c + nenhum) % 10
    return so_a, so_b, c, nenhum, so_a + c, so_b + c, so_a + so_b + c + nenhum


def _figura(nome_a, nome_b, N, A, B, **regioes) -> dict:
    return {"tipo": "circulos", "nomes": (f"{nome_a}: {A}", f"{nome_b}: {B}"), "total": N,
            "so_a": "", "ambos": "", "so_b": "", "nenhum": "", **regioes}


def _passo_so(nome, todo, c, resposta, un, chave) -> Passo:
    return Passo(
        pede=f"Quantos ficam só em “{nome}”?", resposta=F(resposta), unidade=un, conta=f"{todo} - {c} = {resposta}",
        porque=f"Dos {todo} de “{nome}”, {c} já estão no meio.",
        erros={F(todo): f"Nesses {todo} estão também os {c} do meio. Tire esses {c}.", F(todo + c): f"Os {c} do meio já estão nos {todo}. Tire, não some."},
        empurrao=f"Tire do círculo inteiro ({todo}) os {c} que ficam no meio.", mostra={chave: str(resposta)},
    )


def conjuntos(s: random.Random) -> Problema:
    """Dois conjuntos com o meio dado: quantos ficam de fora, ou em um so."""
    so_a, so_b, c, nenhum, A, B, N = _sorteio_dos_conjuntos(s)
    historia, a, b, p_nenhum, p_um, un = s.choice(CENAS)
    fora = s.random() < .65
    uniao = A + B - c
    passos = [_passo_so(a, A, c, so_a, un, "so_a"), _passo_so(b, B, c, so_b, un, "so_b")]
    figura = _figura(a, b, N, A, B, ambos=str(c))
    if fora:
        passos += [
            Passo(pede="Some as três partes. Quantos estão em algum círculo?", resposta=F(uniao), unidade=un,
                  conta=f"{so_a} + {c} + {so_b} = {uniao}", porque="Cada um entra uma vez só na soma.",
                  erros={F(A + B): f"Você contou os {c} do meio duas vezes.", F(so_a + so_b): f"Faltaram os {c} do meio."},
                  empurrao="Some o que está escrito dentro do desenho.", mostra={"dentro": f"{uniao}"}),
            Passo(pede=f"De {N} no total, quantos sobram do lado de fora?", resposta=F(nenhum), unidade=un,
                  conta=f"{N} - {uniao} = {nenhum}", porque="Quem não está em círculo nenhum fica fora do desenho.",
                  erros={F(uniao): "Esses são os de dentro. A pergunta quer os de fora."},
                  empurrao=f"Tire {uniao} de {N}.", mostra={"nenhum": str(nenhum)}),
        ]
        alts = alternativas(F(nenhum), f"Em algum círculo há {so_a} + {c} + {so_b} = {uniao}. {N} - {uniao} = {nenhum}.", [
            (F(N - A - B), f"Contou os {c} do meio duas vezes."),
            (F(N - so_a - so_b), f"Esqueceu os {c} que estão nos dois."),
            (F(uniao), "Esses são os que estão em algum círculo, e não os de fora."),
            (F(N - c), "Tirou só os do meio."),
            (F(N - A), f"Tirou só os de “{a}”."), (F(N - B), f"Tirou só os de “{b}”."),
        ], un)
        minimo, maximo = N - A - B, N - max(A, B)
        frase = f"Só o maior círculo já ocupa {max(A, B)}. Sobram menos que {N} - {max(A, B)} = {maximo}."
        if minimo > 0:
            frase += f" E mais que {N} - {A} - {B} = {minimo}, porque essa conta tira o meio duas vezes."
        return Problema(f"{historia.format(N=N, A=A, B=B, C=c)} {p_nenhum}", tuple(passos), alts, figura,
                        "Comece pelo meio. Quem está nos dois já foi contado nos dois círculos.", frase,
                        cortar(alts, F(minimo) if minimo > 0 else None, F(maximo)))
    um = so_a + so_b
    passos.append(Passo(
        pede="Junte os dois lados, sem o meio. Quantos são?", resposta=F(um), unidade=un, conta=f"{so_a} + {so_b} = {um}",
        porque="Só um dos dois quer dizer: o meio não entra.",
        erros={F(um + c): f"Você somou os {c} do meio. Eles têm os dois.", F(A + B): "Esses são os círculos inteiros, com o meio contado duas vezes."},
        empurrao=f"Some {so_a} com {so_b}.", mostra={"dentro": f"só um: {um}"}))
    alts = alternativas(F(um), f"{A} - {c} = {so_a} e {B} - {c} = {so_b}. {so_a} + {so_b} = {um}.", [
        (F(uniao), f"Incluiu os {c} que estão nos dois."), (F(A + B), "Somou os círculos inteiros, com o meio duas vezes."),
        (F(so_a), f"Contou só o lado de “{a}”."), (F(so_b), f"Contou só o lado de “{b}”."),
        (F(nenhum), "Esses são os que não estão em círculo nenhum."), (F(N - c), "Tirou só o meio do total."),
    ], un)
    return Problema(f"{historia.format(N=N, A=A, B=B, C=c)} {p_um}", tuple(passos), alts, figura,
                    "“Só um” deixa o meio de fora. “Pelo menos um” inclui o meio.",
                    f"Os dois círculos somam {A + B}, com o meio contado duas vezes. A resposta é menor que isso.", cortar(alts, None, F(A + B)))


def os_dois(s: random.Random) -> Problema:
    """Descobrir o meio."""
    so_a, so_b, c, nenhum, A, B, N = _sorteio_dos_conjuntos(s)
    textos = (
        (f"Em uma blitz com {N} veículos, {A} estavam com um farol queimado, {B} sem o triângulo e {nenhum} sem nenhum dos dois problemas. "
         "Quantos tinham os dois problemas?", "farol queimado", "sem triângulo", VEICULOS),
        (f"De {N} agentes, {A} fizeram o curso de primeiros socorros, {B} o de direção defensiva e {nenhum} não fizeram nenhum. "
         "Quantos fizeram os dois?", "socorros", "direção", AGENTES),
        (f"Em uma pesquisa com {N} moradores, {A} usam ônibus, {B} usam bicicleta e {nenhum} não usam nenhum dos dois. Quantos usam os dois?",
         "ônibus", "bicicleta", MORADORES),
    )
    texto, a, b, un = s.choice(textos)
    uniao = N - nenhum
    passos = (
        Passo(pede="Quantos estão em algum círculo?", resposta=F(uniao), unidade=un, conta=f"{N} - {nenhum} = {uniao}",
              porque="Do total, tire quem ficou de fora.", erros={F(A + B): "Nessa soma alguém entra duas vezes. Use o total menos os de fora."},
              empurrao=f"Tire {nenhum} de {N}.", mostra={"dentro": str(uniao)}),
        Passo(pede=f"Some os dois círculos: {A} e {B}. Quanto dá?", resposta=F(A + B), conta=f"{A} + {B} = {A + B}",
              porque=f"Passou de {uniao}. O que passou foi contado duas vezes.", empurrao=f"Some {A} com {B}.",
              mostra={"dentro": f"{A} + {B} = {A + B}"}),
        Passo(pede=f"Quanto {A + B} passa de {uniao}?", resposta=F(c), unidade=un, conta=f"{A + B} - {uniao} = {c}",
              porque="Esse excesso é o meio.", erros={}, empurrao=f"Tire {uniao} de {A + B}.",
              mostra={"dentro": str(uniao), "ambos": str(c), "so_a": str(so_a), "so_b": str(so_b)}),
    )
    alts = alternativas(F(c), f"{A} + {B} = {A + B}, mas só há {uniao}. O excesso, {c}, está nos dois.", [
        (F(abs(N - A - B)), f"Esqueceu de tirar os {nenhum} que ficaram de fora."), (F(uniao), "Esses são os que estão em pelo menos um."),
        (F(so_a), f"Esses estão só em “{a}”."), (F(so_b), f"Esses estão só em “{b}”."), (F(abs(A - B)), "Fez a diferença entre os dois círculos."),
        (F(so_a + so_b), "Esses estão em um só."),
    ], un)
    return Problema(texto, passos, alts, _figura(a, b, N, A, B, nenhum=str(nenhum)), "Some os dois. O que passar do total de dentro está nos dois.",
                    f"O meio cabe dentro do menor círculo: não pode passar de {min(A, B)}.", cortar(alts, None, F(min(A, B)) + F(1, 100)))


# -------------------------------------------------- todo, algum, nenhum
@lru_cache(maxsize=None)
def _mundos(quantos: int) -> tuple[tuple[tuple[bool, ...], ...], ...]:
    """Cada mundo e a lista das regioes que tem gente. Regiao = (esta em X?, em Y?, ...)."""
    regioes = list(product((False, True), repeat=quantos))
    return tuple(tuple(r for r, tem in zip(regioes, quais) if tem) for quais in product((False, True), repeat=len(regioes)))


def vale(frase: tuple[str, int, int], mundo) -> bool:
    """("todo", i, j): todo i e j; "nenhum", "algum", "algum nao"."""
    tipo, i, j = frase
    if tipo == "todo":
        return not any(r[i] and not r[j] for r in mundo)
    if tipo == "nenhum":
        return not any(r[i] and r[j] for r in mundo)
    if tipo == "algum":
        return any(r[i] and r[j] for r in mundo)
    return any(r[i] and not r[j] for r in mundo)


def vale_sempre(premissas, conclusao, com_gente: bool) -> bool:
    """A conclusao vale em todo mundo em que as premissas valem? `com_gente`:
    so mundos em que nenhum dos grupos e vazio, como as bancas supoem."""
    for mundo in _mundos(3):
        if com_gente and not all(any(r[k] for r in mundo) for k in range(3)):
            continue
        if all(vale(p, mundo) for p in premissas) and not vale(conclusao, mundo):
            return False
    return True


GRUPOS = ("agente", "motociclista", "ciclista", "fiscal", "instrutor", "socorrista", "motorista", "músico", "atleta", "servidor")


def diz(frase, nomes) -> str:
    tipo, i, j = frase
    if tipo == "algum nao":
        return f"Algum {nomes[i]} não é {nomes[j]}."
    return f"{tipo.capitalize()} {nomes[i]} é {nomes[j]}."


# forma: (premissa 1, premissa 2, conclusao, desenho). 0 = X, 1 = Y, 2 = Z
FORMAS = {
    "encaixe": (("todo", 0, 1), ("todo", 1, 2), ("todo", 0, 2)),
    "separado": (("todo", 0, 1), ("nenhum", 1, 2), ("nenhum", 0, 2)),
    "pedaco": (("algum", 0, 1), ("todo", 1, 2), ("algum", 0, 2)),
    "pedaco-fora": (("algum", 0, 1), ("nenhum", 1, 2), ("algum nao", 0, 2)),
}
POSICOES = {
    "todo": ("dentro", "O círculo de {a} fica todo dentro do de {b}"),
    "nenhum": ("separado", "Os círculos de {a} e {b} não se tocam"),
    "algum": ("cruza", "Os dois se cruzam, com alguém no meio"),
    "contrario": ("fora", "O círculo de {b} fica todo dentro do de {a}"),
}


def _passo_desenho(frase, nomes, s, mostra) -> Passo:
    tipo, i, j = frase
    a, b = nomes[i], nomes[j]
    motivos = {
        "todo": f"Dentro quer dizer que não escapa nenhum {a}. A frase não diz isso.",
        "nenhum": f"Separados quer dizer que ninguém é as duas coisas. A frase não diz isso.",
        "algum": "Cruzar deixa gente dos dois lados. A frase diz mais que isso.",
        "contrario": f"Aí todo {b} seria {a}. A frase não diz isso.",
    }
    ops = [Opcao(POSICOES[k][0], POSICOES[k][1].format(a=a, b=b), "" if k == tipo else motivos[k]) for k in ("todo", "contrario", "nenhum", "algum")]
    s.shuffle(ops)
    certo = POSICOES[tipo]
    return Passo(pede=f"“{diz(frase, nomes)}” Que desenho é esse?", tipo="escolha", resposta=certo[0], opcoes=tuple(ops),
                 conta=certo[1].format(a=a, b=b) + ".", porque={
                     "todo": f"“Todo” prende um círculo dentro do outro. Cuidado: pode sobrar {b} do lado de fora.",
                     "nenhum": "“Nenhum” separa os dois.", "algum": "“Algum” garante só o pedaço do meio, nem que seja um."}[tipo],
                 empurrao="Pergunte: sobra algum do primeiro grupo fora do segundo?", mostra=mostra)


def todo_algum(s: random.Random) -> Problema:
    """Duas frases, uma conclusao que nao pode falhar."""
    forma = s.choice(list(FORMAS))
    p1, p2, conclusao = FORMAS[forma]
    nomes = s.sample(GRUPOS, 3)
    x, y, z = nomes
    porques = {
        ("todo", 0, 2): {"separado": f"É o contrário: nenhum {x} encosta em {z}.", "pedaco": f"Só se sabe de algum {x}. Os outros podem ficar fora de {z}.",
                         "pedaco-fora": f"Pelo menos um {x} fica fora de {z}."}.get(forma, ""),
        ("nenhum", 0, 2): {"encaixe": f"É o contrário: todo {x} está dentro de {z}.", "pedaco": f"Há {x} que é {z}: aquele que também é {y}.",
                           "pedaco-fora": f"Só se sabe de um {x} fora de {z}. Outro pode estar dentro."}.get(forma, ""),
        ("algum", 0, 2): {"separado": f"Nenhum {x} encosta em {z}.", "pedaco-fora": f"Pode ser que não haja {x} dentro de {z}."}.get(forma, ""),
        ("algum nao", 0, 2): {"encaixe": f"Nenhum {x} escapa de {z}.", "pedaco": f"Não é garantido: pode ser que todo {x} seja {z}."}.get(forma, ""),
        ("todo", 2, 0): f"Inverteu. Pode haver {z} que não é {x}.",
        ("algum nao", 2, 0): f"Não é garantido: pode ser que todo {z} seja {x}.",
        ("todo", 1, 0): f"Inverteu a primeira frase. Pode haver {y} que não é {x}.",
        ("todo", 2, 1): f"Inverteu a segunda frase. Pode haver {z} que não é {y}.",
        ("nenhum", 0, 1): "Contraria a primeira frase.",
        ("nenhum", 1, 2): "Contraria a segunda frase.",
        ("algum", 1, 2): "Contraria a segunda frase.",
    }
    erradas = [c for c in porques if porques[c] and c != conclusao and not vale_sempre((p1, p2), c, True) and c not in (p1, p2)]
    if not vale_sempre((p1, p2), conclusao, False) or len(erradas) < 4:
        raise Refazer
    perto = [c for c in erradas if {c[1], c[2]} == {0, 2}]
    resto = [c for c in erradas if c not in perto]
    s.shuffle(resto)
    escolhidas = (perto + resto)[:4]
    texto_certo = {
        "encaixe": f"{x} está dentro de {y}, que está dentro de {z}.", "separado": f"{x} está preso dentro de {y}, e {y} não encosta em {z}.",
        "pedaco": f"O {x} que é {y} vai junto para dentro de {z}.", "pedaco-fora": f"O {x} que é {y} fica fora de {z}.",
    }[forma]
    alts = embaralhadas(s, [Alternativa(diz(conclusao, nomes), True, texto_certo[0].upper() + texto_certo[1:])]
                        + [Alternativa(diz(c, nomes), False, porques[c]) for c in escolhidas])
    figura = {"tipo": "euler", "forma": forma, "nomes": tuple(nomes), "ate": 0}
    ops = [Opcao(f"o{i}", a.texto, "" if a.certa else a.porque) for i, a in enumerate(alts)]
    ops = [o for o, a in zip(ops, alts) if a.certa] + [o for o, a in zip(ops, alts) if not a.certa][:2]
    s.shuffle(ops)
    certa = next(o for o in ops if not o.porque)
    # duas regras velhas de silogismo, que a tabela de mundos confirma
    negativa, particular = p2[0] == "nenhum", p1[0] == "algum"
    atalho = ("Uma das frases é negativa, então a conclusão também é: corte as que só afirmam." if negativa
              else "As duas frases afirmam, então a conclusão também afirma: corte as que têm “nenhum” ou “não é”.")
    if particular:
        atalho += " E, como uma fala de “algum”, a conclusão fica em “algum”: corte “todo” e “nenhum”."

    def cai(t: str) -> bool:
        nega = t.startswith("Nenhum") or " não é " in t
        return nega != negativa or (particular and not t.startswith("Algum"))

    fim = Passo(pede="Olhe o desenho pronto. O que não pode falhar?", tipo="escolha", resposta=certa.chave, opcoes=tuple(ops),
                conta=certa.texto, porque=texto_certo[0].upper() + texto_certo[1:],
                empurrao="Tente imaginar um desenho em que a frase falha. Se conseguir, ela não serve.", mostra={"ate": 3})
    return Problema(
        f"Considere verdadeiras as frases:\n1. {diz(p1, nomes)}\n2. {diz(p2, nomes)}\nÉ correto concluir que:",
        (_passo_desenho(p1, nomes, s, {"ate": 1}), _passo_desenho(p2, nomes, s, {"ate": 2}), fim), alts, figura,
        "Desenhe os círculos. A resposta é o que vale em qualquer desenho possível.", atalho, cortar_frases(alts, cai),
    )
