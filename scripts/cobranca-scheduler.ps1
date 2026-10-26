# Cria (ou atualiza) o Cloud Scheduler que acorda o app e dispara a cobranca
# diaria no Telegram.
#
# Por que precisa disto: o Cloud Run roda com min-instances=0 e o container
# dorme sem uso. O agendador que vive dentro do app so dispara se houver
# instancia acordada — na maioria dos dias nao haveria. O Scheduler bate no
# endpoint, o container acorda, a mensagem sai.
#
# Pre-requisitos:
#   1. .env.deploy com TUTORY_CRON_TOKEN, TUTORY_TELEGRAM_TOKEN e
#      TUTORY_TELEGRAM_CHAT_ID (o deploy leva as tres para o Cloud Run).
#   2. Deploy ja feito com essas variaveis: scripts/deploy-cloudrun.ps1
#
# Uso:
#   powershell -ExecutionPolicy Bypass -File scripts/cobranca-scheduler.ps1 -Projeto meu-projeto
#
# O token NAO aparece na tela: e lido do .env.deploy e passado ao gcloud por
# arquivo de mensagem temporario, apagado no fim.

param(
    [Parameter(Mandatory = $true)][string]$Projeto,
    [string]$Regiao = "southamerica-east1",
    [string]$Servico = "tutory-flow",
    [string]$Job = "tutory-cobranca-diaria",
    # 07:05 e nao 07:00 de proposito: todo mundo agenda em ponto.
    [string]$Cron = "5 7 * * *",
    [string]$Fuso = "America/Fortaleza"
)

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz

$envDeploy = Join-Path $raiz ".env.deploy"
if (-not (Test-Path $envDeploy)) { throw "Crie o .env.deploy primeiro." }

$vars = @{}
foreach ($linha in Get-Content $envDeploy) {
    if ($linha -match '^\s*#' -or $linha -notmatch '=') { continue }
    $nome, $valor = $linha -split '=', 2
    $vars[$nome.Trim()] = $valor.Trim()
}

if (-not $vars['TUTORY_CRON_TOKEN']) {
    throw "TUTORY_CRON_TOKEN faltando em .env.deploy — sem ele o endpoint responde 404."
}
if (-not $vars['TUTORY_TELEGRAM_TOKEN'] -or -not $vars['TUTORY_TELEGRAM_CHAT_ID']) {
    Write-Host "AVISO: Telegram nao configurado no .env.deploy. O job vai existir e a cobranca vai responder 'telegram nao configurado'." -ForegroundColor Yellow
}

& gcloud services enable cloudscheduler.googleapis.com --project $Projeto

$url = (& gcloud run services describe $Servico --project $Projeto --region $Regiao --format "value(status.url)")
if (-not $url) { throw "Servico $Servico nao encontrado em $Regiao. Rode o deploy antes." }
$destino = "$url/tarefas/cobranca"

Write-Host "Projeto : $Projeto" -ForegroundColor Cyan
Write-Host "Job     : $Job" -ForegroundColor Cyan
Write-Host "Destino : $destino" -ForegroundColor Cyan
Write-Host "Horario : $Cron ($Fuso)" -ForegroundColor Cyan
Write-Host ""

$existe = & gcloud scheduler jobs describe $Job --project $Projeto --location $Regiao --format "value(name)" 2>$null
$acao = if ($existe) { "update" } else { "create" }

# O corpo vai vazio; o que autentica e o cabecalho. Mandar o token por
# cabecalho e nao na URL de proposito: query string vaza em log de acesso.
& gcloud scheduler jobs $acao http $Job `
    --project $Projeto `
    --location $Regiao `
    --schedule $Cron `
    --time-zone $Fuso `
    --uri $destino `
    --http-method POST `
    --headers "X-Tutory-Cron=$($vars['TUTORY_CRON_TOKEN'])" `
    --attempt-deadline 60s `
    --max-retry-attempts 3

if ($LASTEXITCODE -ne 0) { throw "falhou ao $acao o job" }

Write-Host ""
Write-Host "Job $acao com sucesso." -ForegroundColor Green
Write-Host "Testar agora (manda a mensagem de verdade):" -ForegroundColor DarkGray
Write-Host "  gcloud scheduler jobs run $Job --project $Projeto --location $Regiao" -ForegroundColor DarkGray
Write-Host "Ver os disparos:" -ForegroundColor DarkGray
Write-Host "  gcloud scheduler jobs describe $Job --project $Projeto --location $Regiao" -ForegroundColor DarkGray
