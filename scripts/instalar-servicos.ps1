# Faz o Tutory-Flow subir junto com o Windows.
#
#     powershell -ExecutionPolicy Bypass -File scripts/instalar-servicos.ps1
#
# Registra a instancia local no logon do usuario:
#   - "Tutory-Flow local"  porta 8601 SEM senha, presa em 127.0.0.1
#
# ATENCAO: no uso normal voce NAO precisa disto. O acesso e o Cloud Run, e o
# atalho da area de trabalho abre o link da nuvem direto — o PC nao roda
# servidor nenhum.
#
# Este script existe para o plano de fuga: se o Neon sair do ar ou a conta
# acabar, restaure um backup do Google Drive para data/tutory.db, comente
# TUTORY_DATABASE_URL no .env, rode este script e aponte a $url do
# abrir-tutory.ps1 para http://127.0.0.1:8601/.
#
# Para remover:
#   Unregister-ScheduledTask -TaskName "Tutory-Flow local" -Confirm:$false

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$python = Join-Path $raiz ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) { throw "Nao encontrei $python" }

function Registrar-Instancia {
    param(
        [string]$Nome,
        [int]$Porta,
        [bool]$SemSenha,
        [string]$Descricao
    )

    # O lancador VBS inicia o uvicorn com janela oculta. Ver comentarios no
    # proprio subir-oculto.vbs: pythonw quebra o logging e o principal S4U do
    # agendador, que seria o caminho limpo, exige elevacao.
    $vbs = Join-Path $raiz "scripts\subir-oculto.vbs"
    $argumentos = "`"$vbs`" $Porta"
    if ($SemSenha) { $argumentos += " --env-file .env.local" }

    $acao = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\wscript.exe" `
        -Argument $argumentos -WorkingDirectory $raiz

    $gatilho = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME


    # sem limite de tempo: e um servidor, roda o dia inteiro
    $config = New-ScheduledTaskSettingsSet `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit ([TimeSpan]::Zero) `
        -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

    Register-ScheduledTask -TaskName $Nome -Action $acao -Trigger $gatilho `
        -Settings $config -Description $Descricao -Force | Out-Null

    Write-Host "  $Nome  (porta $Porta$(if ($SemSenha) { ', sem senha, so local' } else { ', com senha' }))" -ForegroundColor Green
}

Write-Host "Registrando tarefa de inicializacao:" -ForegroundColor Cyan
Registrar-Instancia -Nome "Tutory-Flow local" -Porta 8601 -SemSenha $true `
    -Descricao "Instancia local do Tutory-Flow, usada pelo atalho da area de trabalho"

Write-Host ""
Write-Host "Sobe sozinha no proximo logon. Para iniciar agora:" -ForegroundColor DarkGray
Write-Host "  Start-ScheduledTask -TaskName 'Tutory-Flow local'" -ForegroundColor DarkGray
