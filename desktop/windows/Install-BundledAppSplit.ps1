# Called by the optional Setup component; Windows enforces kernel signing on load.
$ErrorActionPreference = 'Stop'
$service = 'KawollVPNSplitTunnel'
$sc = Join-Path $env:SystemRoot 'System32\sc.exe'
$target = Join-Path $env:SystemRoot 'System32\drivers\kawoll-split-tunnel.sys'
$source = Join-Path $PSScriptRoot 'mullvad-split-tunnel.sys'
$expected = '4056b22d08115c1a83bc2cafa17de0bb17db3705eac382de77fd7935eeff7edb'
function Get-DriverDigest([string]$Path) {
    $stream = [IO.File]::OpenRead($Path)
    $sha = [Security.Cryptography.SHA256]::Create()
    try { [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '') }
    finally { $stream.Dispose(); $sha.Dispose() }
}
# Another VPN can register the shared driver later, even if it is not loaded now.
foreach ($conflict in 'AmneziaVPN-service','AmneziaVPNSplitTunnel','MullvadVPN','mullvad-split-tunnel','mullvadsplittunnel') {
    if (Test-Path -LiteralPath "HKLM:\SYSTEM\CurrentControlSet\Services\$conflict") {
        throw "App exclusions conflict with VPN service $conflict. Leave the optional component unchecked to use regular KawollVPN. No third-party services were changed."
    }
}
$serviceKey = "HKLM:\SYSTEM\CurrentControlSet\Services\$service"
function Start-LabDriver {
    $driver = Get-CimInstance Win32_SystemDriver -Filter "Name='$service'"
    if ($driver.State -eq 'Running') { return }
    & $sc start $service
    if ($LASTEXITCODE -ne 0) { throw "Windows could not start driver (sc.exe: $LASTEXITCODE)." }
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        if ((Get-CimInstance Win32_SystemDriver -Filter "Name='$service'").State -eq 'Running') { return }
        Start-Sleep -Milliseconds 250
    }
    throw 'Driver did not start.'
}
if (Test-Path -LiteralPath $serviceKey) {
    $reg = Get-ItemProperty -LiteralPath $serviceKey
    $image = [Environment]::ExpandEnvironmentVariables($reg.ImagePath).Trim('"') -replace '^\\\?\?\\',''
    if ($reg.Type -ne 1 -or $image -ine $target -or (Get-DriverDigest $target) -ne $expected) {
        throw 'The installed service or driver does not match the bundled version.'
    }
    Start-LabDriver
} else {
    if (Test-Path -LiteralPath $target) { throw 'Existing unmanaged driver file.' }
    if ((Get-DriverDigest $source) -ne $expected) { throw 'Invalid driver digest.' }
    $copied = $false
    $created = $false
    try {
        [IO.File]::Copy($source, $target, $false)
        $copied = $true
        & $sc create $service 'type=' kernel 'start=' demand 'binPath=' $target
        if ($LASTEXITCODE -ne 0) { throw 'Cannot create driver service.' }
        $created = $true
        Start-LabDriver
    } catch {
        if ($created) { & $sc delete $service }
        if ($copied) { Remove-Item -LiteralPath $target -Force }
        throw
    }
}
exit 0
