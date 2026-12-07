# Cria (ou troca a senha de) o acesso do Wagner ou do Thiago ao sistema na VPS.
# A senha e digitada pela propria pessoa, nao aparece na tela e vai direto para a VPS pela conexao SSH
# (entrada padrao), sem ficar em arquivo nem no historico.
$ErrorActionPreference = 'Stop'
$Vps   = 'ubuntu@137.131.145.199'
$Chave = Join-Path $env:USERPROFILE '.ssh\nt_vps_oracle'
$Pessoas = @{ '1' = @('Wagner', 'wagner@nogueiraetovani.com.br'); '2' = @('Thiago', 'thiago@nogueiraetovani.com.br') }

if (-not (Test-Path $Chave)) { Write-Host "Nao achei a chave da VPS em $Chave. Rode no computador do Wagner." -ForegroundColor Red; exit 1 }
Write-Host ''
Write-Host 'Acesso ao sistema na VPS (https://137-131-145-199.sslip.io)' -ForegroundColor Cyan
Write-Host '  1 - Wagner (wagner@nogueiraetovani.com.br)'
Write-Host '  2 - Thiago (thiago@nogueiraetovani.com.br)'
$op = Read-Host 'Quem? (1 ou 2)'
if (-not $Pessoas.ContainsKey($op)) { Write-Host 'Opcao invalida.' -ForegroundColor Red; exit 1 }
$nome, $email = $Pessoas[$op]

function Ler-Senha($rotulo) {
    $s = Read-Host $rotulo -AsSecureString
    $p = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($p) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($p) }
}
$s1 = Ler-Senha "Senha de $nome (minimo 8 caracteres)"
$s2 = Ler-Senha 'Repita a senha'
if ($s1 -ne $s2) { Write-Host 'As senhas nao conferem. Nada foi alterado.' -ForegroundColor Red; exit 1 }
if ($s1.Length -lt 8) { Write-Host 'Senha curta (minimo 8). Nada foi alterado.' -ForegroundColor Red; exit 1 }

$remoto = "cd /opt/escritorio/SISTEMA/backend && sudo -u escsistema env ESC_CONFIG_ENV=/opt/escritorio/config/.env " +
          "/opt/escritorio/venv/bin/python definir_senha.py $nome $email $env:TESTE_ACESSO"
$OutputEncoding = New-Object System.Text.UTF8Encoding $false   # sem BOM no comeco da senha
$r = $s1 | & ssh -i $Chave -o BatchMode=yes -o ConnectTimeout=20 $Vps $remoto
$s1 = $null; $s2 = $null
if ($LASTEXITCODE -ne 0) { Write-Host "Falhou (codigo $LASTEXITCODE). Nada foi alterado." -ForegroundColor Red; exit 1 }
Write-Host "Pronto: acesso de $nome $r na VPS. Login: $email" -ForegroundColor Green
Write-Host 'Painel: https://137-131-145-199.sslip.io/painel-gestor.html (entre primeiro em /login)'
