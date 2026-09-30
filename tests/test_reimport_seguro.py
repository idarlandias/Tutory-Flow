"""Reimportar um seed nao pode apagar estudo em silencio.

`importar_edital(sobrescrever=True)` apaga o Edital, e `Plano.edital_id` tem
`ondelete=CASCADE`. Ou seja: reimportar levava junto o plano inteiro e todas
as metas concluidas, sem avisar. Com 3 metas feitas isso custa pouco; com
duzentas, custa meses.

Os testes aqui travam as tres defesas:

1. reimportar RECUSA quando ha progresso, em vez de destruir;
2. quem forca leva um snapshot do progresso de volta na mao, para nao
   depender de lembrar de fazer backup;
3. o snapshot sabe voltar para um plano novo, casando por NOME de assunto —
   porque o id do assunto muda a cada reimportacao.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from app.models import (
    Assunto,
    Disciplina,
    Edital,
    Meta,
    Plano,
    Sessao,
    StatusMeta,
    TipoMeta,
)
from app.services import seed as motor

SEED = """
edital:
  nome: "Concurso de Teste"
  data_prova: "2027-01-10"
  total_questoes: 10
  total_pontos: 10
  nota_minima: 5
disciplinas:
  - nome: "Materia A"
    peso: 1
    questoes: 10
    pontos: 10.0
    assuntos:
      - { nome: "Assunto Um", horas: 2 }
      - { nome: "Assunto Dois", horas: 1 }
