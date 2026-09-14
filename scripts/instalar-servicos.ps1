# Faz o Tutory-Flow subir junto com o Windows.
#
#     powershell -ExecutionPolicy Bypass -File scripts/instalar-servicos.ps1
#
# Registra duas tarefas no Agendador, ambas no logon do usuario:
#   - "Tutory-Flow servidor"  porta 8600 COM senha (e onde o tunel bate)
#   - "Tutory-Flow local"     porta 8601 SEM senha, presa em 127.0.0.1
#
# O tunel em si NAO entra aqui: o tunel rapido gera uma URL nova a cada
# execucao, entao subir sozinho so criaria um endereco que voce nao conhece.
# Para tunel fixo, use um tunel nomeado do Cloudflare com dominio proprio e
# depois `cloudflared service install` (veja o README).
#
# Para remover:
#   Unregister-ScheduledTask -TaskName "Tutory-Flow servidor" -Confirm:$false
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

    # O uvicorn e chamado por um cmd wrapper para conseguir definir a variavel
    # de ambiente por tarefa — Register-ScheduledTask nao tem campo para isso.
    $env_prefixo = if ($SemSenha) { "set TUTORY_SEM_SENHA=1&& " } else { "" }
    $comando = "$env_prefixo`"$python`" -m uvicorn app.main:app --host 127.0.0.1 --port $Porta"

    $acao = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\cmd.exe" `
        -Argument "/c $comando" -WorkingDirectory $raiz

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

Write-Host "Registrando tarefas de inicializacao:" -ForegroundColor Cyan
Registrar-Instancia -Nome "Tutory-Flow servidor" -Porta 8600 -SemSenha $false `
    -Descricao "Instancia autenticada do Tutory-Flow, usada pelo tunel"
Registrar-Instancia -Nome "Tutory-Flow local" -Porta 8601 -SemSenha $true `
    -Descricao "Instancia local do Tutory-Flow, usada pelo atalho da area de trabalho"

Write-Host ""
Write-Host "Sobem sozinhas no proximo logon. Para iniciar agora:" -ForegroundColor DarkGray
Write-Host "  Start-ScheduledTask -TaskName 'Tutory-Flow servidor'" -ForegroundColor DarkGray
Write-Host "  Start-ScheduledTask -TaskName 'Tutory-Flow local'" -ForegroundColor DarkGray
