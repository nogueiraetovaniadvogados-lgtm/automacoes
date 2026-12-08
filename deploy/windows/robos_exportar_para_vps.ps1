# PASSO 1 da troca dos robos para a VPS (rodar no COMPUTADOR DO THIAGO, que hoje roda as rotinas).
# Desliga Vigia de publicacoes e CAPI Meta NESTE computador, espera terminarem, e deixa no X: (OneDrive) uma copia
# consistente do banco e o estado do CAPI, para o PASSO 2 (robos_importar_na_vps.bat, no computador do Wagner).
#   robos_exportar_para_vps.bat            -> Vigia + CAPI
#   robos_exportar_para_vps.bat todas      -> os 4 robos (Vigia, CAPI, Controladoria automatica, Producao de pecas)
#   robos_exportar_para_vps.bat voltar     -> desfaz: religa as rotinas aqui (se a VPS der problema)
#   (teste: -Teste nao desliga nada e grava na pasta indicada em -Destino)
param([string]$Acao = '', [switch]$Teste, [string]$Destino = 'X:\N&T - Transferencia VPS')
$ErrorActionPreference = 'Stop'
$Raiz = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Py = Join-Path $Raiz '.venv\Scripts\python.exe'
$Grupo = if ($Acao -eq 'todas') { 'todas' } else { 'vigia-capi' }
$Tarefas = @('Vigia de publicacoes', 'CAPI Meta (Infinitum)')
if ($Grupo -eq 'todas' -or $Acao -eq 'voltar') { $Tarefas += @('Controladoria automatica', 'Producao de pecas') }

function Escrever($t, $c = 'Gray') { Write-Host $t -ForegroundColor $c }

if ($Acao -eq 'voltar') {
    foreach ($n in $Tarefas) {
        if (Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue) { Enable-ScheduledTask -TaskName $n | Out-Null; Escrever "  religada aqui: $n" 'Green' }
    }
    Escrever 'Pronto: as rotinas voltaram a rodar neste computador. Desligue os timers na VPS antes (peca ao Claude).' 'Yellow'
    exit 0
}

Escrever ''
Escrever "PASSO 1: passar para a VPS: $($Tarefas -join ', ')" 'Cyan'
Escrever "Isto DESLIGA essas rotinas neste computador."
if ($Grupo -ne 'todas') { Escrever 'A Controladoria automatica e a Producao de pecas continuam aqui.' }
if (-not $Teste) {
    $ok = Read-Host 'Digite SIM para continuar'
    if ($ok -ne 'SIM') { Escrever 'Cancelado. Nada mudou.' 'Yellow'; exit 1 }
}
if (-not (Test-Path (Split-Path $Destino -Parent))) { Escrever "Nao achei $(Split-Path $Destino -Parent). O drive X: (OneDrive) esta conectado?" 'Red'; exit 1 }
New-Item -ItemType Directory -Force -Path $Destino | Out-Null

# 1. desliga e espera terminar
if (-not $Teste) {
    foreach ($n in $Tarefas) {
        if (Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue) { Disable-ScheduledTask -TaskName $n | Out-Null; Escrever "  desligada aqui: $n" }
        else { Escrever "  (nao existe aqui: $n)" 'Yellow' }
    }
    $limite = (Get-Date).AddMinutes(100)      # uma peca pode levar ate 90 min
    while ((Get-Date) -lt $limite) {
        $rodando = @($Tarefas | Where-Object { (Get-ScheduledTask -TaskName $_ -ErrorAction SilentlyContinue).State -eq 'Running' })
        if (-not $rodando.Count) { break }
        Escrever "  esperando terminar: $($rodando -join ', ')"; Start-Sleep -Seconds 20
    }
    if ($rodando.Count) { Escrever 'Uma rotina nao terminou em 100 min. Religando tudo; nada foi copiado.' 'Red'; & $PSCommandPath voltar; exit 1 }
}

# 2. copia consistente do banco (backup do SQLite, mesmo com o servidor ligado) + estado do CAPI
$db = Join-Path $Raiz 'SISTEMA\backend\sistema_esc.db'
$dbOut = Join-Path $Destino 'sistema_esc.db'
& $Py -c "import sqlite3,sys; a=sqlite3.connect(sys.argv[1]); b=sqlite3.connect(sys.argv[2]); a.backup(b); b.close(); print(sqlite3.connect(sys.argv[2]).execute('pragma integrity_check').fetchone()[0])" $db $dbOut
if ($LASTEXITCODE -ne 0) { Escrever 'Falhou a copia do banco. Religando as rotinas.' 'Red'; if (-not $Teste) { & $PSCommandPath voltar }; exit 1 }
$capi = Join-Path $Raiz 'config\capi_infinitum_state.json'
if (Test-Path $capi) { Copy-Item $capi (Join-Path $Destino 'capi_infinitum_state.json') -Force; Escrever '  estado do CAPI copiado' }
else { Escrever '  (sem estado do CAPI neste computador)' 'Yellow' }
# configuracoes da controladoria deste computador (sem senha), para a VPS decidir igual
if ($Grupo -eq 'todas') {
    Get-Content (Join-Path $Raiz 'config\.env') | Where-Object { $_ -match '^CONTROLADORIA_[A-Z_]+=' -and $_ -notmatch '^CONTROLADORIA_PASTA_CLIENTES=' } |
        Set-Content -Encoding utf8 (Join-Path $Destino 'config_rotinas.env')
    Escrever '  configuracoes da controladoria copiadas'
}
@{ grupo = $Grupo; tarefas = $Tarefas; em = (Get-Date).ToString('s'); computador = $env:COMPUTERNAME; teste = [bool]$Teste } |
    ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $Destino 'manifesto.json')

Escrever ''
Escrever "Pronto. Arquivos em: $Destino" 'Green'
Escrever 'Agora, no computador do Wagner: deploy\windows\robos_importar_na_vps.bat (as rotinas desligadas aqui ficam paradas ate la).' 'Green'
