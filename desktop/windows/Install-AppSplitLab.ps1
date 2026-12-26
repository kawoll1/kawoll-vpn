# Run as administrator on an isolated Windows x64 test machine only.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$SignTool)

$ErrorActionPreference = 'Stop'
if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { throw 'Run in native Windows x64 PowerShell.' }
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
if (-not ([Security.Principal.WindowsPrincipal]::new($identity).IsInRole('Administrator'))) {
    throw 'Administrator required.'
}
$verify = (Get-Item -LiteralPath $SignTool).FullName
$service = 'KawollVPNSplitTunnel'
$sc = Join-Path $env:SystemRoot 'System32\sc.exe'
$target = Join-Path $env:SystemRoot 'System32\drivers\kawoll-split-tunnel.sys'
foreach ($name in $service,'AmneziaVPN-service','AmneziaVPNSplitTunnel','MullvadVPN','mullvad-split-tunnel','mullvadsplittunnel') {
    if (Test-Path -LiteralPath "HKLM:\SYSTEM\CurrentControlSet\Services\$name") {
        throw "Existing VPN service: $name. No third-party services were changed."
    }
}
if (Test-Path -LiteralPath $target) { throw 'Existing split driver file: do not install over it.' }
$base = 'https://raw.githubusercontent.com/mullvad/mullvadvpn-app-binaries/ff0e3746c89a04314377cffeb52faaa976413a69/x86_64-pc-windows-msvc/split-tunnel'
$pins = @{
    'sys' = '4056b22d08115c1a83bc2cafa17de0bb17db3705eac382de77fd7935eeff7edb'
    'cat' = '9bbd10b95a2cf2226b266a52077300c280f7782def69ebbeb892bb60505d9a5f'
}
$stage = Join-Path $env:SystemRoot "Temp\kawoll-wfp-$([Guid]::NewGuid())"
New-Item -ItemType Directory -Path $stage | Out-Null
$copied = $false
$created = $false
try {
    foreach ($ext in $pins.Keys) {
        $name = "mullvad-split-tunnel.$ext"
        $file = Join-Path $stage $name
        Invoke-WebRequest -Uri "$base/$name" -OutFile $file
        if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $pins[$ext]) {
            throw "Unexpected hash: $name"
        }
    }
    $sys = Join-Path $stage 'mullvad-split-tunnel.sys'
    $cat = Join-Path $stage 'mullvad-split-tunnel.cat'
    & $verify verify /kp /c $cat $sys
    if ($LASTEXITCODE -ne 0) { throw 'Windows kernel/catalog signature verification failed.' }
    Copy-Item -LiteralPath $sys -Destination $target
    $copied = $true
    & $sc create $service 'type=' kernel 'start=' demand 'binPath=' $target
    if ($LASTEXITCODE -ne 0) { throw 'Driver service creation failed.' }
    $created = $true
    & $sc start $service
    if ($LASTEXITCODE -ne 0) { throw 'Windows refused to start the test driver.' }
    if ((Get-Service -Name $service).Status -ne 'Running') { throw 'Test driver did not start.' }
} catch {
    if ($created) {
        & $sc stop $service
        & $sc delete $service
    }
    if ($copied) { Remove-Item -LiteralPath $target -Force -ErrorAction SilentlyContinue }
    throw
} finally {
    Remove-Item -LiteralPath $stage -Recurse -Force
}
Write-Output 'Test driver installed. Start kawollVPN with KAWOLL_EXPERIMENTAL_APP_SPLIT=1 on this machine only.'
