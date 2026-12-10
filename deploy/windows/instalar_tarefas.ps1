# ==========================================================================
#  Instala o sistema numa maquina Windows: ambiente Python + tarefas do Agendador.
#  Chamado por instalar_tarefas.bat (duplo clique). Pode rodar de novo quantas vezes quiser:
#  recria as tarefas por cima, sem duplicar.
#
#  -Modo completo   servidor + TODAS as rotinas (controladoria, pecas, vigia, sync, CAPI).
#                   So UMA maquina do escritorio pode estar assim, senao os cards e os
#                   eventos do Meta saem em dobro.
#  -Modo servidor   so o servidor do sistema (http://localhost:8000), sem rotinas.
#  -Modo remover    apaga as 6 tarefas desta maquina (para passar as rotinas para outra).
# ==========================================================================
param([ValidateSet('completo', 'servidor', 'remover', '')] [string]$Modo = '')

$ErrorActionPreference = 'Stop'
$Win  = $PSScriptRoot
$Raiz = (Resolve-Path (Join-Path $Win '..\..')).Path
$Py   = Join-Path $Raiz '.venv\Scripts\python.exe'
$Vbs  = Join-Path $Win 'oculto.vbs'

# nome da tarefa -> .bat que ela chama
$Rotinas = [ordered]@{
    'Sync ADVBOX Infinitum'    = 'advbox_infinitum.bat'
    'Controladoria automatica' = 'controladoria_auto.bat'
    'Producao de pecas'        = 'controladoria_pecas.bat'
    'Vigia de publicacoes'     = 'vigia_publicacoes.bat'
    'CAPI Meta (Infinitum)'    = 'capi_meta.bat'
    'Relatorio da manha'       = 'relatorio_manha.bat'
    'Pagina do relatorio'      = 'relatorio_servidor.bat'
    'Aplicar validacoes'       = 'relatorio_aplicar.bat'
    'Baixa de tarefas do card' = 'baixa_tarefas_card.bat'
}
$Servidor = 'Servidor do sistema'

function Escrever($txt, $cor = 'Gray') { Write-Host $txt -ForegroundColor $cor }

function Remover-Tarefas {
    foreach ($n in @($Servidor) + $Rotinas.Keys) {
        if (Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue) {
            Stop-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue
            Unregister-ScheduledTask -TaskName $n -Confirm:$false
            Escrever "  removida: $n"
        }
    }
}

function Criar-Tarefa($nome, $bat, $gatilho) {
    $acao = New-ScheduledTaskAction -Execute "$env:WINDIR\System32\wscript.exe" `
        -Argument "//B //Nologo `"$Vbs`" `"$(Join-Path $Win $bat)`"" -WorkingDirectory $Raiz
    $cfg = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2)
    $quem = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
    if (Get-ScheduledTask -TaskName $nome -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $nome -Confirm:$false
    }
    Register-ScheduledTask -TaskName $nome -Action $acao -Trigger $gatilho -Settings $cfg -Principal $quem | Out-Null
    Escrever "  ok: $nome" 'Green'
}

function Diario($hora, $cada, $duracao) {
    $t = New-ScheduledTaskTrigger -Daily -At $hora
    if ($cada) {
        # o gatilho diario do PowerShell nao aceita repeticao direto: empresta a de um gatilho -Once
        $rep = (New-ScheduledTaskTrigger -Once -At $hora -RepetitionInterval $cada -RepetitionDuration $duracao).Repetition
        $t.Repetition = $rep
    }
    return $t
}

Escrever ''
Escrever "Sistema do escritorio - instalador ($Raiz)" 'Cyan'

if (-not $Modo) {
    Escrever ''
    Escrever 'Esta maquina vai rodar as ROTINAS AUTOMATICAS (controladoria, pecas, vigia, sync, CAPI)?'
    Escrever 'So UMA maquina do escritorio pode rodar as rotinas, senao tudo sai em dobro.' 'Yellow'
    Escrever '  [1] Sim - servidor + todas as rotinas'
    Escrever '  [2] Nao - so o servidor do sistema (tela em http://localhost:8000)'
    Escrever '  [3] Remover as tarefas desta maquina'
    $r = Read-Host 'Escolha 1, 2 ou 3'
    $Modo = @{ '1' = 'completo'; '2' = 'servidor'; '3' = 'remover' }[$r.Trim()]
    if (-not $Modo) { Escrever 'Opcao invalida. Nada foi alterado.' 'Red'; exit 1 }
}

if ($Modo -eq 'remover') {
    Remover-Tarefas
    Escrever 'Tarefas removidas.' 'Green'; exit 0
}

