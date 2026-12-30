"""Modelo de dominio do Tutory-Flow.

Hierarquia: Edital > Disciplina > Assunto.
Um Plano materializa o edital em Metas datadas; cada conclusao de meta gera
uma Sessao (tempo real + acertos).
"""
from __future__ import annotations

import enum
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class TipoMeta(str, enum.Enum):
    TEORIA = "teoria"
    EXERCICIO = "exercicio"
    REVISAO = "revisao"
    LEI_SECA = "lei_seca"


class StatusMeta(str, enum.Enum):
    PENDENTE = "pendente"
    CONCLUIDA = "concluida"
    PULADA = "pulada"


class Edital(Base):
    __tablename__ = "editais"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(160), unique=True)
    banca: Mapped[str] = mapped_column(String(80), default="")
    data_prova: Mapped[date | None] = mapped_column(Date, nullable=True)
    total_questoes: Mapped[int] = mapped_column(Integer, default=0)
    total_pontos: Mapped[int] = mapped_column(Integer, default=0)
    nota_minima: Mapped[int] = mapped_column(Integer, default=0)

    disciplinas: Mapped[list[Disciplina]] = relationship(
        back_populates="edital", cascade="all, delete-orphan", order_by="Disciplina.ordem"
    )
    leis_secas: Mapped[list[LeiSecaTexto]] = relationship(
        back_populates="edital", cascade="all, delete-orphan", order_by="LeiSecaTexto.ordem"
    )
    cronograma: Mapped[list[EventoCronograma]] = relationship(
        back_populates="edital",
        cascade="all, delete-orphan",
        order_by="EventoCronograma.inicio, EventoCronograma.item",
    )
    ficha: Mapped[FichaConcurso | None] = relationship(
        back_populates="edital", cascade="all, delete-orphan", uselist=False
    )


