"""As fontes do metodo, para a tela /metodo (app/dados/metodo_fontes.yaml)."""
from __future__ import annotations

from functools import lru_cache

import yaml

from app.config import BASE_DIR


@lru_cache(maxsize=1)
def evidencias() -> list[dict]:
    lista = yaml.safe_load((BASE_DIR / "app" / "dados" / "metodo_fontes.yaml").read_text(encoding="utf-8"))
    for e in lista:
        if not e.get("afirma") or not e.get("achado") or not e.get("fontes"):
            raise ValueError(f"metodo_fontes.yaml: item incompleto ({e.get('afirma')!r})")
    return lista
