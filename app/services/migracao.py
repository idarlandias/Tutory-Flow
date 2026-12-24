"""Levar o estudo ja feito de um plano para outro.

Trocar de plano nao pode zerar o que ja foi estudado. O plano antigo fica
arquivado e intacto; o novo recebe uma COPIA do historico de todo assunto que
existe nos dois editais. O par e achado pelo NOME do assunto — por isso a
trilha repete exatamente os nomes do edital de Jaguaribe.

Assunto que so existe no plano antigo nao tem para onde ir: fica la, e a
funcao devolve a lista para a tela avisar. Assunto que so existe no novo
comeca zerado.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Erro, Meta, Plano, Sessao, StatusMeta, TipoMeta


@dataclass
class Transferencia:
    # minutos ja concluidos por (assunto do plano novo, tipo) — o planejador
    # tira isso da fila antes de distribuir
    feito: dict[tuple[int, TipoMeta], int] = field(default_factory=dict)
    # minutos ja comprometidos por dia (historico + revisoes que vieram), do
    # inicio do plano novo em diante
    ocupacao: dict[date, int] = field(default_factory=dict)
    metas: int = 0  # metas concluidas copiadas
    revisoes: int = 0  # revisoes ainda pendentes que vieram junto
    erros: int = 0  # linhas do caderno de erros copiadas
    sem_par: list[str] = field(default_factory=list)  # ficaram so no plano antigo


def levar_historico(db: Session, origem: Plano, destino: Plano) -> Transferencia:
    """Copia para `destino` o que foi feito em `origem`. Nao altera `origem`.

    Vem junto: metas concluidas (com as sessoes, que carregam minutos e
    acertos), revisoes ja agendadas e ainda pendentes, e o caderno de erros.
    Meta pendente de teoria ou exercicio NAO vem: o plano novo gera as dele.
    """
    resultado = Transferencia()
    por_nome = {
        assunto.nome: assunto
        for disciplina in destino.edital.disciplinas
        for assunto in disciplina.assuntos
    }
    sem_par: dict[str, None] = {}

    antigas = db.scalars(
        select(Meta)
        .where(Meta.plano_id == origem.id)
        .order_by(Meta.data, Meta.ordem, Meta.id)
    ).all()

    pares: list[tuple[Meta, Meta]] = []
    for meta in antigas:
        concluida = meta.status == StatusMeta.CONCLUIDA
        revisao_pendente = (
            meta.tipo == TipoMeta.REVISAO and meta.status == StatusMeta.PENDENTE
        )
        if not (concluida or revisao_pendente):
            continue

        if meta.assunto is None:
            if not concluida:
                continue
            alvo = None  # lei seca: nao tem assunto, mas o tempo lido conta
        else:
            alvo = por_nome.get(meta.assunto.nome)
            if alvo is None:
                if concluida:
                    sem_par.setdefault(meta.assunto.nome)
                continue

        copia = Meta(
            plano_id=destino.id,
            assunto_id=alvo.id if alvo else None,
            titulo=meta.titulo,
            tipo=meta.tipo,
            status=meta.status,
            data=meta.data,
            minutos=meta.minutos,
            ordem=meta.ordem,
            ciclo=meta.ciclo,
            concluida_em=meta.concluida_em,
        )
        for sessao in meta.sessoes:
            copia.sessoes.append(
                Sessao(
                    registrada_em=sessao.registrada_em,
                    minutos=sessao.minutos,
                    acertos=sessao.acertos,
                    total_questoes=sessao.total_questoes,
                    nota=sessao.nota,
                )
            )
        db.add(copia)
        pares.append((meta, copia))

        if concluida:
            resultado.metas += 1
            if alvo is not None and meta.tipo in (TipoMeta.TEORIA, TipoMeta.EXERCICIO):
                chave = (alvo.id, meta.tipo)
                resultado.feito[chave] = resultado.feito.get(chave, 0) + meta.minutos
        else:
            resultado.revisoes += 1

        # Historico e revisao ja marcada ocupam o dia: sem contar isso, o
        # plano novo despejaria carga cheia em cima de um dia que ja tem
        # estudo feito ou revisao agendada.
        if meta.data >= destino.data_inicio:
            resultado.ocupacao[meta.data] = (
                resultado.ocupacao.get(meta.data, 0) + meta.minutos
            )

    db.flush()

    # a revisao aponta para a meta que a gerou; o id e outro no plano novo
    de_para = {antiga.id: copia.id for antiga, copia in pares}
    for antiga, copia in pares:
        if antiga.origem_id:
            copia.origem_id = de_para.get(antiga.origem_id)

    for erro in db.scalars(select(Erro).where(Erro.plano_id == origem.id)).all():
        alvo = por_nome.get(erro.assunto.nome) if erro.assunto else None
        if alvo is None:
            continue
        db.add(
            Erro(
                plano_id=destino.id,
                assunto_id=alvo.id,
                meta_id=de_para.get(erro.meta_id) if erro.meta_id else None,
                data=erro.data,
                questao=erro.questao,
                motivo=erro.motivo,
                anotacao=erro.anotacao,
                revisado_em=erro.revisado_em,
                criado_em=erro.criado_em,
            )
        )
        resultado.erros += 1

    db.flush()
    resultado.sem_par = list(sem_par)
    return resultado
