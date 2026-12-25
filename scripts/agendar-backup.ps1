# Registra o backup diario no Agendador de Tarefas do Windows.
#
#     powershell -ExecutionPolicy Bypass -File scripts/agendar-backup.ps1
#
# Roda todo dia as 22h. Se o PC estiver desligado na hora, a tarefa executa
# assim que ligar. Para remover:
#     Unregister-ScheduledTask -TaskName "Tutory-Flow backup" -Confirm:$false

# A copia vai para o Google Drive. Outro destino:
#     ... -File scripts/agendar-backup.ps1 -Destino "D:\Backups\Tutory-Flow"

param(
    [string]$Hora = "22:00",
    [string]$Destino = "H:\Meu Drive\Backups\Tutory-Flow"
)

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$script = Join-Path $raiz "scripts\backup.ps1"
$nome = "Tutory-Flow backup"

if (-not (Test-Path $script)) { throw "Nao encontrei $script" }

# Drive fechado ou com outra letra: melhor avisar agora do que falhar as 22h.
$unidade = Split-Path -Qualifier $Destino
if (-not (Test-Path "$unidade\")) {
    throw "A unidade $unidade nao esta disponivel. Abra o Google Drive ou passe -Destino."
}

$acao = New-ScheduledTaskAction `
    -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`" -Destino `"$Destino`"" `
    -WorkingDirectory $raiz

$gatilho = New-ScheduledTaskTrigger -Daily -At $Hora

# StartWhenAvailable: se o PC estava desligado as 22h, roda quando ligar.
# Sem exigir energia da tomada, senao nao roda no notebook na bateria.
$config = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10)

Register-ScheduledTask -TaskName $nome -Action $acao -Trigger $gatilho `
    -Settings $config -Description "Copia diaria do banco do Tutory-Flow para $Destino" `
    -Force | Out-Null

Write-Host "Tarefa '$nome' agendada para todo dia as $Hora, em $Destino." -ForegroundColor Green
Write-Host "Testar agora:  Start-ScheduledTask -TaskName '$nome'" -ForegroundColor DarkGray
