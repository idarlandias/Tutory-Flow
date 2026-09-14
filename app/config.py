"""Configuracao central lida de variaveis de ambiente (.env)."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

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

    @property
    def db_url(self) -> str:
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
