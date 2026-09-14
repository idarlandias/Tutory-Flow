# Backup do banco do Tutory-Flow.
#
# Le do banco ATIVO (respeita TUTORY_DATABASE_URL) e grava um SQLite portatil
# no OneDrive, com data no nome, mantendo as ultimas 30 copias.
#
# Desde que o app foi para o Cloud Run, a verdade esta no Postgres do Neon:
# copiar o data/tutory.db geraria um backup de dados congelados sem ninguem
# perceber. O destino continua sendo SQLite de proposito — abre em qualquer
# lugar sem servidor, e serve de plano de fuga se o Neon cair ou a conta
# acabar: basta apontar TUTORY_DB_PATH para o arquivo.
#
#     powershell -ExecutionPolicy Bypass -File scripts/backup.ps1

param(
    [string]$Destino = (Join-Path $env:OneDrive "Backups\Tutory-Flow"),
    [int]$Manter = 30
)

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$python = Join-Path $raiz ".venv\Scripts\python.exe"
$exportador = Join-Path $raiz "scripts\backup_banco.py"

if (-not (Test-Path $python)) { throw "Nao encontrei $python" }
if (-not (Test-Path $Destino)) { New-Item -ItemType Directory -Force -Path $Destino | Out-Null }

$carimbo = Get-Date -Format "yyyy-MM-dd_HHmm"
$alvo = Join-Path $Destino "tutory_$carimbo.db"

Push-Location $raiz
try {
    & $python $exportador $alvo
    if ($LASTEXITCODE -ne 0) { throw "backup falhou - nada foi gravado" }
} finally {
    Pop-Location
}

$tamanho = [math]::Round((Get-Item $alvo).Length / 1KB, 1)
Write-Host "Backup: $alvo ($tamanho KB)" -ForegroundColor Green

# --- descarta os mais antigos ---------------------------------------------
$antigos = Get-ChildItem -Path $Destino -Filter "tutory_*.db" |
    Sort-Object LastWriteTime -Descending |
    Select-Object -Skip $Manter

foreach ($arquivo in $antigos) {
    Remove-Item $arquivo.FullName -Force
    Write-Host "  removido antigo: $($arquivo.Name)" -ForegroundColor DarkGray
}

$total = (Get-ChildItem -Path $Destino -Filter "tutory_*.db").Count
Write-Host "$total copias guardadas em $Destino" -ForegroundColor DarkGray