class Disciplina(Base):
    __tablename__ = "disciplinas"
    __table_args__ = (UniqueConstraint("edital_id", "nome"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    edital_id: Mapped[int] = mapped_column(ForeignKey("editais.id", ondelete="CASCADE"))
    nome: Mapped[str] = mapped_column(String(120))
    peso: Mapped[int] = mapped_column(Integer, default=1)
    questoes: Mapped[int] = mapped_column(Integer, default=0)
    # Float e nao Integer: quando a banca usa peso fracionado por questao
    # (Jaguaribe/AMT: 2,50 cada), disciplina com numero impar de questoes vale
    # 7,5 ou 12,5 pontos. Arredondar distorceria a projecao de nota.
    pontos: Mapped[float] = mapped_column(Float, default=0.0)
    ordem: Mapped[int] = mapped_column(Integer, default=0)
    cor: Mapped[str] = mapped_column(String(16), default="#3b82f6")

    edital: Mapped[Edital] = relationship(back_populates="disciplinas")
    assuntos: Mapped[list[Assunto]] = relationship(
        back_populates="disciplina", cascade="all, delete-orphan", order_by="Assunto.ordem"
    )


class Assunto(Base):
    __tablename__ = "assuntos"

    id: Mapped[int] = mapped_column(primary_key=True)
    disciplina_id: Mapped[int] = mapped_column(ForeignKey("disciplinas.id", ondelete="CASCADE"))
    nome: Mapped[str] = mapped_column(String(200))
    ordem: Mapped[int] = mapped_column(Integer, default=0)
    horas_teoria: Mapped[float] = mapped_column(Float, default=2.0)
    material_url: Mapped[str] = mapped_column(String(500), default="")
    questoes_url: Mapped[str] = mapped_column(String(500), default="")
    # Qual arquivo abrir e o que ele cobre. O link sozinho leva a uma pasta
    # com dezenas de PDFs de nome ilegivel ("curso-364357-aula-07-85c6"); sem
    # esta nota, o clique troca "onde estudo?" por "qual destes?".
    material_nota: Mapped[str] = mapped_column(String(300), default="")

    # Incidencia medida nas provas anteriores da banca (analise/).
    # `incidencia` e a fatia do assunto DENTRO da sua disciplina, em %. Zero
    # quer dizer "nao apareceu na amostra", que nao e o mesmo que "nao cai":
    # a amostra de transito tem 4 provas, e isso nao basta pra descartar nada.
    incidencia: Mapped[float] = mapped_column(Float, default=0.0)
    # "4/4", "9/13" — em quantas provas da amostra o assunto apareceu. Vale
    # mais que o percentual quando a amostra e pequena.
    provas: Mapped[str] = mapped_column(String(12), default="")
    # "alta" ou "baixa" quando a serie temporal contraria a media; vazio quando
    # nao ha sinal. So preenchido onde a tendencia foi observada prova a prova.
    tendencia: Mapped[str] = mapped_column(String(10), default="")

    disciplina: Mapped[Disciplina] = relationship(back_populates="assuntos")
    metas: Mapped[list[Meta]] = relationship(back_populates="assunto", cascade="all, delete-orphan")

    @property
    def questoes_previstas(self) -> float:
        """Quantas questoes este assunto tende a valer na prova de Jaguaribe.

        Regra a fatia do assunto pelo numero de questoes que o edital da a
        disciplina. E uma projecao, nao uma promessa.
        """
        if not self.incidencia or not self.disciplina:
            return 0.0
        return self.disciplina.questoes * self.incidencia / 100

    @property
    def pontos_previstos(self) -> float:
        if not self.disciplina or not self.disciplina.questoes:
            return 0.0
        por_questao = self.disciplina.pontos / self.disciplina.questoes
        return self.questoes_previstas * por_questao


class Plano(Base):
    __tablename__ = "planos"

    id: Mapped[int] = mapped_column(primary_key=True)
    edital_id: Mapped[int] = mapped_column(ForeignKey("editais.id", ondelete="CASCADE"))
    nome: Mapped[str] = mapped_column(String(160))
    data_inicio: Mapped[date] = mapped_column(Date, default=date.today)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    # minutos disponiveis por dia da semana, indice 0=segunda .. 6=domingo
    minutos_seg: Mapped[int] = mapped_column(Integer, default=120)
    minutos_ter: Mapped[int] = mapped_column(Integer, default=120)
    minutos_qua: Mapped[int] = mapped_column(Integer, default=120)
    minutos_qui: Mapped[int] = mapped_column(Integer, default=120)
    minutos_sex: Mapped[int] = mapped_column(Integer, default=120)
    minutos_sab: Mapped[int] = mapped_column(Integer, default=180)
    minutos_dom: Mapped[int] = mapped_column(Integer, default=0)
    incluir_lei_seca: Mapped[bool] = mapped_column(Boolean, default=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    edital: Mapped[Edital] = relationship()
    opcoes: Mapped[OpcoesPlano | None] = relationship(
        back_populates="plano", cascade="all, delete-orphan", uselist=False
    )
    regras: Mapped[RegrasPlano | None] = relationship(
        back_populates="plano", cascade="all, delete-orphan", uselist=False
    )
    reta: Mapped["RetaFinal | None"] = relationship(  # noqa: F821
        back_populates="plano", cascade="all, delete-orphan", uselist=False
    )
    metas: Mapped[list[Meta]] = relationship(
        back_populates="plano", cascade="all, delete-orphan", order_by="Meta.data, Meta.ordem"
    )

    @property
    def capacidade(self) -> list[int]:
        """Minutos disponiveis indexados por weekday() (0=segunda)."""
        return [
            self.minutos_seg,
            self.minutos_ter,
            self.minutos_qua,
            self.minutos_qui,
            self.minutos_sex,
            self.minutos_sab,
            self.minutos_dom,
        ]


class Meta(Base):
    __tablename__ = "metas"

    id: Mapped[int] = mapped_column(primary_key=True)
    plano_id: Mapped[int] = mapped_column(ForeignKey("planos.id", ondelete="CASCADE"))
    assunto_id: Mapped[int | None] = mapped_column(
        ForeignKey("assuntos.id", ondelete="CASCADE"), nullable=True
    )
    titulo: Mapped[str] = mapped_column(String(240), default="")
    tipo: Mapped[TipoMeta] = mapped_column(Enum(TipoMeta), default=TipoMeta.TEORIA)
    status: Mapped[StatusMeta] = mapped_column(Enum(StatusMeta), default=StatusMeta.PENDENTE)
    data: Mapped[date] = mapped_column(Date, index=True)
    minutos: Mapped[int] = mapped_column(Integer, default=60)
    ordem: Mapped[int] = mapped_column(Integer, default=0)
    # rastreio do ciclo de revisao: meta de teoria que originou esta revisao
    origem_id: Mapped[int | None] = mapped_column(
        ForeignKey("metas.id", ondelete="CASCADE"), nullable=True
    )
    ciclo: Mapped[int] = mapped_column(Integer, default=0)  # 1=D+1, 2=D+7, 3=D+30
    concluida_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    plano: Mapped[Plano] = relationship(back_populates="metas")
    assunto: Mapped[Assunto | None] = relationship(back_populates="metas")
    sessoes: Mapped[list[Sessao]] = relationship(
        back_populates="meta", cascade="all, delete-orphan"
    )
    # passive_deletes: replanejar apaga dezenas de lembretes de uma vez, e sem
    # isto cada um custaria uma consulta ao banco da nuvem
    simulado: Mapped["MetaSimulado | None"] = relationship(  # noqa: F821
        back_populates="meta", cascade="all, delete-orphan", uselist=False, passive_deletes=True
    )

    @property
    def simulado_chave(self) -> str | None:
        """A chave do simulado, se a meta for um; so meta sem assunto pode ser."""
        if self.assunto_id is not None or self.tipo != TipoMeta.EXERCICIO:
            return None
        return self.simulado.chave if self.simulado else None

    @property
    def atrasada(self) -> bool:
        return self.status == StatusMeta.PENDENTE and self.data < date.today()

    @property
    def rotulo(self) -> str:
        if self.titulo:
            return self.titulo
        if self.assunto:
            return self.assunto.nome
        return self.tipo.value


class Sessao(Base):
    """Registro de execucao de uma meta: tempo real cronometrado + acertos."""

    __tablename__ = "sessoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    meta_id: Mapped[int] = mapped_column(ForeignKey("metas.id", ondelete="CASCADE"))
    registrada_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    minutos: Mapped[int] = mapped_column(Integer, default=0)
    acertos: Mapped[int] = mapped_column(Integer, default=0)
    total_questoes: Mapped[int] = mapped_column(Integer, default=0)
    nota: Mapped[str] = mapped_column(Text, default="")

    meta: Mapped[Meta] = relationship(back_populates="sessoes")

    @property
    def taxa(self) -> float | None:
        if not self.total_questoes:
            return None
        return self.acertos / self.total_questoes


class TipoRegistro(str, enum.Enum):
    SIMULADO = "simulado"
    AVULSO = "avulso"


class Registro(Base):
    """Desempenho que acontece FORA do plano.

    Cobre dois casos com a mesma estrutura: o simulado completo (prova inteira
    cronometrada, com resultado por disciplina) e a lista avulsa de questoes
    resolvida no Radar sem estar amarrada a nenhuma meta. Sem isto, questoes
    respondidas fora das metas simplesmente nao existiam para o painel.
    """

    __tablename__ = "registros"

    id: Mapped[int] = mapped_column(primary_key=True)
    plano_id: Mapped[int] = mapped_column(ForeignKey("planos.id", ondelete="CASCADE"))
    tipo: Mapped[TipoRegistro] = mapped_column(
        Enum(TipoRegistro), default=TipoRegistro.AVULSO
    )
    nome: Mapped[str] = mapped_column(String(160), default="")
    data: Mapped[date] = mapped_column(Date, default=date.today, index=True)
    minutos: Mapped[int] = mapped_column(Integer, default=0)
    observacao: Mapped[str] = mapped_column(Text, default="")
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    plano: Mapped[Plano] = relationship()
    itens: Mapped[list[RegistroItem]] = relationship(
        back_populates="registro", cascade="all, delete-orphan"
    )

    @property
    def acertos(self) -> int:
        return sum(i.acertos for i in self.itens)

    @property
    def questoes(self) -> int:
        return sum(i.total_questoes for i in self.itens)

    @property
    def taxa(self) -> float | None:
        return self.acertos / self.questoes if self.questoes else None

    @property
    def rotulo(self) -> str:
        if self.nome:
            return self.nome
        if self.tipo == TipoRegistro.SIMULADO:
            return f"Simulado de {self.data.strftime('%d/%m')}"
        return f"Questões de {self.data.strftime('%d/%m')}"


class RegistroItem(Base):
    """Resultado de uma disciplina dentro de um registro."""

    __tablename__ = "registro_itens"

    id: Mapped[int] = mapped_column(primary_key=True)
    registro_id: Mapped[int] = mapped_column(
        ForeignKey("registros.id", ondelete="CASCADE")
    )
    disciplina_id: Mapped[int] = mapped_column(
        ForeignKey("disciplinas.id", ondelete="CASCADE")
    )
    acertos: Mapped[int] = mapped_column(Integer, default=0)
    total_questoes: Mapped[int] = mapped_column(Integer, default=0)

    registro: Mapped[Registro] = relationship(back_populates="itens")
    disciplina: Mapped[Disciplina] = relationship()

    @property
    def taxa(self) -> float | None:
        return self.acertos / self.total_questoes if self.total_questoes else None


class MotivoErro(str, enum.Enum):
    """Por que a questao foi errada.

    Os cinco motivos existem porque cada um pede um CONSERTO diferente, e
    "errei" sozinho nao diz qual. Nao sabia se resolve relendo a teoria;
    confundi se resolve com quadro comparativo; desatencao nao se resolve
    estudando mais, e sim mudando o jeito de ler a questao. Juntar tudo em
    "errei" devolve um numero e nenhuma acao.
    """

    NAO_SABIA = "nao sabia"
    CONFUNDI = "confundi"
    DESATENCAO = "desatencao"
    PEGADINHA = "pegadinha"
    CHUTE = "chute"


CONSERTO_DO_MOTIVO = {
    MotivoErro.NAO_SABIA: "reler a teoria do assunto",
    MotivoErro.CONFUNDI: "montar quadro comparativo do que se parece",
    MotivoErro.DESATENCAO: "ler a questão de novo antes de marcar",
    MotivoErro.PEGADINHA: "guardar o padrão: a banca repete pegadinha",
    MotivoErro.CHUTE: "assunto não estudado — entra na fila, não na revisão",
}


class Erro(Base):
    """Uma questao errada, com o motivo e o que ficou aprendido.

    O painel ja contava acertos, mas contagem nao ensina: saber que fez 6 de
    10 nao diz o que estudar amanha. O caderno guarda o porque, e e revisto —
    caderno de erros que nao se revisa e so um diario de frustracao.
    """

    __tablename__ = "erros"

    id: Mapped[int] = mapped_column(primary_key=True)
    plano_id: Mapped[int] = mapped_column(ForeignKey("planos.id", ondelete="CASCADE"))
    assunto_id: Mapped[int] = mapped_column(ForeignKey("assuntos.id", ondelete="CASCADE"))
    # a meta de onde veio, quando veio de uma. Simulado e lista avulsa nao tem.
    meta_id: Mapped[int | None] = mapped_column(
        ForeignKey("metas.id", ondelete="SET NULL"), nullable=True
    )
    data: Mapped[date] = mapped_column(Date, default=date.today, index=True)
    questao: Mapped[str] = mapped_column(String(300), default="")
    motivo: Mapped[MotivoErro] = mapped_column(
        Enum(MotivoErro), default=MotivoErro.NAO_SABIA
    )
    # o que ficou aprendido. E a parte que faz o caderno valer alguma coisa.
    anotacao: Mapped[str] = mapped_column(Text, default="")
    revisado_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    plano: Mapped[Plano] = relationship()
    assunto: Mapped[Assunto] = relationship()

    @property
    def conserto(self) -> str:
        return CONSERTO_DO_MOTIVO.get(self.motivo, "")

    @property
    def dias_sem_revisar(self) -> int:
        base = self.revisado_em.date() if self.revisado_em else self.data
        return (date.today() - base).days


class EventoCronograma(Base):
    """Uma linha do cronograma oficial do concurso.

    Existe para nao ter que abrir o PDF do edital toda vez que bater a duvida
    de "quando e que...". O campo que carrega o peso e `acao`: separa o que
    EXIGE algo do candidato (inscrever, enviar documento, recorrer, comparecer)
    do que e so divulgacao pra acompanhar. Perder um evento de acao elimina;
    perder uma divulgacao so atrasa a noticia.
    """

    __tablename__ = "cronograma"

    id: Mapped[int] = mapped_column(primary_key=True)
    edital_id: Mapped[int] = mapped_column(ForeignKey("editais.id", ondelete="CASCADE"))
    # numero do item no cronograma oficial, pra conferir contra o PDF
    item: Mapped[int] = mapped_column(Integer, default=0)
    titulo: Mapped[str] = mapped_column(String(120))
    descricao: Mapped[str] = mapped_column(Text, default="")
    inicio: Mapped[date] = mapped_column(Date, index=True)
    # preenchido so quando o evento e uma janela de varios dias
    fim: Mapped[date | None] = mapped_column(Date, nullable=True)
    acao: Mapped[bool] = mapped_column(Boolean, default=False)
    ordem: Mapped[int] = mapped_column(Integer, default=0)

    edital: Mapped[Edital] = relationship(back_populates="cronograma")
    checklist: Mapped[list[ItemChecklist]] = relationship(
        back_populates="evento",
        cascade="all, delete-orphan",
        order_by="ItemChecklist.ordem",
    )

    @property
    def pendentes(self) -> int:
        return sum(1 for i in self.checklist if not i.feito)

    @property
    def concluidos(self) -> int:
        return sum(1 for i in self.checklist if i.feito)

    @property
    def termina(self) -> date:
        return self.fim or self.inicio

    @property
    def janela(self) -> bool:
        return bool(self.fim and self.fim != self.inicio)

    def dias(self, hoje: date | None = None) -> int:
        """Dias ate abrir. Negativo depois de aberto."""
        return (self.inicio - (hoje or date.today())).days

    def dias_para_fechar(self, hoje: date | None = None) -> int:
        return (self.termina - (hoje or date.today())).days

    def situacao(self, hoje: date | None = None) -> str:
        """encerrado | aberto | futuro."""
        hoje = hoje or date.today()
        if self.termina < hoje:
            return "encerrado"
        if self.inicio <= hoje <= self.termina:
            return "aberto"
        return "futuro"

    @property
    def rotulo_data(self) -> str:
        if self.janela:
            return (
                f"{self.inicio.strftime('%d/%m')} a {self.fim.strftime('%d/%m/%Y')}"
            )
        return self.inicio.strftime("%d/%m/%Y")


class ItemChecklist(Base):
    """Uma providencia concreta amarrada a um evento do cronograma.

    Diferente do resto do app, o que se guarda aqui e PROGRESSO DO USUARIO —
    nao dado derivado do edital. Por isso `importar_edital` salva o que esta
    marcado antes de reimportar e reaplica depois: apagar o edital cascateia
    ate aqui e levaria junto a lembranca de que a certidao ja foi pedida.
    """

    __tablename__ = "checklist"

    id: Mapped[int] = mapped_column(primary_key=True)
    evento_id: Mapped[int] = mapped_column(
        ForeignKey("cronograma.id", ondelete="CASCADE")
    )
    titulo: Mapped[str] = mapped_column(String(160))
    detalhe: Mapped[str] = mapped_column(Text, default="")
    # texto que diz QUANDO o item se aplica; vazio = vale para todo mundo.
    # Existe porque marcar como feito algo que nao se aplica a voce e diferente
    # de ter feito — e um item que nao se aplica nao deveria pesar como pendencia.
    condicional: Mapped[str] = mapped_column(String(200), default="")
    feito: Mapped[bool] = mapped_column(Boolean, default=False)
    feito_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ordem: Mapped[int] = mapped_column(Integer, default=0)

    evento: Mapped[EventoCronograma] = relationship(back_populates="checklist")


class LeiSecaTexto(Base):
    __tablename__ = "lei_seca_textos"

    id: Mapped[int] = mapped_column(primary_key=True)
    edital_id: Mapped[int] = mapped_column(ForeignKey("editais.id", ondelete="CASCADE"))
    texto: Mapped[str] = mapped_column(String(200))
    minutos: Mapped[int] = mapped_column(Integer, default=15)
    ordem: Mapped[int] = mapped_column(Integer, default=0)

    edital: Mapped[Edital] = relationship(back_populates="leis_secas")


class CobrancaEnviada(Base):
    """Marca que a cobranca do dia ja saiu — uma linha por dia, data e a chave.

    Existe por causa do gatilho duplo: o Cloud Scheduler acorda o container e
    chama o endpoint, mas a instancia local tambem tem o agendador interno. E
    o Cloud Scheduler reenvia quando a resposta demora, mesmo que o Telegram
    ja tenha aceito a mensagem. Sem esta trava ele levaria a mesma cobranca
    duas ou tres vezes, e cobranca repetida vira ruido ignorado.
    """

    __tablename__ = "cobrancas_enviadas"

    data: Mapped[date] = mapped_column(Date, primary_key=True)
    enviada_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    # guardado para depurar sem precisar abrir o Telegram
    resumo: Mapped[str] = mapped_column(String(400), default="")


class FichaConcurso(Base):
    """O que o concurso tem alem da materia: cargo, vagas, salario e regra.

    E tabela nova de proposito. O app nao tem migracao: `create_all` cria
    tabela que falta, mas nao acrescenta coluna em tabela que ja existe.
    Colocar estes campos em `editais` exigiria ALTER manual no banco da
    nuvem; uma tabela a parte nasce sozinha no proximo boot.

    Nada aqui e progresso do usuario. Por isso a ficha e regravada a cada
    importacao, mesmo quando o edital ja existe e nao e tocado.
    """

    __tablename__ = "fichas_concurso"

    id: Mapped[int] = mapped_column(primary_key=True)
    edital_id: Mapped[int] = mapped_column(
        ForeignKey("editais.id", ondelete="CASCADE"), unique=True
    )
    # letra que marca a prova nas etiquetas da trilha: [J+T+G]
    sigla: Mapped[str] = mapped_column(String(4), default="")
    apelido: Mapped[str] = mapped_column(String(60), default="")
    cargo: Mapped[str] = mapped_column(String(120), default="")
    orgao: Mapped[str] = mapped_column(String(120), default="")
    cor: Mapped[str] = mapped_column(String(16), default="#6366f1")
    horario: Mapped[str] = mapped_column(String(60), default="")
    duracao_min: Mapped[int] = mapped_column(Integer, default=0)
    alternativas: Mapped[int] = mapped_column(Integer, default=0)
    # zero quer dizer "o edital nao diz" — a tela omite em vez de mostrar 0
    vagas: Mapped[int] = mapped_column(Integer, default=0)
    cadastro_reserva: Mapped[int] = mapped_column(Integer, default=0)
    salario: Mapped[float] = mapped_column(Float, default=0.0)
    taxa: Mapped[float] = mapped_column(Float, default=0.0)
    inscricao_ate: Mapped[date | None] = mapped_column(Date, nullable=True)
    # fracao minima dos pontos em CADA disciplina (0.5 = 50%). Zero = sem regra.
    minimo_disciplina: Mapped[float] = mapped_column(Float, default=0.0)
    regra: Mapped[str] = mapped_column(Text, default="")
    # estrutura OFICIAL da prova, em JSON: [{nome, questoes, pontos, minimo}].
    # Separada das disciplinas porque a divisao em disciplinas do seed pode
    # ser estimativa (Jaguaribe), e a tela de concursos so mostra o oficial.
    estrutura_json: Mapped[str] = mapped_column(Text, default="[]")

    edital: Mapped[Edital] = relationship(back_populates="ficha")

    @property
    def estrutura(self) -> list[dict]:
        import json

        try:
            dados = json.loads(self.estrutura_json or "[]")
        except ValueError:
            return []
        return dados if isinstance(dados, list) else []


class OpcoesPlano(Base):
    """Escolhas feitas ao criar o plano que precisam valer depois.

    Tabela a parte pelo mesmo motivo da ficha do concurso: sem migracao,
    coluna nova em `planos` pediria ALTER manual no banco da nuvem. Plano
    antigo nao tem linha aqui e segue com o comportamento de sempre.
    """

    __tablename__ = "opcoes_plano"

    id: Mapped[int] = mapped_column(primary_key=True)
    plano_id: Mapped[int] = mapped_column(
        ForeignKey("planos.id", ondelete="CASCADE"), unique=True
    )
    ordem: Mapped[str] = mapped_column(String(12), default="rodizio")
    minimo_semanal: Mapped[bool] = mapped_column(Boolean, default=False)
    # "completa" = tres revisoes por bloco; "enxuta" = tres por assunto
    revisao: Mapped[str] = mapped_column(String(12), default="completa")

    plano: Mapped[Plano] = relationship(back_populates="opcoes")


class RegrasPlano(Base):
    """Regras opcionais do plano: ultimo dia, tamanho da teoria e reta final.

    Tabela propria, e nao coluna em `opcoes_plano`, porque o banco da nuvem so
    recebe tabela nova (create_all). Plano sem linha aqui segue como sempre.
    """

    __tablename__ = "regras_plano"

    id: Mapped[int] = mapped_column(primary_key=True)
    plano_id: Mapped[int] = mapped_column(
        ForeignKey("planos.id", ondelete="CASCADE"), unique=True
    )
    # nenhuma meta passa deste dia; None = a data da prova do edital
    data_fim: Mapped[date | None] = mapped_column(Date, nullable=True)
    # 1.0 = a teoria inteira do edital; 0.5 = metade
    fator_teoria: Mapped[float] = mapped_column(Float, default=1.0)
    # deste dia em diante, so assunto das provas em `foco_siglas` ("T+G")
    foco_desde: Mapped[date | None] = mapped_column(Date, nullable=True)
    foco_siglas: Mapped[str] = mapped_column(String(20), default="")
    # disciplina que sai da fila e corre ao lado dela, com horas por semana
    paralela_id: Mapped[int | None] = mapped_column(
        ForeignKey("disciplinas.id", ondelete="SET NULL"), nullable=True
    )
    paralela_horas: Mapped[int] = mapped_column(Integer, default=0)

    plano: Mapped[Plano] = relationship(back_populates="regras")


class CartaoEstudo(Base):
    """Onde cada flashcard esta na repeticao espacada.

    O cartao em si (frente, verso, base legal) mora em app/conteudo/*.yaml e
    vai junto com o codigo; aqui fica so o que e do usuario. A chave e
    "<conteudo>/<id do cartao>". Cartao que nunca foi visto nao tem linha.
    """

    __tablename__ = "cartoes_estudo"

    id: Mapped[int] = mapped_column(primary_key=True)
    chave: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    # 0 = errou por ultimo (volta hoje); 1 a 5 = caixas com intervalo crescente
    caixa: Mapped[int] = mapped_column(Integer, default=0)
    proxima: Mapped[date] = mapped_column(Date, default=date.today, index=True)
    vistas: Mapped[int] = mapped_column(Integer, default=0)
    acertos: Mapped[int] = mapped_column(Integer, default=0)
    ultima_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class ProvaEstudo(Base):
    """Uma tentativa de mini-simulado (10 questoes de um assunto)."""

    __tablename__ = "provas_estudo"

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(12), default="mini")
    conteudo_chave: Mapped[str] = mapped_column(String(80), index=True)
    # meta de exercicio de onde a prova foi aberta, para oferecer concluir a
    # meta com o resultado. Sem chave estrangeira: a prova sobrevive a meta.
    meta_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    criada_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    concluida_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    acertos: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)

    respostas: Mapped[list[RespostaEstudo]] = relationship(
        back_populates="prova", cascade="all, delete-orphan", order_by="RespostaEstudo.ordem"
    )

    @property
    def taxa(self) -> float:
        return self.acertos / self.total if self.total else 0.0

    @property
    def minutos(self) -> int:
        fim = self.concluida_em or datetime.now()
        return max(1, round((fim - self.criada_em).total_seconds() / 60))


class RespostaEstudo(Base):
    """Uma questao dentro de uma prova: a ordem sorteada e o que foi marcado."""

    __tablename__ = "respostas_estudo"

    id: Mapped[int] = mapped_column(primary_key=True)
    prova_id: Mapped[int] = mapped_column(ForeignKey("provas_estudo.id", ondelete="CASCADE"))
    ordem: Mapped[int] = mapped_column(Integer)
    questao_chave: Mapped[str] = mapped_column(String(120))
    # ordem das alternativas nesta tentativa: "CAEBD" quer dizer que a 1a
    # mostrada e a C do arquivo. Embaralhar evita decorar a posicao.
    embaralho: Mapped[str] = mapped_column(String(5), default="ABCDE")
    # letra ORIGINAL (do arquivo) da alternativa marcada; vazio = em branco
    marcada: Mapped[str] = mapped_column(String(1), default="")
    correta: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    prova: Mapped[ProvaEstudo] = relationship(back_populates="respostas")
