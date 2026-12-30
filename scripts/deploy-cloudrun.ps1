# Publica o Tutory-Flow no Google Cloud Run.
#
# Pre-requisitos (uma vez so):
#   1. Um banco Postgres no Neon (neon.tech) — plano free, sem cartao.
#      Copie a connection string, algo como:
#      postgresql://usuario:senha@ep-xxx.sa-east-1.aws.neon.tech/neondb?sslmode=require
#   2. Guarde ela em .env.deploy na raiz do projeto (arquivo ja ignorado no git):
#        TUTORY_DATABASE_URL=postgresql://...
#        TUTORY_SENHA=sua-senha-do-app
#   3. Conta de faturamento ligada ao projeto GCP (nao cobra dentro do free tier).
#
# Depois:
#   powershell -ExecutionPolicy Bypass -File scripts/deploy-cloudrun.ps1 -Projeto meu-projeto
#
# A regiao padrao e southamerica-east1 (Sao Paulo): menor latencia daqui e o
# free tier do Cloud Run vale em qualquer regiao.

param(
    [Parameter(Mandatory = $true)][string]$Projeto,
    [string]$Regiao = "southamerica-east1",
    [string]$Servico = "tutory-flow"
)

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz

$envDeploy = Join-Path $raiz ".env.deploy"
if (-not (Test-Path $envDeploy)) {
    throw "Crie o .env.deploy com TUTORY_DATABASE_URL e TUTORY_SENHA (veja o cabecalho deste script)."
}

# le as variaveis sem imprimir os valores na tela
$vars = @{}
foreach ($linha in Get-Content $envDeploy) {
    if ($linha -match '^\s*#' -or $linha -notmatch '=') { continue }
    $nome, $valor = $linha -split '=', 2
    $vars[$nome.Trim()] = $valor.Trim()
}

foreach ($obrigatoria in @("TUTORY_DATABASE_URL", "TUTORY_SENHA")) {
    if (-not $vars[$obrigatoria]) { throw "$obrigatoria faltando em .env.deploy" }
}

Write-Host "Projeto : $Projeto" -ForegroundColor Cyan
Write-Host "Regiao  : $Regiao" -ForegroundColor Cyan
Write-Host "Servico : $Servico" -ForegroundColor Cyan
Write-Host ""

# --project explicito de proposito: `gcloud config set project` mudaria o
# projeto padrao da maquina e afetaria seus outros trabalhos no GCP.
Write-Host "Habilitando APIs necessarias..." -ForegroundColor DarkGray
& gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com --project $Projeto

# --env-vars-file em vez de --set-env-vars: a connection string do Postgres
# contem "@" (separando senha e host) e ":" e "/", que quebram qualquer
# delimitador de linha de comando. Ja custou um deploy: usando "@" como
# delimitador, o gcloud partiu a URL na senha e o SQLAlchemy tentou ler o
# resto como numero de porta — com a senha aparecendo no log de erro.
$envFile = Join-Path $env:TEMP "tutory-env-$(Get-Random).yaml"
$usuario = if ($vars['TUTORY_USUARIO']) { $vars['TUTORY_USUARIO'] } else { 'idarlan' }

# aspas simples no YAML: o valor vai literal, e '' escapa aspas internas
function Yaml-Escape([string]$v) { "'" + $v.Replace("'", "''") + "'" }

$linhas = @(
    "TUTORY_DATABASE_URL: $(Yaml-Escape $vars['TUTORY_DATABASE_URL'])",
    "TUTORY_SENHA: $(Yaml-Escape $vars['TUTORY_SENHA'])",
    "TUTORY_USUARIO: $(Yaml-Escape $usuario)",
    "TUTORY_TZ: 'America/Fortaleza'"
)

# Cobranca diaria no Telegram: opcional. Sem estas tres o app sobe igual,
# so sem notificacao — por isso nao entram na checagem de obrigatorias.
foreach ($opcional in @("TUTORY_TELEGRAM_TOKEN", "TUTORY_TELEGRAM_CHAT_ID", "TUTORY_CRON_TOKEN", "TUTORY_BOT_TOKEN", "TUTORY_COBRANCA_HORA",
                       # entrada pelo Google: as tres primeiras ligam o botao; sem elas, so a senha
                       "TUTORY_GOOGLE_CLIENT_ID", "TUTORY_GOOGLE_CLIENT_SECRET", "TUTORY_GOOGLE_EMAILS", "TUTORY_SESSAO_SEGREDO")) {
    if ($vars[$opcional]) {
        $linhas += "${opcional}: $(Yaml-Escape $vars[$opcional])"
    }
}

$linhas | Set-Content -Path $envFile -Encoding utf8

Write-Host "Construindo e publicando (leva alguns minutos na primeira vez)..." -ForegroundColor Cyan
& gcloud run deploy $Servico `
    --source . `
    --project $Projeto `
    --region $Regiao `
    --platform managed `
    --allow-unauthenticated `
    --port 8080 `
    --memory 512Mi `
    --cpu 1 `
    --min-instances 0 `
    --max-instances 2 `
    --env-vars-file $envFile

$codigo = $LASTEXITCODE
Remove-Item $envFile -Force -ErrorAction SilentlyContinue   # o arquivo tem segredo
if ($codigo -ne 0) { throw "deploy falhou" }

$url = (& gcloud run services describe $Servico --project $Projeto --region $Regiao --format "value(status.url)")
Write-Host ""
Write-Host "No ar: $url" -ForegroundColor Green
Write-Host "Entre com o usuario e a senha do .env.deploy." -ForegroundColor DarkGray
Write-Host ""
Write-Host "min-instances=0: o servico dorme sem uso e nao gasta." -ForegroundColor DarkGray
Write-Host "A primeira visita depois de um tempo parado leva ~3-5s para acordar." -ForegroundColor DarkGray
