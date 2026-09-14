# Abre o Tutory-Flow como aplicativo, sem pedir senha.
#
# Sobe (se preciso) uma instancia LOCAL na porta 8601, presa em 127.0.0.1 e sem
# senha, e abre o navegador em modo app — janela limpa, sem barra de endereco.
#
# Por que sem senha: a senha existe para proteger o tunel publico, que aponta
# para a porta 8600. A 8601 so aceita conexao da propria maquina, entao nao ha
# o que proteger — e assim nenhuma senha fica guardada em arquivo.
#
# Chamado pelo atalho da area de trabalho (veja scripts/criar-atalho.ps1).

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz

$porta = 8601
$url = "http://127.0.0.1:$porta/"
$python = Join-Path $raiz ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    [System.Windows.Forms.MessageBox]::Show(
        "Ambiente virtual nao encontrado em .venv. Rode: python -m venv .venv e instale o requirements.txt",
        "Tutory-Flow") | Out-Null
    exit 1
}

# --- sobe o servidor local se ainda nao estiver de pe ----------------------
$emPe = Test-NetConnection -ComputerName 127.0.0.1 -Port $porta `
    -InformationLevel Quiet -WarningAction SilentlyContinue

if (-not $emPe) {
    # No Windows, $env:X = "" APAGA a variavel em vez de deixa-la vazia — por
    # isso a instancia local usa um sinalizador proprio em vez de zerar a senha.
    $env:TUTORY_SEM_SENHA = "1"
    Start-Process -FilePath $python `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$porta" `
        -WorkingDirectory $raiz -WindowStyle Hidden

    # espera o servidor responder antes de abrir a janela
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 400
        try {
            $r = Invoke-WebRequest -Uri "$url`health" -UseBasicParsing -TimeoutSec 2
            if ($r.StatusCode -eq 200) { break }
        } catch { }
    }
}

# --- abre em modo aplicativo ----------------------------------------------
$navegadores = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe",
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
    "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
)
$navegador = $navegadores | Where-Object { Test-Path $_ } | Select-Object -First 1

if ($navegador) {
    # --app abre sem barra de endereco e com icone proprio na barra de tarefas
    Start-Process -FilePath $navegador -ArgumentList "--app=$url"
} else {
    Start-Process $url   # navegador padrao, janela comum
}
