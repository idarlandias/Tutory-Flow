"""O relogio do app e o do aluno, nao o do servidor.

O Cloud Run roda em UTC. O app pergunta "que dia e hoje" com date.today() em
dezenas de lugares; das 21h a meia-noite no Ceara a resposta ja era amanha, e
as metas do dia viravam atraso. Acertar o fuso do processo, uma vez e antes de
tudo, corrige todos os lugares de uma vez, inclusive os que ainda vao nascer.
"""
from __future__ import annotations

import os
import time
from datetime import datetime


def ajustar(tz: str) -> None:
    """So onde ha tzset (Linux). No Windows o relogio do PC ja e o do aluno, e
    a variavel TZ com nome de cidade atrapalharia em vez de ajudar."""
    tzset = getattr(time, "tzset", None)
    if tzset is None or not tz:
        return
    os.environ["TZ"] = tz
    tzset()


def atual() -> str:
    """Deslocamento em uso, como "-0300". Sai no /health para dar para conferir no ar."""
    return datetime.now().astimezone().strftime("%z")
