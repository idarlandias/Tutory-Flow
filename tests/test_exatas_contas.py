"""Toda conta de "Matematica na mao", resolvida de novo por outro caminho.

O gerador monta a questao e a resposta juntas; se ele errar, erra nos dois
lugares. Por isso o juiz daqui so le o ENUNCIADO, como a pessoa le, e resolve
por conta propria. Na logica, monta todos os mundos possiveis com conjuntos.
"""
from __future__ import annotations

import re
from fractions import Fraction as F
from itertools import combinations, product

import pytest

from app.exatas import catalogo
from app.exatas.nucleo import NADA, REAIS, gerar, ler_numero, numero

SEMENTES = range(1, 301)
CHAVES = [h.chave for h in catalogo.TODAS]
NUM = r"\d+(?:\.\d{3})*(?:,\d+)?"


def _n(texto: str) -> list[F]:
    return [ler_numero(x) for x in re.findall(NUM, texto)]


# ------------------------------------------------ resolver so pelo enunciado
def _duas(texto):
    return _n(texto)[:2]


def _parte(t):
    total, por = _duas(t)
    return total * por / 100


def _desconto(t):
    total, por = _duas(t)
    return total - total * por / 100


def _aumento(t):
    total, por = _duas(t)
    return total + total * por / 100


def _que_porcento(t):
    total, parte = _duas(t)
    return parte / total * 100


def _antes(t):
    pago, por = _duas(t)
    return next(x for x in (F(i, 2) for i in range(1, 20001)) if x * (100 - por) == pago * 100)


def _seguidos(t):
    preco, sobe, desce = _n(t)[:3]
    return preco * (100 + sobe) / 100 * (100 - desce) / 100


def _direta(t):
    a, x, b = _n(t)[:3]
    if "Uma equipe aborda" in t:  # "aborda 45 veiculos em 3 horas"
        a, x = x, a
    return x / a * b


def _inversa(t):
    x, y, z = _n(t)[:3]
    if "ração" in t:  # "dura 8 dias para 7 caes"
        return x * y / z
    return x * y / z


def _conjuntos(t):
    n, a, b, ambos = _n(t)[:4]
    dentro = {*range(int(a)), *range(int(a - ambos), int(a - ambos + b))}
    return F(n - len(dentro)) if "nenhum d" in t.split(".")[-1] else F(len(dentro) - ambos)


def _os_dois(t):
    n, a, b, fora = _n(t)[:4]
    return next(F(m) for m in range(int(min(a, b)) + 1) if a + b - m + fora == n)


def _media(t):
    valores = _n(t.split("fez")[1])
    return sum(valores) / len(valores)


def _repartir(t):
    total = _n(t)[0]
    vezes = next((v for nome, v in (("dobro", 2), ("triplo", 3), ("quádruplo", 4)) if nome in t), None)
    pares = [(a, total - a) for a in range(int(total) + 1)]
    a, b = next((a, b) for a, b in pares if (a == vezes * b and b if vezes else a == b + _n(t)[1]))
    return F(a if "a equipe A?" in t else b)


def _termo(t):
    _, primeiro, soma, dia = _n(t)[:4]
    for _ in range(int(dia) - 1):
        primeiro += soma
    return primeiro


POR_NUMERO = {
    "parte": _parte, "desconto": _desconto, "aumento": _aumento, "que-porcento": _que_porcento, "antes": _antes,
    "seguidos": _seguidos, "direta": _direta, "inversa": _inversa, "conjuntos": _conjuntos, "os-dois": _os_dois,
    "media": _media, "repartir": _repartir, "termo-distante": _termo,
}


@pytest.mark.parametrize("chave", list(POR_NUMERO))
def test_conta_bate_com_a_resolvida_so_pelo_enunciado(chave):
    for semente in SEMENTES:
        p = gerar(catalogo.POR_CHAVE[chave].gerador, semente)
        certa = next(a for a in p.alternativas if a.certa)
        assert certa.valor == POR_NUMERO[chave](p.enunciado), (semente, p.enunciado, certa.texto)
        assert ler_numero(certa.texto) == certa.valor, certa.texto


