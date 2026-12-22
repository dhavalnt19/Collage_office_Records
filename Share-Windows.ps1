# Run as the Windows account that installed Docker Desktop and the office app.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$state = Join-Path $env:LOCALAPPDATA 'CollegeOfficeV1'
$envFile = Join-Path $state 'office.env'
$rule = 'CollageOfficeFaculty8443'
function Office-Compose {
    & docker compose -p collegeoffice1 --env-file $envFile -f compose.yaml --profile staff @args
    if ($LASTEXITCODE -ne 0) { throw 'Docker could not finish this step. Read the first error above.' }
}
function Save-Address([string]$address) {
    $lines = @([IO.File]::ReadAllLines($envFile) | Where-Object { $_ -notmatch '^COLLAGE_SHARE_IP=' })
    if ($address) { $lines += "COLLAGE_SHARE_IP=$address" }
    $temp = "$envFile.$([guid]::NewGuid()).tmp"
    [IO.File]::WriteAllLines($temp,[string[]]$lines,[Text.UTF8Encoding]::new($false))
    [IO.File]::Replace($temp,$envFile,"$envFile.before-sharing")
}
function Remove-OfficeRule {
    $existing = Get-NetFirewallRule -Name $rule -ErrorAction SilentlyContinue
    if ($existing) { $existing | Remove-NetFirewallRule }
}
function Local-Only {
    Office-Compose rm -s -f faculty
    Remove-OfficeRule
    Save-Address ''
    Office-Compose up -d --no-build --no-deps --wait --wait-timeout 180 web vault
    Write-Host 'Sharing is off. The Z2 can still use http://127.0.0.1:8790'
}
function Check-Listener([string]$address) {
    for ($attempt=1; $attempt -le 10; $attempt++) {
        $client = New-Object Net.Sockets.TcpClient
        try {
            if ($client.ConnectAsync($address,8443).Wait(1500) -and $client.Connected) {
                Write-Host "The Z2 can reach its own port 8443. Test HTTPS from a faculty computer next."
                return
            }
        } catch {
            # The gateway may still be starting.
        } finally { $client.Dispose() }
        Start-Sleep -Seconds 1
    }
    throw 'The Z2 could not reach its own faculty port. Check the selected IP and the gateway container.'
}
function Make-FacultyFolder([string]$address) {
    Check-Listener $address
    $folder = Join-Path ([Environment]::GetFolderPath('Desktop')) ('Faculty-Setup-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
    New-Item -ItemType Directory -Path $folder | Out-Null
    $cert = Join-Path $folder 'Office-Root.cer'
    $pem = Join-Path $folder 'Office-Root.crt'
    $ready = $false
    for ($i=0; $i -lt 20; $i++) {
        & docker compose -p collegeoffice1 --env-file $envFile -f compose.yaml --profile staff exec -T faculty test -s /data/caddy/pki/authorities/local/root.crt
        if ($LASTEXITCODE -eq 0) { $ready=$true; break }
        Start-Sleep -Seconds 2
    }
    if (-not $ready) { throw 'Could not get the public certificate. Check the faculty gateway.' }
    Office-Compose cp 'faculty:/data/caddy/pki/authorities/local/root.crt' $pem
    & certutil.exe -decode $pem $cert | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Could not convert the public certificate.' }
    Remove-Item -LiteralPath $pem
    $hash = (Get-FileHash -LiteralPath $cert -Algorithm SHA256).Hash
    foreach ($file in 'Install-Faculty.cmd','Install-Faculty.ps1','Faculty-Windows.md') {
        Copy-Item -LiteralPath (Join-Path "$PSScriptRoot\Faculty" $file) -Destination $folder
    }
    [IO.File]::WriteAllText((Join-Path $folder 'Address.txt'),"https://${address}:8443")
    Write-Host "Staff address: https://${address}:8443"
    Write-Host "Certificate file SHA-256: $hash"
    Write-Host "Give staff ONLY this folder: $folder"
    Write-Host 'Compare the full fingerprint with the faculty computer before approving the certificate.'
    Write-Host 'Open System > Connect a faculty device on the Z2. Make a new code for each browser.'
}
if ($env:DOCKER_HOST -or $env:COLLAGE_SHARE_IP) { throw 'Remove Docker or sharing overrides before continuing.' }
if (-not (Test-Path -LiteralPath $envFile -PathType Leaf)) { throw 'Cannot find office.env. Use the Windows account that installed the app.' }
$ctx = docker context inspect | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $ctx[0].Endpoints.docker.Host -notlike 'npipe://*') { throw 'Select your local Docker Desktop connection.' }
$old = [string]([IO.File]::ReadAllLines($envFile) | Where-Object { $_ -match '^COLLAGE_SHARE_IP=' })
$old = $old -replace '^COLLAGE_SHARE_IP=',''
if ($old) { Write-Host "Last saved faculty address: https://${old}:8443" }
Write-Host 'Collage Office Records - Network Fix 2'
Write-Host '1 Enable or change Wi-Fi sharing'
Write-Host '2 Turn off Wi-Fi sharing'
Write-Host '3 Show the address and make another faculty folder'
Write-Host '4 Check containers'
Write-Host '5 Show Z2 network addresses only (no changes)'
$choice = Read-Host 'Type 1, 2, 3, 4 or 5'
if ($choice -eq '4') {
    Office-Compose ps -a
    if ($old) { Check-Listener $old } else { Write-Host 'Faculty sharing is off.' }
    exit
}
if ($choice -eq '3') {
    if (-not $old) { throw 'Enable sharing first.' }
    Make-FacultyFolder $old
    exit
}
if ($choice -notin '1','2','5') { exit }
if ($choice -ne '2') {
    $choices = @()
    # Use .NET directly. Some Windows NetTCPIP versions fail when expanding ifIndex.
    foreach ($adapter in [System.Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces()) {
        if ($adapter.OperationalStatus -ne 'Up' -or $adapter.NetworkInterfaceType -in 'Loopback','Tunnel') { continue }
        try {
            $properties = $adapter.GetIPProperties()
            $ipv4 = $properties.GetIPv4Properties()
            if ($null -eq $ipv4 -or $ipv4.Index -le 0) { continue }
            foreach ($item in $properties.UnicastAddresses) {
                if ($item.Address.AddressFamily -ne 'InterNetwork') { continue }
                $ip = $item.Address.ToString()
                if ($ip -notmatch '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)') { continue }
                $mask = ($item.IPv4Mask.GetAddressBytes() | ForEach-Object { [Convert]::ToString([int]$_,2).PadLeft(8,'0') }) -join ''
                if ($mask -notmatch '^1{8,30}0+$') { continue }
                $bits = $mask.IndexOf('0')
                $choices += [pscustomobject]@{IP=$ip; Name=$adapter.Name; Id=$ipv4.Index; Bits=$bits}
                Write-Host "$($choices.Count). $($adapter.Name)   $ip/$bits"
            }
        } catch {
            Write-Warning "Could not read $($adapter.Name). Skipping this connection."
        }
    }
    if (!$choices.Count) { throw 'No active private IPv4 address found. Check the Z2 connection to the office router.' }
    Write-Host 'Choose the Z2 staff Wi-Fi or Ethernet address. Ignore Docker, WSL, VPN, virtual and hotspot connections.'
    if ($choice -eq '5') {
        Write-Host 'Address check complete. No settings changed.'
        exit
    }
}
$principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Right-click Share-Windows.cmd and choose Run as administrator using the same Windows account.'
}
if ($choice -eq '2') { Local-Only; exit }
Office-Compose exec -T web python manage.py shell -c "import records.sharing"
Office-Compose exec -T web python manage.py migrate --check
& docker volume inspect collegeoffice1_data | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Cannot find the existing database. Do not install again.' }
$index = [int](Read-Host 'Type the number for your staff network')
if ($index -lt 1 -or $index -gt $choices.Count) { throw 'Invalid selection.' }
$nic = $choices[($index-1)]
$address = $nic.IP
$profiles = @(Get-NetConnectionProfile -InterfaceIndex $nic.Id -ErrorAction Stop)
if ($profiles.Count -ne 1 -or $profiles[0].InterfaceAlias -ne $nic.Name) { throw 'Cannot confirm the selected network. Check the active office connection and try again.' }
Write-Host "Selected $($nic.Name) $address - $($profiles[0].NetworkCategory)"
if ($profiles[0].NetworkCategory -notin 'Private','DomainAuthenticated') { throw 'This is not a Private or Domain office network. Ask office IT to check the connection.' }
if ($nic.Bits -lt 8 -or $nic.Bits -gt 30) { throw 'Ask IT to check the office subnet.' }
$raw = Read-Host 'Enter approved faculty IPv4 addresses separated by commas. Do not enter the Z2 address'
$allowed = @()
foreach ($part in $raw.Split(',')) {
    $client=$part.Trim()
    $parsed=$null
    if (-not [ipaddress]::TryParse($client,[ref]$parsed) -or $parsed.AddressFamily -ne 'InterNetwork' -or $parsed.ToString() -ne $client -or $client -eq $address) { throw 'Check each faculty IPv4 address.' }
    $left=([ipaddress]$address).GetAddressBytes()
    $right=$parsed.GetAddressBytes()
    for ($n=0; $n -lt $nic.Bits; $n++) {
        $pos=[math]::Floor($n/8)
        if ((($left[$pos] -bxor $right[$pos]) -band (128 -shr ($n%8))) -ne 0) { throw 'The computers must use the same staff subnet.' }
    }
    $allowed+=$client
}
Write-Host "Allow HTTPS on $address port 8443 for $allowed only on the selected Private or Domain connection."
Write-Host 'This replaces the previous faculty list and briefly restarts the app. Use an approved staff network only.'
if ((Read-Host 'Type ENABLE to continue') -cne 'ENABLE') { exit }
Office-Compose exec -T vault python manage.py vault now
Office-Compose pull faculty
try {
    Office-Compose rm -s -f faculty
    Remove-OfficeRule
    Save-Address $address
    Office-Compose config --quiet
    Office-Compose up -d --no-build --no-deps --wait --wait-timeout 180 web vault
    Office-Compose up -d --no-deps --no-build faculty
    Make-FacultyFolder $address
    New-NetFirewallRule -Name $rule -DisplayName 'Collage Office - approved staff HTTPS' -Profile @("Private","Domain") -InterfaceAlias $nic.Name -Direction Inbound -Action Allow -Protocol TCP -LocalAddress $address -LocalPort 8443 -RemoteAddress $allowed | Out-Null
    Write-Host 'Sharing configured. Test from an approved faculty computer.'
} catch {
    Write-Warning 'Sharing setup failed. Returning to local-only access.'
    Local-Only
    throw
}
