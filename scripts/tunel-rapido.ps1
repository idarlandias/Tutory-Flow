# Tunel rapido (Quick Tunnel) do Cloudflare.
#
# Sobe o app e publica numa URL *.trycloudflare.com temporaria — sem conta,
# sem dominio, sem cartao. A URL muda a cada execucao e cai quando voce fecha
# esta janela.
#
# A protecao aqui e a senha do proprio app (TUTORY_SENHA no .env). SEM SENHA
# o script se recusa a abrir o tunel.
#
# Uso:  .\scripts\tunel-rapido.ps1

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz

# --- 1. exige senha configurada antes de expor qualquer coisa ---------------
$envFile = Join-Path $raiz ".env"
if (-not (Test-Path $envFile)) {
    throw "Arquivo .env nao encontrado. Copie o .env.example e defina TUTORY_SENHA."
}

$senha = (Get-Content $envFile | Where-Object { $_ -match '^TUTORY_SENHA=' }) -replace '^TUTORY_SENHA=', ''
if ([string]::IsNullOrWhiteSpace($senha)) {
    throw "TUTORY_SENHA esta vazio no .env. Defina uma senha antes de abrir o tunel."
}

$usuario = (Get-Content $envFile | Where-Object { $_ -match '^TUTORY_USUARIO=' }) -replace '^TUTORY_USUARIO=', ''
if ([string]::IsNullOrWhiteSpace($usuario)) { $usuario = "idarlan" }

# --- 2. sobe o app se ainda nao estiver de pe -------------------------------
$emPe = Test-NetConnection -ComputerName localhost -Port 8600 -InformationLevel Quiet -WarningAction SilentlyContinue
if (-not $emPe) {
    Write-Host "Subindo o Tutory-Flow na porta 8600..." -ForegroundColor Cyan
    Start-Process -FilePath ".\.venv\Scripts\python.exe" `
                  -ArgumentList "-m", "uvicorn", "app.main:app", "--port", "8600" `
                  -WorkingDirectory $raiz -WindowStyle Minimized
    Start-Sleep -Seconds 5
} else {
    Write-Host "Tutory-Flow ja esta rodando na porta 8600." -ForegroundColor Green
}

# --- 3. abre o tunel --------------------------------------------------------
Write-Host ""
Write-Host "Abrindo tunel. Procure a URL https://*.trycloudflare.com abaixo." -ForegroundColor Cyan
Write-Host "Login no navegador: usuario '$usuario' + a senha do .env" -ForegroundColor Yellow
Write-Host "Ctrl+C encerra o tunel (a URL para de funcionar na hora)." -ForegroundColor DarkGray
Write-Host ""

cloudflared tunnel --url http://localhost:8600
