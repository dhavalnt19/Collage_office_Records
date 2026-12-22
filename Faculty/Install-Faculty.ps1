$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$file=Join-Path $PSScriptRoot 'Office-Root.cer'
$address=Join-Path $PSScriptRoot 'Address.txt'
if (!(Test-Path -LiteralPath $file) -or !(Test-Path -LiteralPath $address)) { throw 'Ask the administrator for the generated Faculty-Setup folder from the Z2 desktop.' }
$link=[IO.File]::ReadAllText($address).Trim()
if ($link -notmatch '^https://(10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2[0-9]|3[01]))\.\d{1,3}\.\d{1,3}:8443$') { throw 'Invalid server address. Ask for a new folder.' }
$server=([uri]$link).Host
if (([ipaddress]$server).ToString() -ne $server -or $link -cne "https://${server}:8443") { throw 'Check the server address with the administrator.' }
Write-Host "Office server: $link"
$socket=New-Object Net.Sockets.TcpClient
try {
    if (-not $socket.ConnectAsync($server,8443).Wait(5000) -or !$socket.Connected) { throw 'No connection' }
} catch {
    throw 'Cannot reach the Z2. Connect to staff Wi-Fi. Ask the administrator to check your current IP, the allowed list and whether the router blocks connections between devices.'
} finally { $socket.Dispose() }
$hash=(Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash
Write-Host "Certificate file SHA-256: $hash"
Write-Host 'Compare the address AND all fingerprint characters with the administrator on the Z2.'
Write-Host 'Trusting this office certificate lets it certify sites for your Windows account. Only continue with office IT approval.'
$cert=[System.Security.Cryptography.X509Certificates.X509Certificate2]::new([string]$file)
if ($cert.Subject -ne $cert.Issuer -or $cert.NotAfter -le (Get-Date)) { throw 'Certificate cannot be used. Ask your administrator.' }
if (!(Test-Path "Cert:\CurrentUser\Root\$($cert.Thumbprint)")) {
    if ((Read-Host 'If both match and IT approves, type TRUST') -cne 'TRUST') { throw 'Certificate was not added.' }
    Import-Certificate -FilePath $file -CertStoreLocation 'Cert:\CurrentUser\Root' | Out-Null
}
Write-Host "Office certificate thumbprint: $($cert.Thumbprint)"
try {
    $check=Invoke-WebRequest -UseBasicParsing -Uri "$link/health/" -TimeoutSec 12 -MaximumRedirection 0
    if ($check.StatusCode -ne 200 -or [Text.Encoding]::UTF8.GetString($check.RawContentStream.ToArray()).Trim() -ne 'OK') { throw 'Check failed' }
} catch { throw 'The secure connection failed. Check the certificate, clock and address with the administrator. Do not ignore browser warnings.' }
$shortcut=Join-Path ([Environment]::GetFolderPath('Desktop')) 'Collage Office Records.url'
[IO.File]::WriteAllLines($shortcut,[string[]]@('[InternetShortcut]',"URL=$link/"),[Text.Encoding]::ASCII)
Write-Host 'Shortcut ready. Ask the administrator for a 12-character code. Sign in using your own faculty account.'
Start-Process "$link/"
