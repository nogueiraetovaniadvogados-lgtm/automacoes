# AMANHA 2/2 (computador do Wagner): autoriza o OneDrive do escritorio (remote "ntm", o mesmo do Y: do Thiago) na
# VPS 1 e monta em /mnt/y, para a producao de pecas salvar as minutas na pasta do cliente.
# O login da Microsoft abre no NAVEGADOR DESTE computador; o tunel SSH (porta 53682) leva a autorizacao direto
# para o rclone da VPS. Nenhuma senha passa por arquivo ou por mim.
$ErrorActionPreference = 'Stop'
$Chave = Join-Path $env:USERPROFILE '.ssh\nt_vps_oracle'; $Vps = 'ubuntu@137.131.145.199'
$Ssh = @('-i', $Chave, '-o', 'ConnectTimeout=20')
function Escrever($t, $c = 'Gray') { Write-Host $t -ForegroundColor $c }
$tmp = Join-Path $env:TEMP 'nt_onedrive'; New-Item -ItemType Directory -Force $tmp | Out-Null

$autorizar = @'
#!/bin/bash
echo
echo "Vai aparecer um link http://127.0.0.1:53682/auth?... : COPIE e abra no navegador deste computador,"
echo "entre na conta Microsoft dona da pasta BACKUP_NTM_2024 e autorize. Volte aqui quando aparecer 'Success'."
echo
sudo -u escsistema -H env HOME=/opt/escritorio rclone config create ntm onedrive
'@
$ligar = @'
#!/bin/bash
set -e
E=/opt/escritorio
sudo -u escsistema -H env HOME=/opt/escritorio rclone lsd ntm:BACKUP_NTM_2024 --max-depth 1 | head -15
sudo -u escsistema -H env HOME=/opt/escritorio rclone lsd ntm:BACKUP_NTM_2024 --max-depth 1 | grep -qi ' processos$' \
  || { echo "NAO ACHEI a pasta processos dentro de BACKUP_NTM_2024 (conta errada?)"; exit 5; }
systemctl enable --now esc-onedrive-y; sleep 6
ls /mnt/y/processos | head -5
cp $E/config/.env $E/backups/env_antes_onedrive_$(date +%Y%m%d_%H%M%S)
python3 - "$E/config/.env" <<'PY'
import re, sys
p = sys.argv[1]; s = open(p, encoding='utf-8').read()
for k, v in (('Y_RAIZ', '/mnt/y/'), ('CONTROLADORIA_PASTA_CLIENTES', '/mnt/y/processos')):
    s = re.sub(r'(?m)^%s=.*$' % k, '%s=%s' % (k, v), s) if re.search(r'(?m)^%s=' % k, s) else s.rstrip('\n') + '\n%s=%s\n' % (k, v)
open(p, 'w', encoding='utf-8').write(s)
PY
systemctl is-active esc-onedrive-y
'@
[IO.File]::WriteAllText((Join-Path $tmp 'autorizar.sh'), $autorizar.Replace("`r`n", "`n"))
[IO.File]::WriteAllText((Join-Path $tmp 'ligar.sh'), $ligar.Replace("`r`n", "`n"))
& scp @Ssh -q (Join-Path $tmp 'autorizar.sh') (Join-Path $tmp 'ligar.sh') "${Vps}:/tmp/"
Escrever 'Autorizando o OneDrive na VPS (tunel na porta 53682)...' 'Cyan'
& ssh @Ssh -t -L 53682:127.0.0.1:53682 $Vps 'bash /tmp/autorizar.sh'
Escrever 'Conferindo a pasta e montando em /mnt/y...' 'Cyan'
& ssh @Ssh $Vps "sudo bash /tmp/ligar.sh; s=`$?; rm -f /tmp/autorizar.sh /tmp/ligar.sh; exit `$s"
if ($LASTEXITCODE) { Escrever 'Nao ligou (veja acima).' 'Red'; exit 1 }
Remove-Item -Recurse -Force $tmp
Escrever 'Pronto: OneDrive montado na VPS em /mnt/y (o Y: da VPS).' 'Green'
