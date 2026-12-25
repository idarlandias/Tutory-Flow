# Abre o Tutory-Flow como aplicativo, apontando para a nuvem.
#
# Nao sobe servidor nenhum no PC: o app vive no Cloud Run e os dados no
# Postgres do Neon. O atalho da area de trabalho chama este script.
#
# Antes este script subia uma instancia local na porta 8601. Ela ficou
# redundante quando o app foi para a nuvem — as duas liam o MESMO banco, e a
# local ainda custava um processo Python ligado o tempo todo.
#
# Se um dia precisar rodar local de novo (Neon fora do ar, conta encerrada):
#   1. restaure um backup do Google Drive para data/tutory.db
#   2. comente TUTORY_DATABASE_URL no .env
#   3. rode scripts/instalar-servicos.ps1 e troque $url abaixo por
#      http://127.0.0.1:8601/

$ErrorActionPreference = "Stop"

$url = "https://tutory-flow-180261925282.southamerica-east1.run.app/"

# --app abre sem barra de endereco e com icone proprio na barra de tarefas
$navegadores = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe",
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
    "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
)
$navegador = $navegadores | Where-Object { Test-Path $_ } | Select-Object -First 1

if ($navegador) {
    Start-Process -FilePath $navegador -ArgumentList "--app=$url"
} else {
    Start-Process $url   # navegador padrao, janela comum
}
