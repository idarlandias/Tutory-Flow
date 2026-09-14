"""Schemas usados pela API JSON (consumo pelo front e por integracoes)."""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field, model_validator


class SessaoIn(BaseModel):
    minutos: int = Field(0, ge=0)
    acertos: int = Field(0, ge=0)
    total_questoes: int = Field(0, ge=0)
    nota: str = ""

    @model_validator(mode="after")
    def valida_acertos(self) -> "SessaoIn":
        if self.acertos > self.total_questoes:
            raise ValueError("acertos nao podem superar o total de questoes")
        return self


class MetaOut(BaseModel):
    id: int
    titulo: str
    tipo: str
    status: str
    data: date
    minutos: int


class ResumoOut(BaseModel):
    horas: float
    taxa_geral: float | None
    concluidas: int
    pendentes: int
    atrasadas: int
    dias_para_prova: int | None
    projecao_pontos: float
