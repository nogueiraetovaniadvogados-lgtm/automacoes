# Grava no config\.env o token do WhatsApp (Cloud API) que estiver COPIADO (Ctrl+C) agora.
# Rodado pelo proprio usuario (duplo clique em colar_token_whatsapp.bat): o token nao aparece em tela nem em log.
Add-Type -AssemblyName PresentationFramework
$envArq = (Resolve-Path "$PSScriptRoot\..\..\config\.env").Path
$tk = (Get-Clipboard -Raw)
if ($tk) { $tk = $tk.Trim() }
if (-not $tk -or -not $tk.StartsWith('EAA') -or $tk.Length -lt 100 -or $tk -match '\s') {
    [System.Windows.MessageBox]::Show("O que esta copiado nao parece o token da Meta (ele comeca com EAA e e bem longo).`n`nCopie o token na tela da Meta (Ctrl+C) e rode de novo.", 'Token do WhatsApp', 'OK', 'Warning') | Out-Null
    exit 1
}
$linhas = @(Get-Content -Path $envArq -Encoding UTF8 | Where-Object { $_ -notmatch '^\s*WHATSAPP_CLOUD_TOKEN\s*=' })
$linhas += "WHATSAPP_CLOUD_TOKEN=$tk"
$utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllLines($envArq, [string[]]$linhas, $utf8)
Set-Clipboard -Value ' '
[System.Windows.MessageBox]::Show("Token gravado no config\.env.`n`nPode avisar o Claude: 'pronto'.", 'Token do WhatsApp', 'OK', 'Information') | Out-Null