# --------------------------------------------------------------- sequencias
def _padroes(v: list[int]) -> set[int]:
    """O proximo termo em cada padrao simples que serve para a sequencia toda."""
    saida = set()
    d = [b - a for a, b in zip(v, v[1:])]
    if len(set(d)) == 1:
        saida.add(v[-1] + d[0])
    if all(a * v[1] == b * v[0] for a, b in zip(v, v[1:])):
        saida.add(v[-1] * v[1] // v[0])
    dd = [b - a for a, b in zip(d, d[1:])]
    if len(dd) >= 2 and len(set(dd)) == 1:
        saida.add(v[-1] + d[-1] + dd[0])
    fila, outra = v[::-1][1::2][::-1], v[::-1][0::2][::-1]
    pulos = [{b - a for a, b in zip(x, x[1:])} for x in (fila, outra)]
    if len(fila) >= 3 and all(len(p) == 1 for p in pulos):
        saida.add(fila[-1] + pulos[0].pop())
    return saida


def test_sequencia_so_tem_uma_saida_e_e_a_marcada():
    tipos = set()
    for semente in range(1, 1501):
        p = gerar(catalogo.POR_CHAVE["sequencia"].gerador, semente)
        certa = next(a.texto for a in p.alternativas if a.certa)
        termos = re.search(r"sequência: (.+?), \.\.\.", p.enunciado).group(1).split(", ")
        letras = termos[0].isalpha()
        tipos.add(letras)
        v = [ord(x) - 64 for x in termos] if letras else [int(ler_numero(x)) for x in termos]
        esperado = ord(certa) - 64 if letras else int(ler_numero(certa))
        assert _padroes(v) == {esperado}, (p.enunciado, certa, _padroes(v))
    assert tipos == {True, False}


def test_calendario_andando_dia_por_dia():
    semana = ["domingo", "segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado"]
    for semente in SEMENTES:
        p = gerar(catalogo.POR_CHAVE["calendario"].gerador, semente)
        hoje, dias = re.search(r"Hoje é ([\w-]+)\. Daqui a (\d+) dias", p.enunciado).groups()
        dia = semana.index(hoje)
        for _ in range(int(dias)):
            dia = 0 if dia == 6 else dia + 1
        assert next(a.texto for a in p.alternativas if a.certa).lower() == semana[dia], p.enunciado


# ------------------------------------------------------------------- logica
def _le_grupo(frase: str):
    m = re.fullmatch(r"(Todo|Nenhum|Algum) (\w+) (não )?é (\w+)\.?", frase)
    assert m, frase
    return m.group(1) + (" nao" if m.group(3) else ""), m.group(2), m.group(4)


def _vale(frase: str, grupos: dict[str, set]) -> bool:
    tipo, a, b = _le_grupo(frase)
    x, y = grupos[a], grupos[b]
    return {"Todo": x <= y, "Nenhum": not x & y, "Algum": bool(x & y), "Algum nao": bool(x - y)}[tipo]


def _mundos(nomes, gente):
    """Todo jeito de por `gente` pessoas nos grupos, com grupo nenhum vazio."""
    partes = [set(c) for k in range(1, gente + 1) for c in combinations(range(gente), k)]
    for escolha in product(partes, repeat=len(nomes)):
        yield dict(zip(nomes, escolha))


def test_todo_algum_so_a_certa_e_obrigatoria():
    vistos = set()
    for semente in range(1, 161):
        p = gerar(catalogo.POR_CHAVE["todo-algum"].gerador, semente)
        premissas = re.findall(r"^\d\. (.+)$", p.enunciado, re.M)
        nomes = sorted({n for f in premissas for n in _le_grupo(f)[1:]})
        assert len(premissas) == 2 and len(nomes) == 3
        possiveis = [m for m in _mundos(nomes, 3) if all(_vale(f, m) for f in premissas)]
        assert possiveis, "premissas impossiveis juntas"
        for a in p.alternativas:
            assert all(_vale(a.texto, m) for m in possiveis) == a.certa, (p.enunciado, a.texto)
        vistos.add(tuple(_le_grupo(f)[0] for f in premissas))
    assert len(vistos) == 4


def test_negar_todo_algum_nenhum_e_o_contrario_em_todo_mundo():
    for semente in SEMENTES:
        p = gerar(catalogo.POR_CHAVE["nega-todo"].gerador, semente)
        frase = re.search("“(.+)”", p.enunciado).group(1)
        nomes = _le_grupo(frase)[1:]
        for a in p.alternativas:
            contrario = all(_vale(a.texto, m) != _vale(frase, m) for m in _mundos(nomes, 3))
            assert contrario == a.certa, (frase, a.texto)


def _le_frase(frase: str):
    """Texto -> funcao de (fatos verdadeiros). Um "nao" na parte inverte."""
    f = frase.rstrip(".")
    f = f[0].lower() + f[1:]

    def parte(t):
        t = t.strip()
        return (t.replace("não ", "", 1), "não " not in t)

    m = re.fullmatch(r"se (.+), então (.+)", f)
    if m:
        a, b = parte(m.group(1)), parte(m.group(2))
        return (a, b), lambda x, y: not x or y
    for liga, faz in ((" ou ", lambda x, y: x or y), (" e ", lambda x, y: x and y)):
        if liga in f:
            a, b = map(parte, f.split(liga))
            return (a, b), faz
    raise AssertionError(frase)


def _resultado(frase: str, mundo: dict[str, bool]) -> bool:
    (a, b), faz = _le_frase(frase)
    return bool(faz(mundo[a[0]] == a[1], mundo[b[0]] == b[1]))


@pytest.mark.parametrize("chave,igual", [("nega-e-ou", False), ("nega-se", False), ("equivale-se", True)])
def test_negacao_e_equivalencia_pela_tabela_verdade(chave, igual):
    for semente in SEMENTES:
        p = gerar(catalogo.POR_CHAVE[chave].gerador, semente)
        frase = re.search("“(.+?)”", p.enunciado).group(1)
        fatos = [x[0] for x in _le_frase(frase)[0]]
        mundos = [dict(zip(fatos, v)) for v in product((True, False), repeat=2)]
        for a in p.alternativas:
            assert set(x[0] for x in _le_frase(a.texto)[0]) == set(fatos), a.texto
            bate = all((_resultado(a.texto, m) == _resultado(frase, m)) == igual for m in mundos)
            assert bate == a.certa, (frase, a.texto)


# ------------------------------------------------------- vale para toda conta
def _calcula(conta: str) -> F:
    """ "2 × 10% + 5" -> valor. So + - × ÷ e "a% de b"."""
    t = conta.replace("R$ ", "")
    t = re.sub(rf"({NUM})% de ({NUM})", lambda m: f"({m[1]}×{m[2]}÷100)", t).replace("%", "")
    fichas = re.findall(rf"{NUM}|[-+×÷()]", t)
    assert "".join(fichas) == re.sub(r"\s", "", t), f"nao entendi a conta: {conta}"
    py = "".join({"×": "*", "÷": "/"}.get(x, x if x in "+-()" else f"F('{ler_numero(x)}')") for x in fichas)
    return eval(py, {"F": F})  # noqa: S307 - so numeros e sinais, conferido acima


@pytest.mark.parametrize("chave", CHAVES)
def test_cada_passo_fecha_e_cada_errada_tem_motivo(chave):
    contas = 0
    for semente in SEMENTES:
        p = gerar(catalogo.POR_CHAVE[chave].gerador, semente)
        assert p == gerar(catalogo.POR_CHAVE[chave].gerador, semente), "a semente tem de dar a mesma conta"
        assert len(p.alternativas) == 5 and sum(a.certa for a in p.alternativas) == 1
        assert len({a.texto for a in p.alternativas}) == 5
        assert all(len(a.porque) > 8 for a in p.alternativas), p.alternativas
        assert p.regra and (p.atalho or not p.cortadas)
        # o atalho corta alguma coisa so quando pode, e nunca a certa
        assert not any(p.alternativas[i].certa for i in p.cortadas)
        assert len(p.cortadas) < 5
        for passo in p.passos:
            assert passo.pede and passo.conta and passo.porque and passo.empurrao, passo
            if passo.tipo == "numero":
                if " = " in passo.conta:
                    conta, deu = passo.conta.rsplit(" = ", 1)
                    assert _calcula(conta) == ler_numero(deu), passo.conta
                    # quase sempre a resposta e o resultado; "14 × 7 = 98" responde 14 semanas
                    assert passo.resposta == ler_numero(deu) or passo.resposta == _n(conta)[0], passo
                    contas += 1
                assert passo.resposta not in passo.erros, passo
                assert all(passo.erros.values())
            else:
                chaves = [o.chave for o in passo.opcoes]
                certas = {passo.resposta} if passo.tipo == "escolha" else set(passo.resposta)
                assert len(set(chaves)) == len(chaves) and certas and certas <= set(chaves)
                assert all(o.porque for o in passo.opcoes if o.chave not in certas), passo
                assert len({o.texto for o in passo.opcoes}) == len(chaves)
        ultimo = p.passos[-1]
        certa = next(a for a in p.alternativas if a.certa)
        if ultimo.tipo == "numero" and certa.valor is not None:
            assert ultimo.resposta == certa.valor, "o ultimo passo tem de dar a resposta"
        if p.palpite:
            assert p.palpite.minimo <= p.palpite.certo <= p.palpite.maximo
    if chave in POR_NUMERO:
        assert contas >= len(SEMENTES)


@pytest.mark.parametrize("chave", CHAVES)
def test_texto_sem_resto_de_codigo_nem_plural_quebrado(chave):
    for semente in range(1, 121):
        p = gerar(catalogo.POR_CHAVE[chave].gerador, semente)
        textos = [p.enunciado, p.regra, p.atalho]
        textos += [x for a in p.alternativas for x in (a.texto, a.porque)]
        textos += [x for s in p.passos for x in (s.pede, s.conta, s.porque, s.empurrao, *s.erros.values(), *(o.texto for o in s.opcoes), *(o.porque for o in s.opcoes))]
        for t in textos:
            assert not re.search(r"Fraction|None|\{|\}|  |—|\d\.\d{1,2}\b(?!\d)|\.\.|,,| ,", t.replace(", ...", "").replace("...", "")), t
            assert not re.search(r"(?<![\d.,])1 (?:veículos|viaturas|cones|alunos|multas|agentes|moradores|candidatos|autos|dias|horas)\b", t), t


def test_numero_nunca_arredonda_calado():
    assert numero(F(2501, 4)) == "625,25" and numero(F(1251, 2), 2) == "625,50" and numero(1234567) == "1.234.567"
    with pytest.raises(ValueError):
        numero(F(1, 3))
    assert REAIS(F(5, 2)) == "R$ 2,50" and NADA(7) == "7"


@pytest.mark.parametrize("texto,valor", [
    ("R$ 1.250,50", F(125050, 100)), ("1250.5", F(2501, 2)), ("35%", 35), ("1.200", 1200), (" 24 veículos", 24),
    ("0,5", F(1, 2)), ("", None), ("abc", None), ("-", None), ("1,2,3", None), ("9" * 40, None),
])
def test_ler_o_que_se_digita_no_celular(texto, valor):
    assert ler_numero(texto) == valor
