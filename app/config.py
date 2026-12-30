"""Configuracao central lida de variaveis de ambiente (.env)."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from app import fuso

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TUTORY_", env_file=".env", extra="ignore")

    db_path: str = "data/tutory.db"
    port: int = 8600
    tz: str = "America/Fortaleza"
    lei_seca_hora: str = "20:00"
    seed_file: str = "seeds/pprn-2026.yaml"

    # autenticacao: senha vazia = app aberto (uso local em localhost)
    usuario: str = "idarlan"
    senha: str = ""

    # Desliga a autenticacao mesmo com senha configurada no .env. Existe para a
    # instancia local do atalho da area de trabalho, que fica presa em
    # 127.0.0.1 e nunca e exposta. NAO ligue isto numa instancia que escute em
    # 0.0.0.0 ou que esteja atras do tunel.
    #
    # E uma variavel propria porque no Windows definir TUTORY_SENHA="" apaga a
    # variavel em vez de deixa-la vazia, e o app voltava a ler a senha do .env.
    sem_senha: bool = False

    @property
    def protegido(self) -> bool:
        return bool(self.senha) and not self.sem_senha

    # ---------------- entrada pela conta Google (opcional) ----------------
    # As tres preenchidas ligam o botao "Entrar com Google" ao lado da senha.
    # Faltando qualquer uma, o app pede so a senha, como sempre. O id e o
    # segredo vem de um "ID do cliente OAuth" criado no Google Cloud; a lista
    # de e-mails (separados por virgula) diz quem pode entrar. Ficam no
    # .env.deploy, fora do git: o repositorio e publico.
    google_client_id: str = ""
    google_client_secret: str = ""
    google_emails: str = ""
    # Assina o cookie de sessao. Vazio = derivado da senha e do segredo do Google.
    sessao_segredo: str = ""

    # ---------------- cobranca diaria no Telegram ----------------
    # Token do bot e id da conversa. Vazios = cobranca desligada, e o app roda
    # exatamente como antes. Ficam no .env.deploy (fora do git) e chegam ao
    # Cloud Run como variavel de ambiente.
    # hora da cobranca, no fuso de `tz`. De manha, antes do dia comecar: e o
    # unico horario em que a cobranca ainda muda o que ele faz no dia.
    cobranca_hora: str = "07:00"
    telegram_token: str = ""
    telegram_chat_id: str = ""
    # Segredo que o Cloud Scheduler manda no cabecalho X-Tutory-Cron. O
    # endpoint de cobranca fica fora do HTTP Basic (o Scheduler nao sabe fazer
    # Basic), entao e ESTE segredo que o protege: vazio = endpoint fechado.
    cron_token: str = ""
    # Chave com que o bot do Telegram le o que ha para estudar, no cabecalho
    # X-Tutory-Token. Separada da de cima: esta so le, aquela dispara envio.
    # Vazia = a rota responde 404.
    bot_token: str = ""

    @property
    def cobranca_ligada(self) -> bool:
        return bool(self.telegram_token and self.telegram_chat_id)

    # Postgres gerenciado (Cloud Run + Neon). Quando preenchida, vence o
    # db_path: e assim que a mesma imagem roda local em SQLite e na nuvem em
    # Postgres sem mudar codigo.
    database_url: str = ""

    @property
    def db_url(self) -> str:
        if self.database_url:
            url = self.database_url
            # provedores entregam a URL como postgres:// ou postgresql://;
            # o SQLAlchemy 2 precisa do driver explicito
            if url.startswith("postgres://"):
                url = url.replace("postgres://", "postgresql+psycopg://", 1)
            elif url.startswith("postgresql://"):
                url = url.replace("postgresql://", "postgresql+psycopg://", 1)
            return url

        path = Path(self.db_path)
        if not path.is_absolute():
            path = BASE_DIR / path
        path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{path}"

    @property
    def seed_path(self) -> Path:
        path = Path(self.seed_file)
        return path if path.is_absolute() else BASE_DIR / path


settings = Settings()

# aqui, e nao na partida do app: script que so importa a config tambem precisa
fuso.ajustar(settings.tz)
