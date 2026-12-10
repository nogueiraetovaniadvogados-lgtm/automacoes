# ==========================================================================
#  Pagina do relatorio da manha (porta 8010) + tunel PROVISORIO do Cloudflare.
#  Chamado pelo Agendador ao entrar no Windows e de hora em hora (religa o que caiu).
#  Enquanto o DNS de nogueiraetovani.com.br estiver na conta da Drive Digital, o endereco publico e um
#  *.trycloudflare.com que muda a cada reinicio do tunel; o endereco atual fica em logs\tunel_url.txt e o
#  relatorio das 8h le de la. Com o DNS resolvido: RELATORIO_BASE_URL no .env e este tunel sai.
# ==========================================================================
$ErrorActionPreference = 'Continue'
$raiz = (Resolve-Path "$PSScriptRoot\..\..").Path
$logs = Join-Path $raiz 'logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$py = Join-Path $raiz '.venv\Scripts\python.exe'
$cf = 'C:\Program Files (x86)\cloudflared\cloudflared.exe'
$env:PYTHONIOENCODING = 'utf-8'

# 1) servidor da pagina
$porta = Get-NetTCPConnection -LocalPort 8010 -State Listen -ErrorAction SilentlyContinue
if (-not $porta) {
    Start-Process -FilePath $py -ArgumentList "`"$raiz\SYNC\relatorio_pagina.py`"" -WindowStyle Hidden `
        -RedirectStandardError (Join-Path $logs 'relatorio-pagina.log') -RedirectStandardOutput (Join-Path $logs 'relatorio-pagina.out')
}

# 2) tunel provisorio (so se RELATORIO_BASE_URL nao estiver definido no .env)
$base = Select-String -Path (Join-Path $raiz 'config\.env') -Pattern '^RELATORIO_BASE_URL=\S' -Quiet
if ($base) { exit 0 }
$urlArq = Join-Path $logs 'tunel_url.txt'
$vivo = Get-CimInstance Win32_Process -Filter "Name='cloudflared.exe'" | Where-Object { $_.CommandLine -like '*localhost:8010*' }
if ($vivo -and (Test-Path $urlArq)) {
    try {
        $r = Invoke-WebRequest -UseBasicParsing -Uri ((Get-Content $urlArq -Raw).Trim() + '/') -TimeoutSec 15
    } catch { $r = $_.Exception.Response }
    # 404 do nosso servidor = tunel e pagina de pe; qualquer outra coisa = religar
    if ($r -and [int]$r.StatusCode -eq 404) { exit 0 }
}
$vivo | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
$cfLog = Join-Path $logs 'tunel-cloudflared.log'
Remove-Item $cfLog -ErrorAction SilentlyContinue
Start-Process -FilePath $cf -ArgumentList 'tunnel', '--no-autoupdate', '--url', 'http://localhost:8010', '--logfile', "`"$cfLog`"" -WindowStyle Hidden
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 2
    if (Test-Path $cfLog) {
        $m = Select-String -Path $cfLog -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' | Select-Object -First 1
        if ($m) {
            $m.Matches[0].Value | Set-Content -Path $urlArq -Encoding ascii -NoNewline
            "$(Get-Date -Format s) tunel: $($m.Matches[0].Value)" | Add-Content (Join-Path $logs 'relatorio-manha.log')
            exit 0
        }
    }
}
"$(Get-Date -Format s) tunel NAO subiu (ver tunel-cloudflared.log)" | Add-Content (Join-Path $logs 'relatorio-manha.log')
exit 1
