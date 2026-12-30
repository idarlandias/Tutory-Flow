"""Dependencias e helpers compartilhados pelos routers."""
from __future__ import annotations

import hashlib
import re
from datetime import date, timedelta
from functools import lru_cache

from fastapi.templating import Jinja2Templates
from markupsafe import Markup, escape
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.leis import vigencia
from app.config import BASE_DIR, settings
from app.models import Meta, Plano, StatusMeta
from app.services import licoes, temas

templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))

DIAS_PT = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
MESES_PT = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
            "outubro", "novembro", "dezembro"]
ROTULO_TIPO = {
    "teoria": "Teoria",
    "exercicio": "Exercício",
    "revisao": "Revisão",
    "lei_seca": "Lei seca",
}


def _pt(texto):
    """Acento so na tela: o banco guarda os nomes sem acento (ver acentos.py)."""
    from app.services.acentos import acentuar

    pronto = acentuar(texto)
    return Markup(pronto) if isinstance(texto, Markup) else pronto


def _fmt_hm(minutos: int | None) -> str:
    minutos = int(minutos or 0)
    horas, resto = divmod(minutos, 60)
    return f"{horas}h{resto:02d}" if horas else f"{resto}min"


def _pct(valor: float | None) -> str:
    return "—" if valor is None else f"{valor * 100:.0f}%"


def _num(valor: float | None) -> str:
    """Numero de tela, com uma casa e so quando precisa: 55.0 -> "55", 38.52 -> "38,5"."""
    return f"{round(float(valor or 0), 1):g}".replace(".", ",")


def _brl(valor: float | None) -> str:
    """1234.5 -> "R$ 1.234,50" (ponto no milhar, virgula no centavo)."""
    texto = f"{float(valor or 0):,.2f}"
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


def _etiquetas(nota: str | None) -> list[str]:
    # import aqui: o servico importa modelos, e deps e importado por todo router
    from app.services.concursos import etiquetas

    return etiquetas(nota)


def _sem_etiqueta(nota: str | None) -> str:
    from app.services.concursos import nota_sem_etiqueta

    return nota_sem_etiqueta(nota)


def _conteudo_do(nome: str | None):
    """Conteudo de estudo (resumo, cartoes, questoes) do assunto com este
    nome, ou None. Os templates usam para mostrar o atalho "Estudar"."""
    from app.services import conteudo

    return conteudo.por_assunto(nome) if nome else None


def _lei_seca_da(meta):
    """O bloco do dia para uma meta de lei seca em aberto; None nas demais.
    Usa a sessao da propria meta: o cartao e desenhado em varias telas."""
    from sqlalchemy.orm import object_session

    from app.models import StatusMeta, TipoMeta
    from app.services import lei_seca

    sessao = object_session(meta)
    if meta.tipo != TipoMeta.LEI_SECA or meta.status != StatusMeta.PENDENTE or sessao is None:
        return None
    bloco = lei_seca.bloco_do_dia(lei_seca.situacao(sessao))
    # lembrete do CTB vira o bloco; os outros textos ainda nao tem fonte aqui
    coberto = lei_seca.coberto(meta.rotulo)
    return {"bloco": bloco, "coberto": coberto, "aviso": lei_seca.aviso(meta.rotulo),
            "rotulo": f"Lei seca: {bloco.rotulo}" if coberto else meta.rotulo}



@lru_cache(maxsize=None)
def _estatico(nome: str) -> str:
    """Endereco do arquivo com a impressao digital do conteudo.

    Sem isso o navegador podia guardar o style.css antigo por dias e usa-lo com
    a tela nova: no tema claro o cartao azul sumia e o texto branco ficava
    sobre branco. Mudou o arquivo, muda o endereco, e o navegador busca de novo.
    """
    conteudo = (BASE_DIR / "app" / "static" / nome).read_bytes()
    return f"/static/{nome}?v={hashlib.sha256(conteudo).hexdigest()[:10]}"


@lru_cache(maxsize=None)
def _cena(nome: str) -> str:
    """Endereco de uma imagem do cenario 3D (app/static/cenas). A impressao vai
    no endereco, entao o navegador pode guardar a imagem para sempre."""
    return _estatico(f"cenas/{nome}.webp")


