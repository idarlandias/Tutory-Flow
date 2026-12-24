"""Trilha: ordem estrita das disciplinas, minimo semanal e o estado "dominado".

O rodizio intercala tudo. A trilha existe para quem tem menos tempo do que
materia: fecha uma disciplina antes de abrir a seguinte, e o que nao couber
e o FIM da lista. Estes testes seguram essa promessa.
"""
from __future__ import annotations

from datetime import date

from app.models import Assunto, Disciplina, Edital, Plano, TipoMeta
from app.services import trilha
from app.services.planner import (
    MODO_TRILHA,
    descontar_feito,
    eh_minimo,
    fila_em_trilha,
    fila_ponderada,
    gerar_plano,
)


def _edital_com_minimo(db) -> Edital:
    ed = Edital(nome="Trilha Teste", banca="X", data_prova=date(2026, 12, 31))
    a = Disciplina(edital=ed, nome="1. Primeira", peso=6, ordem=0)
    b = Disciplina(edital=ed, nome="2. Segunda", peso=3, ordem=1)
    m1 = Disciplina(edital=ed, nome="Minimo - Logica", peso=1, ordem=2)
    m2 = Disciplina(edital=ed, nome="Minimo - Informatica", peso=1, ordem=3)
    for i in range(4):
        db.add(Assunto(disciplina=a, nome=f"A{i}", ordem=i, horas_teoria=2))
        db.add(Assunto(disciplina=b, nome=f"B{i}", ordem=i, horas_teoria=2))
    for i in range(2):
        db.add(Assunto(disciplina=m1, nome=f"L{i}", ordem=i, horas_teoria=1))
        db.add(Assunto(disciplina=m2, nome=f"I{i}", ordem=i, horas_teoria=1))
    db.add_all([ed, a, b, m1, m2])
    db.commit()
    return ed


def _nomes(fila) -> list[str]:
    return [b.assunto.disciplina.nome for b in fila]


def test_so_o_prefixo_minimo_marca_disciplina_de_minimo(db):
    ed = _edital_com_minimo(db)
    marcadas = [d.nome for d in ed.disciplinas if eh_minimo(d)]
    assert marcadas == ["Minimo - Logica", "Minimo - Informatica"]


def test_trilha_fecha_uma_disciplina_antes_de_abrir_a_seguinte(db):
    ed = _edital_com_minimo(db)
    fila = fila_em_trilha(ed.disciplinas, minutos_semana=780, minimo_semanal=False)
    principais = [n for n in _nomes(fila) if not n.startswith("Minimo")]
    corte = principais.index("2. Segunda")
    assert set(principais[:corte]) == {"1. Primeira"}
    assert set(principais[corte:]) == {"2. Segunda"}, "a primeira voltou depois de a segunda abrir"


def test_o_rodizio_continua_intercalando(db):
    """A trilha e opcao nova; o modo de sempre nao pode ter mudado."""
    ed = _edital_com_minimo(db)
    nomes = _nomes(fila_ponderada(ed.disciplinas))
    assert nomes[:12].count("2. Segunda") >= 1, "o rodizio deveria misturar as disciplinas"


def test_sem_minimo_semanal_as_disciplinas_de_minimo_ficam_para_o_fim(db):
    ed = _edital_com_minimo(db)
    nomes = _nomes(fila_em_trilha(ed.disciplinas, minutos_semana=780, minimo_semanal=False))
    primeiro_minimo = next(i for i, n in enumerate(nomes) if n.startswith("Minimo"))
    assert all(n.startswith("Minimo") for n in nomes[primeiro_minimo:])


def test_minimo_semanal_espalha_cerca_de_uma_hora_por_disciplina_por_semana(db):
    ed = _edital_com_minimo(db)
    semana = 780
    fila = fila_em_trilha(ed.disciplinas, minutos_semana=semana, minimo_semanal=True)
    nomes = _nomes(fila)

    assert nomes[0] == "1. Primeira", "o plano comeca pela primeira disciplina da trilha"

    # olha a primeira semana de fila: tem minimo no meio, mas e minoria
    acumulado = 0
    na_semana = []
    for bloco in fila:
        if acumulado >= semana:
            break
        na_semana.append(bloco)
        acumulado += bloco.minutos
    do_minimo = sum(b.minutos for b in na_semana if eh_minimo(b.assunto.disciplina))
    assert 60 <= do_minimo <= 0.3 * semana + 60, f"{do_minimo} min de minimo na semana"

    # as duas disciplinas de minimo se revezam, nenhuma monopoliza
    primeiros = [n for n in nomes if n.startswith("Minimo")][:2]
    assert set(primeiros) == {"Minimo - Logica", "Minimo - Informatica"}

    # nada se perde: a fila tem os mesmos blocos, so em outra ordem
    assert len(fila) == len(fila_ponderada(ed.disciplinas))


def test_descontar_feito_tira_da_fila_o_que_ja_foi_estudado(db):
    ed = _edital_com_minimo(db)
    a0 = ed.disciplinas[0].assuntos[0]  # 2h de teoria = 2 blocos de 60 + exercicio
    fila = fila_em_trilha(ed.disciplinas, minutos_semana=780, minimo_semanal=False)
    antes = len(fila)

    # 90 min de teoria feitos: some um bloco inteiro e o outro cai para 30
    resto = descontar_feito(fila, {(a0.id, TipoMeta.TEORIA): 90})
    do_a0 = [b for b in resto if b.assunto.id == a0.id and b.tipo == TipoMeta.TEORIA]
    assert len(resto) == antes - 1
    assert [b.minutos for b in do_a0] == [30]
    # o exercicio nao foi feito, continua la
    assert any(b.assunto.id == a0.id and b.tipo == TipoMeta.EXERCICIO for b in resto)


def test_gerar_plano_em_trilha_comeca_pela_primeira_disciplina(db):
    ed = _edital_com_minimo(db)
    plano = Plano(
        edital_id=ed.id, edital=ed, nome="P", data_inicio=date(2026, 1, 5),
        minutos_seg=120, minutos_ter=120, minutos_qua=120, minutos_qui=120,
        minutos_sex=120, minutos_sab=180, minutos_dom=0, incluir_lei_seca=False,
    )
    db.add(plano)
    db.commit()
    metas, sobra = gerar_plano(plano, modo=MODO_TRILHA)
    assert not sobra
    primeiro_dia = [m for m in metas if m.data == date(2026, 1, 5)]
    assert {m.assunto.disciplina.nome for m in primeiro_dia} == {"1. Primeira"}


# ---------------------------------------------------------------- dominado
def test_dominado_exige_teoria_completa_e_oitenta_por_cento():
    e = trilha.estado_do_assunto
    assert e(0, 120, 0, 0) == trilha.NAO_INICIADO
    assert e(60, 120, 0, 0) == trilha.EM_ESTUDO
    assert e(120, 120, 0, 0) == trilha.FALTA_TREINAR
    # leu tudo e acertou 7 de 10: ainda nao domina
    assert e(120, 120, 7, 10) == trilha.REFORCAR
    assert e(120, 120, 8, 10) == trilha.DOMINADO
    # 100% em 5 questoes e amostra pequena demais para chamar de dominado
    assert e(120, 120, 5, 5) == trilha.FALTA_TREINAR
    # acertar tudo sem ter fechado a teoria tambem nao vale
    assert e(60, 120, 10, 10) == trilha.EM_ESTUDO
