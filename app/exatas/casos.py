"""A maquina dos casos: negacao e equivalencia sem decorar tabela.

A frase vira uma regra de fiscalizacao, e a pessoa toca nos carros que QUEBRAM
a regra. Negar e dizer exatamente isso. Cada frase nasce de uma formula, e o
texto e a tabela saem da mesma formula: nao ha como um contradizer o outro.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from itertools import product

from app.exatas.circulos import GRUPOS, _mundos, diz, vale
from app.exatas.nucleo import Alternativa, Opcao, Passo, Problema, Refazer, cortar_frases, embaralhadas


@dataclass(frozen=True)
class Fato:
    sim: str
    nao: str
    marca: str  # etiqueta curta no desenho


# formula: ("p",), ("q",), ("nao", f), ("e", f, g), ("ou", f, g), ("se", f, g)
P, Q = ("p",), ("q",)


def nao(f):
    return f[1] if f[0] == "nao" else ("nao", f)


def verdade(f, p: bool, q: bool) -> bool:
    tipo = f[0]
    if tipo == "p":
        return p
    if tipo == "q":
        return q
    if tipo == "nao":
        return not verdade(f[1], p, q)
    a, b = verdade(f[1], p, q), verdade(f[2], p, q)
    return (a and b) if tipo == "e" else (a or b) if tipo == "ou" else (not a or b)


CASOS = tuple(product((True, False), repeat=2))  # VV, VF, FV, FF


def tabela(f) -> tuple[bool, ...]:
    return tuple(verdade(f, p, q) for p, q in CASOS)


def escreve(f, fatos: tuple[Fato, Fato], ponto=True) -> str:
    def parte(g):
        negada = g[0] == "nao"
        fato = fatos[0] if (g[1] if negada else g)[0] == "p" else fatos[1]
        return fato.nao if negada else fato.sim

    tipo = f[0]
    if tipo == "e":
        texto = f"{parte(f[1])} e {parte(f[2])}"
    elif tipo == "ou":
        texto = f"{parte(f[1])} ou {parte(f[2])}"
    elif tipo == "se":
        texto = f"se {parte(f[1])}, então {parte(f[2])}"
    else:
        texto = parte(f)
    return texto[0].upper() + texto[1:] + ("." if ponto else "")


JUNTOS = (
    (Fato("o farol está aceso", "o farol não está aceso", "Farol aceso"), Fato("o cinto está afivelado", "o cinto não está afivelado", "Cinto")),
    (Fato("a placa está legível", "a placa não está legível", "Placa legível"), Fato("o pneu está bom", "o pneu não está bom", "Pneu bom")),
    (Fato("o agente está fardado", "o agente não está fardado", "Fardado"), Fato("o rádio está ligado", "o rádio não está ligado", "Rádio ligado")),
    (Fato("a viatura está limpa", "a viatura não está limpa", "Limpa"), Fato("o tanque está cheio", "o tanque não está cheio", "Tanque cheio")),
)
REGRAS = (
    (Fato("o veículo é uma moto", "o veículo não é uma moto", "É moto"), Fato("o condutor usa capacete", "o condutor não usa capacete", "Capacete")),
    (Fato("o agente está de serviço", "o agente não está de serviço", "De serviço"), Fato("ele usa o colete", "ele não usa o colete", "Colete")),
    (Fato("o alarme toca", "o alarme não toca", "Alarme toca"), Fato("a equipe sai", "a equipe não sai", "Equipe sai")),
    (Fato("o candidato chega atrasado", "o candidato não chega atrasado", "Atrasado"), Fato("ele fica de fora", "ele não fica de fora", "Fica de fora")),
)
CHAVES = ("vv", "vf", "fv", "ff")


def _casos(fatos, f, s) -> tuple[Opcao, ...]:
    """Os quatro casos possiveis. `porque` so nos que NAO quebram a frase."""
    a, b = fatos
    saida = []
    for (p, q), chave in zip(CASOS, CHAVES):
        porque = ""
        if verdade(f, p, q):
            if f[0] == "se" and not p:
                porque = f"A regra só cobra quando {a.sim}. Aqui {a.nao}: ela não foi quebrada."
            elif f[0] == "se":
                porque = "Aqui a regra foi cumprida."
            elif f[0] == "ou":
                porque = "Para o “ou”, basta uma parte ser verdade. Aqui ela existe."
            else:
                porque = "Aqui as duas partes são verdade: a frase vale."
        saida.append(Opcao(chave, f"{a.sim if p else a.nao} e {b.sim if q else b.nao}", porque, ((a.marca, p), (b.marca, q))))
    s.shuffle(saida)
    return tuple(saida)


def _passo_casos(f, fatos, s) -> Passo:
    ops = _casos(fatos, f, s)
    quebra = frozenset(c for c, v in zip(CHAVES, tabela(f)) if not v)
    como = {"e": "Para o “e” valer, as duas partes têm de ser verdade. Falhou uma, falhou a frase.",
            "ou": "O “ou” só falha quando as duas partes falham.",
            "se": "O “se, então” só falha em um caso: a primeira parte acontece e a segunda não."}[f[0]]
    certos = [o for o in ops if o.chave in quebra]
    return Passo(
        pede="Toque em todos os casos em que a frase é FALSA." if len(quebra) > 1 else "Só um destes casos torna a frase FALSA. Qual?",
        tipo="toque", resposta=quebra, opcoes=ops, conta="A frase falha quando: " + "; ou ".join(o.texto for o in certos) + ".", porque=como,
        empurrao="Leia a frase como regra de fiscalização e procure quem a quebra.", mostra={"quebra": quebra},
    )


def _figura(f, fatos, s_ops) -> dict:
    return {"tipo": "casos", "casos": tuple((o.chave, o.marcas) for o in s_ops), "quebra": None}


def _monta(s, f, certa, erradas, fatos, enunciado, pede, regra, porque_certa, atalho, cai) -> Problema:
    """`erradas`: (formula, motivo). Descarta sozinha a que por acaso equivale a certa."""
    alvo = tabela(certa)
    boas, vistas = [], {tabela(certa) and escreve(certa, fatos)}
    for g, motivo in erradas:
        texto = escreve(g, fatos)
        if tabela(g) != alvo and texto not in vistas:
            vistas.add(texto)
            boas.append(Alternativa(texto, False, motivo))
    if len(boas) < 4:
        raise Refazer
    alts = embaralhadas(s, [Alternativa(escreve(certa, fatos), True, porque_certa), *boas[:4]])
    passo = _passo_casos(f, fatos, s)
    ops = [Opcao(f"o{i}", a.texto, "" if a.certa else a.porque) for i, a in enumerate(alts)]
    tres = [o for o in ops if not o.porque] + [Opcao(o.chave, o.texto, o.porque) for o in ops if o.texto in {b.texto for b in boas[:2]}]
    s.shuffle(tres)
    certo = next(o for o in tres if not o.porque)
    fim = Passo(pede=pede, tipo="escolha", resposta=certo.chave, opcoes=tuple(tres), conta=certo.texto, porque=porque_certa,
                empurrao="Teste a frase nos casos que você marcou.")
    return Problema(enunciado, (passo, fim), alts, _figura(f, fatos, passo.opcoes), regra, atalho, cortar_frases(alts, cai))


def nega_e_ou(s: random.Random) -> Problema:
    fatos = s.choice(JUNTOS)
    tipo, outro = s.choice((("e", "ou"), ("ou", "e")))
    a, b = s.choice(((P, Q), (P, nao(Q)), (P, Q)))
    f, certa = (tipo, a, b), (outro, nao(a), nao(b))
    erradas = [
        ((tipo, nao(a), nao(b)), f"Negou as partes e deixou o “{tipo}”. Na negação, “{tipo}” vira “{outro}”."),
        ((outro, a, b), f"Trocou o “{tipo}” por “{outro}” e esqueceu de negar as partes."),
        ((tipo, nao(a), b), "Negou só a primeira parte."),
        ((tipo, a, nao(b)), "Negou só a segunda parte."),
        (("se", a, nao(b)), "Virou “se, então”. Negar não cria condição."),
    ]
    return _monta(s, f, certa, erradas, fatos, f"A negação de “{escreve(f, fatos, False)}” é:", "Qual frase diz exatamente isso, nem mais nem menos?",
                  "Negar “e” e “ou”: negue as duas partes e troque um pelo outro.",
                  "Basta uma parte falhar para a frase cair: por isso “ou”." if tipo == "e" else "Só cai se as duas falharem: por isso “e”.",
                  f"Negou “{tipo}”? Procure o “{outro}”. O que ficou com “{tipo}”{' ou com “se”' if tipo == 'ou' else ''} já cai.",
                  lambda t: t.startswith("Se ") or f" {outro} " not in t)


def nega_se(s: random.Random) -> Problema:
    fatos = s.choice(REGRAS)
    f = ("se", P, Q)
    erradas = [
        (("se", nao(P), nao(Q)), "Negou as duas pontas e manteve o “se”. Isso é outra regra, não a quebra desta."),
        (("se", P, nao(Q)), "A negação de um “se” não é outro “se”. É um caso concreto, com “e”."),
        (("e", nao(P), nao(Q)), "Aqui a regra nem foi cobrada. Quem a quebra cumpre a primeira parte."),
        (("se", nao(Q), nao(P)), "Essa frase diz o mesmo que a original. Não é a negação."),
        (("e", nao(P), Q), "Quem quebra a regra faz a primeira parte e não faz a segunda."),
    ]
    s.shuffle(erradas)
    return _monta(s, f, ("e", P, nao(Q)), erradas, fatos, f"A negação de “{escreve(f, fatos, False)}” é:", "Qual frase descreve quem quebrou a regra?",
                  "Negar “se A, então B”: A acontece E B não. O “se” some.", "É o único caso que quebra a regra: a primeira parte acontece e a segunda não.",
                  "A negação de um “se, então” não começa com “se”. Corte essas antes de ler o resto.", lambda t: t.startswith("Se "))


def equivale_se(s: random.Random) -> Problema:
    fatos = s.choice(REGRAS)
    f = ("se", P, Q)
    certa, porque = s.choice((
        (("se", nao(Q), nao(P)), "Se a segunda parte não aconteceu, a primeira também não pode ter acontecido."),
        (("ou", nao(P), Q), "Ou a regra não foi cobrada, ou foi cumprida. Falha no mesmo caso único."),
    ))
    erradas = [
        (("se", nao(P), nao(Q)), "Negou sem inverter. A regra não diz nada sobre quem está fora dela."),
        (("se", Q, P), "Inverteu sem negar. A segunda parte pode acontecer por outro motivo."),
        (("e", P, nao(Q)), "Essa é a negação, o contrário da frase."),
        (("se", nao(Q), P), "Negou só um lado."),
        (("e", P, Q), "Trocou a condição por uma afirmação. O “se” não diz que a primeira parte acontece."),
    ]
    return _monta(s, f, certa, erradas, fatos, f"A frase “{escreve(f, fatos, False)}” é logicamente equivalente a:",
                  "Qual outra frase falha nesse mesmo caso, e só nele?",
                  "“Se A, então B” é igual a: “se não B, então não A”, ou “não A ou B”. Inverta e negue os dois.", porque,
                  "Frase com “e” afirma as duas partes, e o “se” não afirma nenhuma. Alternativa com “e” não é equivalente.", lambda t: " e " in t)


# ------------------------------------------------------ nega todo, algum
OPOSTAS = {"todo": "algum nao", "algum nao": "todo", "nenhum": "algum", "algum": "nenhum"}


def negacao_de_todo(frase) -> tuple[str, int, int]:
    return (OPOSTAS[frase[0]], frase[1], frase[2])


def tabela_de_grupos(frase) -> tuple[bool, ...]:
    """A frase em cada mundo possivel de dois grupos."""
    return tuple(vale(frase, mundo) for mundo in _mundos(2))


def nega_todo(s: random.Random) -> Problema:
    nomes = s.sample(GRUPOS, 2)
    a, b = nomes
    tipo = s.choice(tuple(OPOSTAS))
    frase, certa = (tipo, 0, 1), (OPOSTAS[tipo], 0, 1)
    derruba = {
        "todo": (f"um {a} que não seja {b}", "so_a"), "nenhum": (f"um {a} que seja {b}", "ambos"),
        "algum": (f"que não existe {a} que seja {b}", "ambos"), "algum nao": (f"que não escapa {a} nenhum: todos são {b}", "so_a"),
    }
    motivos = {
        ("todo", "nenhum"): "Exagerou. Para derrubar “todo” basta um caso, não precisa ser nenhum.",
        ("todo", "algum"): "Essa pode ser verdade junto com a original. Negação não convive com ela.",
        ("nenhum", "todo"): "Exagerou. Para derrubar “nenhum” basta um caso, não precisa ser todos.",
        ("nenhum", "algum nao"): "Essa pode ser verdade junto com a original.",
        ("algum", "algum nao"): "As duas podem ser verdade ao mesmo tempo: uns são, outros não.",
        ("algum", "todo"): "“Todo” não derruba “algum”: vai na mesma direção.",
        ("algum nao", "algum"): "As duas podem ser verdade ao mesmo tempo: uns são, outros não.",
        ("algum nao", "nenhum"): "“Nenhum” não derruba “algum não é”: vai na mesma direção.",
    }
    inverso = f"Trocou os grupos de lugar. A frase fala de {a}, não de {b}."
    candidatas = [((t, 0, 1), motivos[tipo, t]) for t in OPOSTAS if (tipo, t) in motivos]
    candidatas += [((OPOSTAS[tipo], 1, 0), inverso)] if OPOSTAS[tipo] in ("algum nao", "todo") else []
    candidatas += [(("todo", 1, 0), inverso), (("algum nao", 1, 0), inverso)]
    boas = []
    for g, motivo in candidatas:
        if tabela_de_grupos(g) != tabela_de_grupos(certa) and diz(g, nomes) not in {x.texto for x in boas}:
            boas.append(Alternativa(diz(g, nomes), False, motivo))
    boas.append(Alternativa(diz(frase, nomes).replace(".", ", com certeza."), False, "Repetiu a frase. Negar é dizer o que a torna falsa."))
    if len(boas) < 4:
        raise Refazer
    extra = "" if tipo in ("todo", "nenhum") else " Aqui é preciso olhar todos."
    alts = embaralhadas(s, [Alternativa(diz(certa, nomes), True, f"É o que basta para a frase ser falsa.{extra}"), *boas[:4]])
    ops = [Opcao(k, "Achar " + v[0] if k in ("todo", "nenhum") else "Mostrar " + v[0], "" if k == tipo else "Isso não derruba esta frase. Leia de novo o que ela garante.")
           for k, v in derruba.items()]
    s.shuffle(ops)
    primeiro = Passo(pede=f"Alguém jura: “{diz(frase, nomes)}” O que você faz para provar que é mentira?", tipo="escolha", resposta=tipo, opcoes=tuple(ops),
                     conta=next(o.texto for o in ops if o.chave == tipo) + ".",
                     porque="Um caso só já derruba “todo” e “nenhum”." if tipo in ("todo", "nenhum") else "Para derrubar “algum”, um caso não basta: tem de valer para todos.",
                     empurrao="Imagine a cena: o que você teria de encontrar?",
                     mostra={derruba[tipo][1]: "um basta" if tipo in ("todo", "nenhum") else "vazio"})
    tres = [Opcao(f"o{i}", x.texto, "" if x.certa else x.porque) for i, x in enumerate(alts)]
    tres = [o for o in tres if not o.porque] + [o for o in tres if o.porque and o.texto in {x.texto for x in boas[:2]}]
    s.shuffle(tres)
    certo = next(o for o in tres if not o.porque)
    fim = Passo(pede="Que frase diz isso?", tipo="escolha", resposta=certo.chave, opcoes=tuple(tres), conta=certo.texto,
                porque="A negação é verdadeira exatamente quando a original é falsa.", empurrao="Escolha a que diz só o que você precisou encontrar.")
    figura = {"tipo": "circulos", "nomes": (a, b), "total": "", "so_a": "", "ambos": "", "so_b": "", "nenhum": ""}
    return Problema(f"A negação de “{diz(frase, nomes)[:-1]}” é:", (primeiro, fim), alts, figura,
                    "“Todo” cai com um que não. “Nenhum” cai com um que sim. Não pule de “todo” para “nenhum”.",
                    f"“Todo” e “nenhum” se negam com “algum”, e “algum” se nega com “todo” ou “nenhum”. {'Só fica o que começa com “algum”' if tipo in ('todo', 'nenhum') else 'O que começa com “algum” já cai'}.",
                    cortar_frases(alts, lambda t: t.startswith("Algum") != (tipo in ("todo", "nenhum"))))