_DESTAQUE = re.compile(r"\*\*(.+?)\*\*", re.S)


def _texto_de_prova(texto: str | None) -> Markup:
    """Texto de prova para a tela: escapa tudo e so entao transforma o
    `**destaque**` do arquivo em negrito sublinhado. A quebra de linha fica por
    conta do CSS (white-space: pre-line)."""
    seguro = str(escape(texto or ""))
    return Markup(_DESTAQUE.sub(r'<strong class="destaque">\1</strong>', seguro))


def _o_que_derruba(plano):
    """Os erros somados por tipo de pegadinha, para a tela Desempenho. Usa a
    sessao do plano: a tela pede com uma linha so, e o router nao muda."""
    from sqlalchemy.orm import object_session

    from app.services import pegadinhas

    sessao = object_session(plano) if plano is not None else None
    return pegadinhas.somar(sessao) if sessao is not None else []


templates.env.globals["o_que_derruba"] = _o_que_derruba
templates.env.globals["estatico"] = _estatico
# "Sair" no menu Mais: so quando o app pede login (ver app/security.py)
templates.env.globals["tem_saida"] = settings.protegido
templates.env.globals["cenas"] = _cena


def _tema_de(*textos: str):
    """Tema visual (cenario, icone, cor) de uma tela que nao tem assunto do
    acervo, como a Lei seca: sai das palavras do titulo."""
    from app.services import temas

    return temas.achar("", "", *[t or "" for t in textos])


templates.env.globals["tema_de"] = _tema_de
templates.env.filters["textoprova"] = _texto_de_prova
templates.env.globals["lei_seca_da"] = _lei_seca_da
templates.env.globals["vigencia"] = vigencia
templates.env.globals["conteudo_do"] = _conteudo_do
templates.env.globals["licoes_do"] = lambda conteudo: [x for nome in conteudo.assuntos for x in licoes.do_assunto(nome)]
templates.env.filters["etiquetas"] = _etiquetas
templates.env.filters["sem_etiqueta"] = _sem_etiqueta
templates.env.filters["hm"] = _fmt_hm
templates.env.filters["brl"] = _brl
templates.env.filters["num"] = _num
templates.env.filters["pct"] = _pct
templates.env.filters["pt"] = _pt
templates.env.filters["semordem"] = temas.sem_ordem
templates.env.globals["tema_do_assunto"] = temas.do_assunto
templates.env.globals["tema_da_disciplina"] = temas.da_disciplina
templates.env.globals["DIAS_PT"] = DIAS_PT
templates.env.globals["MESES_PT"] = MESES_PT
templates.env.globals["ROTULO_TIPO"] = ROTULO_TIPO
templates.env.globals["tipo_da"] = lambda meta: (
    "Simulado" if meta.simulado_chave else ROTULO_TIPO.get(meta.tipo.value, meta.tipo.value)
)
templates.env.globals["timedelta"] = timedelta


def plano_ativo(db: Session) -> Plano | None:
    return db.scalar(
        select(Plano).where(Plano.ativo.is_(True)).order_by(Plano.criado_em.desc())
    )


def metas_do_dia(db: Session, plano: Plano, dia: date) -> list[Meta]:
    return list(
        db.scalars(
            select(Meta)
            .where(Meta.plano_id == plano.id, Meta.data == dia)
            .order_by(Meta.ordem, Meta.id)
        )
    )


def metas_atrasadas(db: Session, plano: Plano, hoje: date | None = None) -> list[Meta]:
    hoje = hoje or date.today()
    return list(
        db.scalars(
            select(Meta)
            .where(
                Meta.plano_id == plano.id,
                Meta.status == StatusMeta.PENDENTE,
                Meta.data < hoje,
            )
            .order_by(Meta.data, Meta.ordem)
        )
    )


def semana_de(dia: date) -> list[date]:
    inicio = dia - timedelta(days=dia.weekday())
    return [inicio + timedelta(days=i) for i in range(7)]
