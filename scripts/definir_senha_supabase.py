"""Grava a senha do banco do Supabase no .env.deploy, sem mostra-la.

    .venv/Scripts/python scripts/definir_senha_supabase.py
    .venv/Scripts/python scripts/definir_senha_supabase.py --copiada

Pergunta a senha (o que voce digita nao aparece), codifica os caracteres
especiais e troca o marcador [YOUR-DATABASE-PASSWORD] da linha
TUTORY_SUPABASE_URL. A senha nao e impressa nem sai do arquivo.

Com --copiada nao pergunta nada: usa o que esta na area de transferencia do
Windows (o botao Copy do painel do Supabase poe a senha la) e esvazia a area
de transferencia em seguida. Serve para quem acessa o PC de longe e nao
consegue colar.
"""
from __future__ import annotations

import getpass
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

ARQUIVO = Path(__file__).resolve().parent.parent / ".env.deploy"
CHAVE = "TUTORY_SUPABASE_URL="
MARCADOR = "[YOUR-DATABASE-PASSWORD]"


def _powershell(comando: str) -> str:
    return subprocess.run(
        ["powershell", "-NoProfile", "-Command", comando],
        capture_output=True, text=True, timeout=30,
    ).stdout


def _da_area_de_transferencia() -> str | None:
    """A senha copiada, ou None se o que esta copiado nao tem cara de senha
    (um link ou um paragrafo copiado por engano nao pode virar senha)."""
    texto = _powershell("Get-Clipboard -Raw").rstrip("\r\n")
    if not 8 <= len(texto) <= 128 or any(c.isspace() for c in texto) or "://" in texto:
        return None
    _powershell("Set-Clipboard -Value ' '")  # nao deixa a senha copiada
    return texto


def main() -> int:
    linhas = ARQUIVO.read_text(encoding="utf-8").splitlines(keepends=True)
    alvo = next((i for i, linha in enumerate(linhas) if linha.startswith(CHAVE)), None)
    if alvo is None:
        print(f"Nao achei a linha {CHAVE} em {ARQUIVO.name}.")
        return 1
    if MARCADOR not in linhas[alvo]:
        print("A linha ja tem senha. Para trocar, ponha o marcador de volta e rode de novo.")
        return 1
    if "--copiada" in sys.argv[1:]:
        senha = _da_area_de_transferencia()
        if senha is None:
            print(
                "O que esta copiado nao parece uma senha (vazio, com espaco, "
                "quebra de linha ou fora de 8 a 128 caracteres). Nada foi gravado."
            )
            return 1
    else:
        senha = getpass.getpass("Senha do banco do Supabase (nao aparece na tela): ")
        if not senha or senha != getpass.getpass("De novo, para conferir: "):
            print("Vazia ou diferente nas duas vezes. Nada foi gravado.")
            return 1
    linhas[alvo] = linhas[alvo].replace(MARCADOR, quote(senha, safe=""))
    ARQUIVO.write_text("".join(linhas), encoding="utf-8")
    print("Senha gravada no .env.deploy.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