"""


@pytest.fixture()
def seed_no_disco(tmp_path):
    caminho = tmp_path / "teste.yaml"
    caminho.write_text(SEED, encoding="utf-8")
    return caminho


@pytest.fixture()
def com_progresso(db, seed_no_disco):
    """Edital importado, com plano e duas metas concluidas."""
    edital = motor.importar_edital(db, seed_no_disco)
    plano = Plano(edital_id=edital.id, nome="P", data_inicio=date(2026, 9, 30))
    db.add(plano)
    db.commit()

    um = db.query(Assunto).filter(Assunto.nome == "Assunto Um").one()
    dois = db.query(Assunto).filter(Assunto.nome == "Assunto Dois").one()
    metas = [
        Meta(plano_id=plano.id, assunto_id=um.id, tipo=TipoMeta.TEORIA,
             data=date(2026, 9, 30), minutos=60, ordem=0,
             status=StatusMeta.CONCLUIDA, concluida_em=datetime(2026, 9, 30, 20, 0)),
        Meta(plano_id=plano.id, assunto_id=um.id, tipo=TipoMeta.TEORIA,
             data=date(2026, 10, 1), minutos=60, ordem=0),
        Meta(plano_id=plano.id, assunto_id=dois.id, tipo=TipoMeta.EXERCICIO,
             data=date(2026, 10, 1), minutos=45, ordem=1,
             status=StatusMeta.CONCLUIDA, concluida_em=datetime(2026, 10, 1, 20, 0)),
    ]
    db.add_all(metas)
    db.commit()
    db.add(Sessao(meta_id=metas[2].id, minutos=45, acertos=7, total_questoes=10))
    db.commit()
    return db, seed_no_disco, plano


def test_reimportar_recusa_quando_ha_progresso(com_progresso):
    db, caminho, _ = com_progresso
    with pytest.raises(motor.ProgressoEmRisco) as erro:
        motor.importar_edital(db, caminho, sobrescrever=True)
    # a mensagem tem que dizer QUANTO seria perdido e como prosseguir
    assert "2" in str(erro.value)
    assert "forcar" in str(erro.value)

    # e nada pode ter sido apagado pela tentativa
    assert db.query(Meta).filter(Meta.status == StatusMeta.CONCLUIDA).count() == 2


def test_reimportar_sem_progresso_segue_sem_atrito(db, seed_no_disco):
    """A trava so existe para proteger estudo. Sem estudo, nao atrapalha."""
    edital = motor.importar_edital(db, seed_no_disco)
    db.add(Plano(edital_id=edital.id, nome="P", data_inicio=date(2026, 9, 30)))
    db.commit()
    motor.importar_edital(db, seed_no_disco, sobrescrever=True)
    assert db.query(Edital).filter(Edital.nome == "Concurso de Teste").count() == 1


def test_forcar_devolve_o_snapshot_do_que_foi_apagado(com_progresso):
    db, caminho, _ = com_progresso
    snap = motor.snapshot_progresso(db, db.query(Edital).one())

    motor.importar_edital(db, caminho, sobrescrever=True, forcar=True)

    assert len(snap) == 2
    porassunto = {(x["assunto"], x["tipo"]) for x in snap}
    assert porassunto == {("Assunto Um", "TEORIA"), ("Assunto Dois", "EXERCICIO")}
    # o snapshot guarda o desempenho, nao so a marcacao
    exercicio = next(x for x in snap if x["tipo"] == "EXERCICIO")
    assert exercicio["acertos"] == 7 and exercicio["questoes"] == 10
    # e nao guarda id de assunto, que nao sobrevive a reimportacao
    assert "assunto_id" not in exercicio


def test_snapshot_volta_para_um_plano_novo(com_progresso):
    """O id do assunto muda na reimportacao; o nome nao. E por ele que volta."""
    db, caminho, _ = com_progresso
    snap = motor.snapshot_progresso(db, db.query(Edital).one())
    motor.importar_edital(db, caminho, sobrescrever=True, forcar=True)

    edital = db.query(Edital).one()
    novo = Plano(edital_id=edital.id, nome="Novo", data_inicio=date(2026, 10, 5))
    db.add(novo)
    db.commit()
    um = db.query(Assunto).filter(Assunto.nome == "Assunto Um").one()
    dois = db.query(Assunto).filter(Assunto.nome == "Assunto Dois").one()
    for i in range(2):
        db.add(Meta(plano_id=novo.id, assunto_id=um.id, tipo=TipoMeta.TEORIA,
                    data=date(2026, 10, 5) + timedelta(days=i), minutos=60, ordem=i))
    db.add(Meta(plano_id=novo.id, assunto_id=dois.id, tipo=TipoMeta.EXERCICIO,
                data=date(2026, 10, 7), minutos=45, ordem=0))
    db.commit()

    restaurados = motor.restaurar_progresso(db, novo, snap)
    assert restaurados == 2

    feitas = db.query(Meta).filter(
        Meta.plano_id == novo.id, Meta.status == StatusMeta.CONCLUIDA
    ).all()
    assert len(feitas) == 2
    # so o PRIMEIRO bloco do Assunto Um volta: era um de dois que estava feito
    teoria = [m for m in feitas if m.tipo == TipoMeta.TEORIA]
    assert len(teoria) == 1 and teoria[0].data == date(2026, 10, 5)
    # e o desempenho do exercicio volta junto, senao o painel mente
    exercicio = next(m for m in feitas if m.tipo == TipoMeta.EXERCICIO)
    assert exercicio.sessoes and exercicio.sessoes[0].acertos == 7


def test_restaurar_ignora_assunto_que_saiu_do_edital(com_progresso):
    """Retificacao pode excluir assunto. Restaurar nao pode estourar por isso."""
    db, caminho, _ = com_progresso
    snap = motor.snapshot_progresso(db, db.query(Edital).one())
    snap.append({"disciplina": "Materia A", "assunto": "Assunto Que Sumiu",
                 "tipo": "TEORIA", "blocos": 1, "minutos": 60,
                 "acertos": 0, "questoes": 0, "concluida_em": None})

    motor.importar_edital(db, caminho, sobrescrever=True, forcar=True)
    edital = db.query(Edital).one()
    novo = Plano(edital_id=edital.id, nome="Novo", data_inicio=date(2026, 10, 5))
    db.add(novo)
    db.commit()
    um = db.query(Assunto).filter(Assunto.nome == "Assunto Um").one()
    db.add(Meta(plano_id=novo.id, assunto_id=um.id, tipo=TipoMeta.TEORIA,
                data=date(2026, 10, 5), minutos=60, ordem=0))
    db.commit()

    assert motor.restaurar_progresso(db, novo, snap) == 1


def test_restaurar_duas_vezes_nao_dobra_o_progresso(com_progresso):
    """Restaurar e um comando que se roda na duvida ("sera que ja rodei?").

    Se ele marcar mais N blocos a cada execucao, inventa estudo que nao houve
    e o percentual de cobertura sobe sozinho — mentira que so aparece muito
    depois, quando a conta ja esta errada ha semanas.
    """
    db, caminho, _ = com_progresso
    snap = motor.snapshot_progresso(db, db.query(Edital).one())
    motor.importar_edital(db, caminho, sobrescrever=True, forcar=True)

    edital = db.query(Edital).one()
    novo = Plano(edital_id=edital.id, nome="Novo", data_inicio=date(2026, 10, 5))
    db.add(novo)
    db.commit()
    um = db.query(Assunto).filter(Assunto.nome == "Assunto Um").one()
    dois = db.query(Assunto).filter(Assunto.nome == "Assunto Dois").one()
    for i in range(4):
        db.add(Meta(plano_id=novo.id, assunto_id=um.id, tipo=TipoMeta.TEORIA,
                    data=date(2026, 10, 5) + timedelta(days=i), minutos=60, ordem=i))
    db.add(Meta(plano_id=novo.id, assunto_id=dois.id, tipo=TipoMeta.EXERCICIO,
                data=date(2026, 10, 9), minutos=45, ordem=0))
    db.commit()

    assert motor.restaurar_progresso(db, novo, snap) == 2
    # a segunda passada nao tem o que fazer, e nao pode fingir que tem
    assert motor.restaurar_progresso(db, novo, snap) == 0
    assert db.query(Meta).filter(
        Meta.plano_id == novo.id, Meta.status == StatusMeta.CONCLUIDA
    ).count() == 2