# ---------- 1. pre-requisitos ----------
$env_ = Join-Path $Raiz 'config\.env'
if (-not (Test-Path $env_)) {
    Escrever ''
    Escrever 'FALTA config\.env (tokens e senhas, nao vem pelo git).' 'Red'
    Escrever 'Copie o config\.env da outra maquina (pendrive ou OneDrive) para:' 'Red'
    Escrever "  $env_" 'Red'
    exit 1
}
if (-not (Test-Path $Py)) {
    $sis = Get-Command python -ErrorAction SilentlyContinue
    if (-not $sis) { Escrever 'Instale o Python 3.11+ (python.org, marque "Add to PATH") e rode de novo.' 'Red'; exit 1 }
    Escrever 'Criando o ambiente Python (.venv), pode levar alguns minutos...'
    & $sis.Source -m venv (Join-Path $Raiz '.venv')
    if ($LASTEXITCODE) { exit 1 }
}
Escrever 'Instalando/atualizando pacotes...'
& $Py -m pip install -q --upgrade pip
& $Py -m pip install -q -r (Join-Path $Raiz 'SISTEMA\backend\requirements.txt')
if ($LASTEXITCODE) { Escrever 'Falhou a instalacao dos pacotes.' 'Red'; exit 1 }
New-Item -ItemType Directory -Force (Join-Path $Raiz 'logs') | Out-Null

# ---------- 2. tarefas ----------
Escrever ''
Escrever 'Criando tarefas do Agendador...'
Criar-Tarefa $Servidor 'servidor_auto.bat' (New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME")

if ($Modo -eq 'completo') {
    Criar-Tarefa 'Sync ADVBOX Infinitum'    'advbox_infinitum.bat'    (Diario '07:30' $null $null)
    Criar-Tarefa 'Controladoria automatica' 'controladoria_auto.bat'  (Diario '07:00' (New-TimeSpan -Minutes 30) (New-TimeSpan -Hours 13 -Minutes 30))
    Criar-Tarefa 'Producao de pecas'        'controladoria_pecas.bat' (Diario '07:05' (New-TimeSpan -Minutes 15) (New-TimeSpan -Hours 15))
    Criar-Tarefa 'Vigia de publicacoes'     'vigia_publicacoes.bat'   (Diario '07:00' (New-TimeSpan -Hours 1) (New-TimeSpan -Hours 14))
    Criar-Tarefa 'CAPI Meta (Infinitum)'    'capi_meta.bat'           (Diario '07:17' (New-TimeSpan -Hours 1) (New-TimeSpan -Hours 16))
    # relatorio da manha (novo modelo da controladoria, 08/12/2026): envio as 8h; a pagina e o tunel sobem no logon
    # e sao conferidos de hora em hora
    Criar-Tarefa 'Relatorio da manha'       'relatorio_manha.bat'     (Diario '08:00' $null $null)
    Criar-Tarefa 'Pagina do relatorio'      'relatorio_servidor.bat'  (Diario '06:50' (New-TimeSpan -Hours 1) (New-TimeSpan -Hours 16))
    Criar-Tarefa 'Aplicar validacoes'       'relatorio_aplicar.bat'   (Diario '07:00' (New-TimeSpan -Minutes 10) (New-TimeSpan -Hours 16))
    # card da Controladoria concluido -> baixa as tarefas de prazo dele (10/12/2026)
    Criar-Tarefa 'Baixa de tarefas do card' 'baixa_tarefas_card.bat' (Diario '07:03' (New-TimeSpan -Minutes 10) (New-TimeSpan -Hours 16))
} else {
    foreach ($n in $Rotinas.Keys) {
        if (Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue) {
            Unregister-ScheduledTask -TaskName $n -Confirm:$false; Escrever "  removida (modo servidor): $n"
        }
    }
}

# ---------- 3. sobe o servidor agora ----------
Start-ScheduledTask -TaskName $Servidor
Start-Sleep -Seconds 10
try {
    $ok = (Invoke-WebRequest 'http://127.0.0.1:8000/' -UseBasicParsing -TimeoutSec 15).StatusCode -eq 200
} catch { $ok = $false }

Escrever ''
if ($ok) { Escrever 'Servidor no ar: http://localhost:8000' 'Green' }
else     { Escrever "Servidor nao respondeu ainda. Veja $Raiz\logs\servidor.log" 'Yellow' }
Escrever "Modo instalado: $Modo" 'Cyan'
Escrever 'Logs das rotinas: pasta logs\ (controladoria-auto.log, vigia-publicacoes.log, capi-meta.log...)'
