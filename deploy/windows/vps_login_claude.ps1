# AMANHA 1/2 (computador do Wagner): login do Claude Code (assinatura) na VPS 1 e liga a ponte do Claude, usada pela
# triagem da controladoria e pela producao de pecas. Quem tem a conta faz o login; ninguem mais ve a senha.
$ErrorActionPreference = 'Stop'
$Chave = Join-Path $env:USERPROFILE '.ssh\nt_vps_oracle'; $Vps = 'ubuntu@137.131.145.199'
$Ssh = @('-i', $Chave, '-o', 'ConnectTimeout=20')
function Escrever($t, $c = 'Gray') { Write-Host $t -ForegroundColor $c }
$tmp = Join-Path $env:TEMP 'nt_claude'; New-Item -ItemType Directory -Force $tmp | Out-Null

$login = @'
#!/bin/bash
cd /opt/escritorio/producao/ponte
echo
echo "No Claude que vai abrir: digite /login, escolha a conta da ASSINATURA (Claude.ai), abra o link no"
echo "navegador, entre na conta e cole o codigo aqui. Depois digite /exit."
echo
exec sudo -u escsistema -H env HOME=/opt/escritorio /opt/escritorio/.local/bin/claude
'@
$ligar = @'
#!/bin/bash
set -e
E=/opt/escritorio
if ! sudo -u escsistema test -f $E/.claude/.credentials.json; then echo "SEM LOGIN: o Claude ainda nao esta conectado."; exit 4; fi
cp $E/config/.env $E/backups/env_antes_ponte_$(date +%Y%m%d_%H%M%S)
python3 - "$E/config/.env" <<'PY'
import re, sys
p = sys.argv[1]; s = open(p, encoding='utf-8').read()
k, v = 'ESC_CLAUDE_PONTE', 'http://127.0.0.1:8791'
s = re.sub(r'(?m)^%s=.*$' % k, '%s=%s' % (k, v), s) if re.search(r'(?m)^%s=' % k, s) else s.rstrip('\n') + '\n%s=%s\n' % (k, v)
open(p, 'w', encoding='utf-8').write(s)
PY
systemctl enable --now esc-claude-ponte; sleep 4
systemctl restart esc-sistema
T=$(cat $E/config/claude_ponte.token)
curl -s --max-time 120 -H "X-Ponte-Token: $T" -H 'Content-Type: application/json' \
  -d '{"prompt":"Responda apenas: ok","model":"haiku","origem":"teste-ligacao","timeout":60}' http://127.0.0.1:8791/perguntar | head -c 200; echo
systemctl is-active esc-claude-ponte esc-sistema
'@
[IO.File]::WriteAllText((Join-Path $tmp 'login.sh'), $login.Replace("`r`n", "`n"))
[IO.File]::WriteAllText((Join-Path $tmp 'ligar.sh'), $ligar.Replace("`r`n", "`n"))
& scp @Ssh -q (Join-Path $tmp 'login.sh') (Join-Path $tmp 'ligar.sh') "${Vps}:/tmp/"
Escrever 'Abrindo o Claude na VPS...' 'Cyan'
& ssh @Ssh -t $Vps 'bash /tmp/login.sh'
Escrever 'Ligando a ponte do Claude e testando...' 'Cyan'
& ssh @Ssh $Vps "sudo bash /tmp/ligar.sh; s=`$?; rm -f /tmp/login.sh /tmp/ligar.sh; exit `$s"
if ($LASTEXITCODE) { Escrever 'Nao ligou (veja acima). Rode de novo e faca o /login.' 'Red'; exit 1 }
Remove-Item -Recurse -Force $tmp
Escrever 'Pronto: Claude conectado na VPS e ponte ligada (a resposta do teste aparece acima).' 'Green'
