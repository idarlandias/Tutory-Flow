"""O dia do app e o do Ceara mesmo com o servidor em UTC."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time

import pytest
from fastapi.testclient import TestClient

from app import fuso
from app.config import BASE_DIR


def test_onde_ha_tzset_o_processo_passa_para_o_fuso_do_aluno(monkeypatch):
    chamadas = []
    monkeypatch.setenv("TZ", "UTC")
    monkeypatch.setattr(time, "tzset", lambda: chamadas.append(os.environ["TZ"]), raising=False)
    fuso.ajustar("America/Fortaleza")
    assert chamadas == ["America/Fortaleza"]


def test_sem_tzset_nao_mexe_na_variavel(monkeypatch):
    monkeypatch.delattr(time, "tzset", raising=False)
    monkeypatch.setenv("TZ", "valor-de-antes")
    fuso.ajustar("America/Fortaleza")
    assert os.environ["TZ"] == "valor-de-antes"


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="so em Linux, como no servidor")
def test_importar_a_config_num_servidor_em_utc_ja_acerta_o_dia():
    saida = subprocess.run(
        [sys.executable, "-c", "import app.config; from app import fuso; print(fuso.atual())"],
        cwd=BASE_DIR, env={**os.environ, "TZ": "UTC", "TUTORY_TZ": "America/Fortaleza"},
        capture_output=True, text=True, check=True,
    )
    assert saida.stdout.strip() == "-0300"


def test_health_mostra_o_fuso_em_uso():
    from app.main import app

    corpo = TestClient(app).get("/health").json()
    assert corpo["status"] == "ok" and re.fullmatch(r"[+-]\d{4}", corpo["fuso"])
