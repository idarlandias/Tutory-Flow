"""Comandos de scripts/concurso.py.

O que importa aqui e o que protege o usuario: nao apagar historico de estudo
sem aviso, nao deixar o modelo virar edital, e o `conferir` realmente reclamar
quando o seed esta errado — se ele nunca reclama, nao serve para nada.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
import yaml

from app.config import BASE_DIR
from app.database import Base, SessionLocal, engine
from app.models import Edital, Meta, Plano, StatusMeta
from app.services.seed import importar_pasta
from scripts import concurso

SEED = Path(BASE_DIR) / "seeds" / "consulpam-2026-jaguaribe-amt.yaml"


@pytest.fixture()
def banco():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    concurso.main(["importar", str(SEED)])
    yield
    Base.metadata.drop_all(engine)


def test_modelo_nao_vira_edital(banco):
    """_MODELO.yaml existe para ser copiado. Se o boot o importasse, o usuario
    teria um concurso fantasma com data de prova "AAAA-MM-DD"."""
    with SessionLocal() as db:
        importar_pasta(db, Path(BASE_DIR) / "seeds")
        nomes = [e.nome for e in db.query(Edital).all()]
    assert not any("Cidade/UF" in n or "AAAA" in n for n in nomes)


def test_modelo_e_um_yaml_valido_e_completo():
    """De nada adianta um modelo que nao carrega ou que perdeu uma secao."""
    dados = yaml.safe_load((Path(BASE_DIR) / "seeds" / "_MODELO.yaml").read_text(encoding="utf-8"))
    assert {"edital", "disciplinas", "cronograma"} <= set(dados)
    assert sum(d["questoes"] for d in dados["disciplinas"]) == dados["edital"]["total_questoes"]
    assert sum(d["pontos"] for d in dados["disciplinas"]) == dados["edital"]["total_pontos"]


def test_plano_gera_e_cobre_todos_os_assuntos(banco, capsys):
    assert concurso.main([
        "plano", "--edital", "Jaguaribe", "--nome", "Teste",
        "--inicio", "2026-09-15", "--limite", "2026-11-24",
        "--semana", "210,210,210,210,210,240,120",
    ]) == 0
    saida = capsys.readouterr().out
    assert "sobra 0" in saida
    assert concurso.main(["conferir"]) == 0


def test_plano_com_revisao_guarda_lugar_e_diz_o_que_nao_cabe(banco, capsys):
    """O mesmo plano do teste acima, agora contando o tempo das revisoes:
    151h de materia nova mais tres revisoes por bloco nao cabem em 235h. O
    comando tem de dizer isso em vez de prometer cobertura total."""
    assert concurso.main([
        "plano", "--edital", "Jaguaribe", "--nome", "Com revisao",
        "--inicio", "2026-09-15", "--limite", "2026-11-24",
        "--semana", "210,210,210,210,210,240,120", "--revisao", "completa",
    ]) == 0
    completa = capsys.readouterr().out
    assert "NAO COUBERAM" in completa

    assert concurso.main([
        "plano", "--edital", "Jaguaribe", "--nome", "Enxuto",
        "--inicio", "2026-09-15", "--limite", "2026-11-24",
        "--semana", "210,210,210,210,210,240,120", "--revisao", "enxuta",
    ]) == 0
    enxuta = capsys.readouterr().out

    def de_fora(saida: str) -> int:
        if "NAO COUBERAM" not in saida:
            return 0
        return int(saida.split("NAO COUBERAM")[1].split()[0])

    assert de_fora(enxuta) < de_fora(completa), "a revisao enxuta tem de caber mais"
    with SessionLocal() as db:
        plano = db.query(Plano).filter(Plano.nome == "Enxuto").one()
        assert plano.opcoes.revisao == "enxuta"


def test_plano_avisa_quando_nao_cabe(banco, capsys):
    """Meia hora por dia nao cabe 151h. O comando tem que DIZER isso, nao
    entregar um plano pela metade em silencio."""
    concurso.main([
        "plano", "--edital", "Jaguaribe", "--nome", "Apertado",
        "--inicio", "2026-09-15", "--limite", "2026-09-30",
        "--semana", "30,30,30,30,30,30,0",
    ])
    saida = capsys.readouterr().out
    assert "NAO COUBERAM" in saida


def test_plano_recusa_apagar_historico_de_estudo(banco):
    with SessionLocal() as db:
        concurso.main([
            "plano", "--edital", "Jaguaribe", "--nome", "Com progresso",
            "--inicio", "2026-09-15", "--semana", "210,210,210,210,210,240,120",
        ])
    with SessionLocal() as db:
        meta = db.query(Meta).first()
        meta.status = StatusMeta.CONCLUIDA
        db.commit()

    with pytest.raises(SystemExit) as erro:
        concurso.main([
            "plano", "--edital", "Jaguaribe", "--nome", "Sobrescrevendo",
            "--inicio", "2026-09-15", "--semana", "210,210,210,210,210,240,120",
        ])
    assert "concluidas" in str(erro.value)

    # e o plano antigo continua la, intacto
    with SessionLocal() as db:
        assert db.query(Plano).filter(Plano.nome == "Com progresso").one()


def test_forcar_passa_por_cima_quando_e_essa_a_intencao(banco):
    concurso.main([
        "plano", "--edital", "Jaguaribe", "--nome", "Antigo",
        "--inicio", "2026-09-15", "--semana", "210,210,210,210,210,240,120",
    ])
    with SessionLocal() as db:
        meta = db.query(Meta).first()
        meta.status = StatusMeta.CONCLUIDA
        db.commit()

    assert concurso.main([
        "plano", "--edital", "Jaguaribe", "--nome", "Novo",
        "--inicio", "2026-09-15", "--semana", "210,210,210,210,210,240,120",
        "--forcar",
    ]) == 0
    with SessionLocal() as db:
        assert db.query(Plano).filter(Plano.nome == "Antigo").first() is None


def test_conferir_reclama_de_incidencia_que_nao_soma_cem(banco, capsys):
    with SessionLocal() as db:
        edital = db.query(Edital).filter(Edital.nome.like("%Jaguaribe%")).one()
        disciplina = edital.disciplinas[0]
        disciplina.assuntos[0].incidencia += 30
        db.commit()

    assert concurso.main(["conferir"]) == 1
    assert "incidencias somam" in capsys.readouterr().out


def test_conferir_reclama_de_total_que_nao_bate(banco, capsys):
    with SessionLocal() as db:
        edital = db.query(Edital).filter(Edital.nome.like("%Jaguaribe%")).one()
        edital.disciplinas[0].questoes += 5
        db.commit()

    assert concurso.main(["conferir"]) == 1
    assert "questoes" in capsys.readouterr().out


def test_edital_ambiguo_para_em_vez_de_escolher_sozinho(banco):
    # o banco do fixture so tem Jaguaribe; ambiguidade precisa de dois
    concurso.main(["importar", str(Path(BASE_DIR) / "seeds" / "consulpam-2026-transito.yaml")])
    with pytest.raises(SystemExit) as erro:
        concurso.main([
            "plano", "--edital", "Consulpam", "--nome", "X",
            "--inicio", "2026-09-15",
        ])
    assert "mais de um edital" in str(erro.value)
