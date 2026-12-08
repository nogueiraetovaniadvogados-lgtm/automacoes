# PASSO 2 da troca dos robos para a VPS (rodar no COMPUTADOR DO WAGNER, que tem a chave SSH das VPS).
# Pega o que o PASSO 1 deixou no X:, poe o banco do Thiago na VPS 1 (guardando o anterior), o estado do CAPI na
# VPS 2, e liga os timers: esc-vigia-publicacoes (VPS 1) e esc-capi (VPS 2). No fim apaga a copia do X:.
#   -Teste: envia e confere tudo, mas nao troca o banco nem liga timer.
param([switch]$Teste, [string]$Origem = 'X:\N&T - Transferencia VPS')
$ErrorActionPreference = 'Stop'
$Chave = Join-Path $env:USERPROFILE '.ssh\nt_vps_oracle'
$Vps1 = 'ubuntu@137.131.145.199'; $Vps2 = 'ubuntu@147.15.4.16'
$Ssh = @('-i', $Chave, '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=20')
function Escrever($t, $c = 'Gray') { Write-Host $t -ForegroundColor $c }
function Falhou($t) { Escrever $t 'Red'; Escrever 'As rotinas continuam paradas no computador do Thiago: rode la "robos_exportar_para_vps.bat voltar" se precisar.' 'Yellow'; exit 1 }

$man = Join-Path $Origem 'manifesto.json'
if (-not (Test-Path $man)) { Falhou "Nao achei $man. Rode antes o PASSO 1 no computador do Thiago." }
$m = Get-Content $man -Raw | ConvertFrom-Json
$idade = (Get-Date) - [datetime]$m.em
Escrever "Exportado de $($m.computador) em $($m.em) (ha $([int]$idade.TotalMinutes) min), grupo $($m.grupo)." 'Cyan'
if ($m.teste -and -not $Teste) { Falhou 'Esta exportacao foi de TESTE (as rotinas nao foram desligadas la). Nao vou trocar nada.' }
if ($idade.TotalHours -gt 12) { Falhou 'Exportacao com mais de 12 horas: o banco ja ficou para tras. Rode o PASSO 1 de novo.' }
$db = Join-Path $Origem 'sistema_esc.db'
if (-not (Test-Path $db)) { Falhou 'Falta sistema_esc.db na pasta.' }

# scripts da VPS em arquivo (LF), para nao depender das aspas do PowerShell
$tmp = Join-Path $env:TEMP ('nt_troca_' + (Get-Date -Format 'yyyyMMddHHmmss')); New-Item -ItemType Directory -Force $tmp | Out-Null
$sh1 = @'
#!/bin/bash
# $1 = teste|valer
set -e
DB=/opt/escritorio/SISTEMA/backend/sistema_esc.db
NOVO=/tmp/nt_db_novo.sqlite
R=$(/opt/escritorio/venv/bin/python -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); print(c.execute("pragma integrity_check").fetchone()[0], c.execute("select count(*) from usuarios").fetchone()[0])' $NOVO)
echo "banco recebido: integridade/usuarios = $R"
case "$R" in ok*) ;; *) echo "BANCO COM PROBLEMA"; exit 3;; esac
if [ "$1" != "valer" ]; then rm -f $NOVO $NOVO-wal $NOVO-shm; echo "teste: nada trocado"; exit 0; fi
B=/opt/escritorio/backups/troca_robos_$(date +%Y%m%d_%H%M%S); mkdir -p $B
systemctl stop esc-sistema
for f in $DB $DB-wal $DB-shm; do [ -e $f ] && mv $f $B/; done
DONO=$(stat -c %U:%G /opt/escritorio/SISTEMA/backend)
install -o ${DONO%:*} -g ${DONO#*:} -m 640 $NOVO $DB && rm -f $NOVO $NOVO-wal $NOVO-shm
systemctl start esc-sistema
systemctl enable --now esc-vigia-publicacoes.timer
echo "banco anterior em $B"; systemctl is-active esc-sistema esc-vigia-publicacoes.timer
'@
$sh2 = @'
#!/bin/bash
# $1 = teste|valer
set -e
E=/opt/escritorio/config/capi_infinitum_state.json
if [ -f /tmp/nt_capi_state.json ]; then
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1], encoding="utf-8-sig")); print("estado do CAPI recebido:", len(d), "registros")' /tmp/nt_capi_state.json
fi
if [ "$1" != "valer" ]; then rm -f /tmp/nt_capi_state.json; echo "teste: nada trocado"; exit 0; fi
if [ -f /tmp/nt_capi_state.json ]; then
  [ -f $E ] && cp $E $E.antes_$(date +%Y%m%d_%H%M%S)
  install -o escmkt -g escmkt -m 640 /tmp/nt_capi_state.json $E && rm -f /tmp/nt_capi_state.json
fi
systemctl enable --now esc-capi.timer
systemctl is-active esc-capi.timer
'@
[IO.File]::WriteAllText((Join-Path $tmp 'vps1.sh'), $sh1.Replace("`r`n", "`n"))
[IO.File]::WriteAllText((Join-Path $tmp 'vps2.sh'), $sh2.Replace("`r`n", "`n"))
$modo = if ($Teste) { 'teste' } else { 'valer' }

Escrever '1/2 VPS 1 (Vigia + banco)...'
& scp @Ssh -q $db "${Vps1}:/tmp/nt_db_novo.sqlite"; if ($LASTEXITCODE) { Falhou 'Falhou o envio do banco.' }
& scp @Ssh -q (Join-Path $tmp 'vps1.sh') "${Vps1}:/tmp/nt_troca.sh"; if ($LASTEXITCODE) { Falhou 'Falhou o envio do script.' }
& ssh @Ssh $Vps1 "sudo bash /tmp/nt_troca.sh $modo; s=`$?; rm -f /tmp/nt_troca.sh; exit `$s"; if ($LASTEXITCODE) { Falhou 'A VPS 1 recusou a troca (veja acima).' }

Escrever '2/2 VPS 2 (CAPI)...'
$capi = Join-Path $Origem 'capi_infinitum_state.json'
if (Test-Path $capi) { & scp @Ssh -q $capi "${Vps2}:/tmp/nt_capi_state.json"; if ($LASTEXITCODE) { Falhou 'Falhou o envio do estado do CAPI.' } }
else { Escrever '  (sem estado do CAPI: ele parte do zero e so manda eventos dentro da janela do Meta)' 'Yellow' }
& scp @Ssh -q (Join-Path $tmp 'vps2.sh') "${Vps2}:/tmp/nt_troca.sh"; if ($LASTEXITCODE) { Falhou 'Falhou o envio do script.' }
& ssh @Ssh $Vps2 "sudo bash /tmp/nt_troca.sh $modo; s=`$?; rm -f /tmp/nt_troca.sh; exit `$s"; if ($LASTEXITCODE) { Falhou 'A VPS 2 recusou a troca (veja acima).' }
Remove-Item -Recurse -Force $tmp

if ($Teste) { Escrever 'TESTE ok: tudo chegou e confere. Nada foi trocado.' 'Green'; exit 0 }
Remove-Item -Force (Join-Path $Origem 'sistema_esc.db'), $capi, $man -ErrorAction SilentlyContinue
Escrever 'Pronto: Vigia rodando na VPS 1 e CAPI na VPS 2. A copia do banco foi apagada do X: (fica na lixeira do OneDrive).' 'Green'
Escrever 'Painel: https://137-131-145-199.sslip.io/painel-gestor.html' 'Green'
