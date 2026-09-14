# Backup do banco do Tutory-Flow.
#
# Copia data/tutory.db para o OneDrive com data no nome e mantem as ultimas 30
# copias. Rode na mao quando quiser, ou deixe o agendador rodar todo dia
# (veja scripts/agendar-backup.ps1).
#
#     powershell -ExecutionPolicy Bypass -File scripts/backup.ps1

param(
    # Onde guardar. O padrao vai para o OneDrive, que ja sincroniza sozinho.
    [string]$Destino = (Join-Path $env:OneDrive "Backups\Tutory-Flow"),
    [int]$Manter = 30
)

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$banco = Join-Path $raiz "data\tutory.db"

if (-not (Test-Path $banco)) { throw "Banco nao encontrado em $banco" }
if (-not (Test-Path $Destino)) { New-Item -ItemType Directory -Force -Path $Destino | Out-Null }

$carimbo = Get-Date -Format "yyyy-MM-dd_HHmm"
$alvo = Join-Path $Destino "tutory_$carimbo.db"

# VACUUM INTO em vez de copiar o arquivo: com WAL ligado, uma copia simples
# pode pegar o banco no meio de uma escrita e perder o que estava so no -wal.
# O VACUUM INTO gera um arquivo unico, consistente e ja compactado, mesmo com
# o servidor rodando.
$python = Join-Path $raiz ".venv\Scripts\python.exe"
if (Test-Path $python) {
    $codigo = @"
import sqlite3, sys
origem, alvo = sys.argv[1], sys.argv[2]
con = sqlite3.connect(origem)
con.execute('VACUUM INTO ?', (alvo,))
con.close()
"@
    $tmp = Join-Path $env:TEMP "tutory_backup_$carimbo.py"
    Set-Content -Path $tmp -Value $codigo -Encoding utf8
    & $python $tmp $banco $alvo
    Remove-Item $tmp -Force
} else {
    Copy-Item $banco $alvo   # sem venv: copia simples, menos segura
}

$tamanho = [math]::Round((Get-Item $alvo).Length / 1KB, 1)
Write-Host "Backup: $alvo ($tamanho KB)" -ForegroundColor Green

# --- descarta os mais antigos ---------------------------------------------
$antigos = Get-ChildItem -Path $Destino -Filter "tutory_*.db" |
    Sort-Object LastWriteTime -Descending | Select-Object -Skip $Manter

foreach ($arquivo in $antigos) {
    Remove-Item $arquivo.FullName -Force
    Write-Host "  removido antigo: $($arquivo.Name)" -ForegroundColor DarkGray
}

$total = (Get-ChildItem -Path $Destino -Filter "tutory_*.db").Count
Write-Host "$total copias guardadas em $Destino" -ForegroundColor DarkGray
