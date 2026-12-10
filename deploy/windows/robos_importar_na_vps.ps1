# PASSO 2 da troca dos robos para a VPS (rodar no COMPUTADOR DO WAGNER, que tem a chave SSH das VPS).
# Pega o que o PASSO 1 deixou no X:, poe o banco do Thiago na VPS 1 (guardando o anterior), o estado do CAPI na
# VPS 2, e liga os timers: esc-vigia-publicacoes (VPS 1) e esc-capi (VPS 2); no grupo 'todas' tambem
# esc-controladoria-auto e esc-controladoria-pecas, com as configuracoes da controladoria do Thiago. No fim apaga a copia do X:.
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
# $1 = teste|valer   $2 = vigia-capi|todas
set -e
E=/opt/escritorio
DB=$E/SISTEMA/backend/sistema_esc.db
NOVO=/tmp/nt_db_novo.sqlite
GRUPO=${2:-vigia-capi}
# o banco da VPS so pode ser trocado UMA vez: depois os robos de la ja gravaram nele
if systemctl is-enabled -q esc-vigia-publicacoes.timer 2>/dev/null; then
  echo "RECUSADO: o Vigia ja roda na VPS (troca anterior). Trocar o banco de novo apagaria o que ele registrou."
  echo "Para passar a Controladoria e as Pecas depois disso, peca ao Claude a troca so das tabelas da controladoria."
  rm -f $NOVO; exit 6
fi
if [ "$GRUPO" = "todas" ]; then
  sudo -u escsistema test -f $E/.claude/.credentials.json || { echo "RECUSADO: o Claude ainda nao tem login na VPS (vps_login_claude.bat)."; rm -f $NOVO; exit 7; }
  systemctl is-active -q esc-claude-ponte || { echo "RECUSADO: a ponte do Claude esta desligada (vps_login_claude.bat)."; rm -f $NOVO; exit 7; }
  systemctl is-active -q esc-onedrive-y && [ -d /mnt/y/processos ] || { echo "RECUSADO: o OneDrive nao esta montado em /mnt/y (vps_ligar_onedrive.bat)."; rm -f $NOVO; exit 7; }
  echo "VPS pronta para os 4 robos: Claude, ponte e OneDrive ok"
fi
R=$(/opt/escritorio/venv/bin/python -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); print(c.execute("pragma integrity_check").fetchone()[0], c.execute("select count(*) from usuarios").fetchone()[0])' $NOVO)
echo "banco recebido: integridade/usuarios = $R"
case "$R" in ok*) ;; *) echo "BANCO COM PROBLEMA"; exit 3;; esac
if [ "$1" != "valer" ]; then rm -f $NOVO $NOVO-wal $NOVO-shm; echo "teste: nada trocado"; exit 0; fi
B=/opt/escritorio/backups/troca_robos_$(date +%Y%m%d_%H%M%S); mkdir -p $B
systemctl stop esc-sistema
for f in $DB $DB-wal $DB-shm; do [ -e $f ] && mv $f $B/; done
install -o escsistema -g escsistema -m 640 $NOVO $DB && rm -f $NOVO $NOVO-wal $NOVO-shm
if [ "$GRUPO" = "todas" ] && [ -f /tmp/nt_config_rotinas.env ]; then
  cp $E/config/.env $B/env_antes
  python3 - $E/config/.env /tmp/nt_config_rotinas.env <<'PY'
import re, sys
p, novo = sys.argv[1], sys.argv[2]
s = open(p, encoding='utf-8').read()
for ln in open(novo, encoding='utf-8-sig').read().splitlines():
    if '=' not in ln: continue
    k = ln.split('=', 1)[0].strip()
    if not re.fullmatch(r'CONTROLADORIA_[A-Z_]+', k) or k == 'CONTROLADORIA_PASTA_CLIENTES': continue
    s = re.sub(r'(?m)^%s=.*$' % k, lambda _m: ln, s) if re.search(r'(?m)^%s=' % k, s) else s.rstrip('
') + '
' + ln + '
'
    print('  config:', k)
open(p, 'w', encoding='utf-8').write(s)
PY
  rm -f /tmp/nt_config_rotinas.env
fi
systemctl start esc-sistema
systemctl enable --now esc-vigia-publicacoes.timer
[ "$GRUPO" = "todas" ] && systemctl enable --now esc-controladoria-auto.timer esc-controladoria-pecas.timer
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
$cfg = Join-Path $Origem 'config_rotinas.env'
if ($m.grupo -eq 'todas' -and (Test-Path $cfg)) { & scp @Ssh -q $cfg "${Vps1}:/tmp/nt_config_rotinas.env"; if ($LASTEXITCODE) { Falhou 'Falhou o envio das configuracoes.' } }
& ssh @Ssh $Vps1 "sudo bash /tmp/nt_troca.sh $modo $($m.grupo); s=`$?; rm -f /tmp/nt_troca.sh /tmp/nt_config_rotinas.env; exit `$s"; if ($LASTEXITCODE) { Falhou 'A VPS 1 recusou a troca (veja acima).' }

Escrever '2/2 VPS 2 (CAPI)...'
$capi = Join-Path $Origem 'capi_infinitum_state.json'
if (Test-Path $capi) { & scp @Ssh -q $capi "${Vps2}:/tmp/nt_capi_state.json"; if ($LASTEXITCODE) { Falhou 'Falhou o envio do estado do CAPI.' } }
else { Escrever '  (sem estado do CAPI: ele parte do zero e so manda eventos dentro da janela do Meta)' 'Yellow' }
& scp @Ssh -q (Join-Path $tmp 'vps2.sh') "${Vps2}:/tmp/nt_troca.sh"; if ($LASTEXITCODE) { Falhou 'Falhou o envio do script.' }
& ssh @Ssh $Vps2 "sudo bash /tmp/nt_troca.sh $modo; s=`$?; rm -f /tmp/nt_troca.sh; exit `$s"; if ($LASTEXITCODE) { Falhou 'A VPS 2 recusou a troca (veja acima).' }
Remove-Item -Recurse -Force $tmp

if ($Teste) { Escrever 'TESTE ok: tudo chegou e confere. Nada foi trocado.' 'Green'; exit 0 }
Remove-Item -Force (Join-Path $Origem 'sistema_esc.db'), $capi, $man, (Join-Path $Origem 'config_rotinas.env') -ErrorAction SilentlyContinue
if ($m.grupo -eq 'todas') { Escrever 'Controladoria automatica e Producao de pecas tambem rodando na VPS 1.' 'Green' }
Escrever 'Pronto: Vigia rodando na VPS 1 e CAPI na VPS 2. A copia do banco foi apagada do X: (fica na lixeira do OneDrive).' 'Green'
Escrever 'Painel: https://137-131-145-199.sslip.io/painel-gestor.html' 'Green'
