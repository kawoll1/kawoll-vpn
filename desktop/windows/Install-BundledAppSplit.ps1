# Called by the optional Setup component; Windows enforces kernel signing on load.
$ErrorActionPreference = 'Stop'
$service = 'KawollVPNSplitTunnel'
$sc = Join-Path $env:SystemRoot 'System32\sc.exe'
$target = Join-Path $env:SystemRoot 'System32\drivers\kawoll-split-tunnel.sys'
$source = Join-Path $PSScriptRoot 'mullvad-split-tunnel.sys'
$expected = '4056b22d08115c1a83bc2cafa17de0bb17db3705eac382de77fd7935eeff7edb'
if (Get-Service -Name 'mullvad-split-tunnel','AmneziaVPNSplitTunnel','mullvadsplittunnel' -ErrorAction SilentlyContinue) {
    throw 'Another VPN owns the split-tunnel driver.'
}
$current = Get-Service -Name $service -ErrorAction SilentlyContinue
if ($current) {
    $reg = Get-ItemProperty -LiteralPath "HKLM:\SYSTEM\CurrentControlSet\Services\$service"
    $image = [Environment]::ExpandEnvironmentVariables($reg.ImagePath).Trim('"') -replace '^\\\?\?\\',''
    if ($reg.Type -ne 1 -or $image -ine $target -or (Get-FileHash -LiteralPath $target).Hash -ne $expected) {
        throw 'The installed service or driver does not match the bundled version.'
    }
    if ($current.Status -ne 'Running') { Start-Service -Name $service }
} else {
    if (Test-Path -LiteralPath $target) { throw 'Existing unmanaged driver file.' }
    if ((Get-FileHash -LiteralPath $source).Hash -ne $expected) { throw 'Invalid driver digest.' }
    $copied = $false
    $created = $false
    try {
        [IO.File]::Copy($source, $target, $false)
        $copied = $true
        & $sc create $service 'type=' kernel 'start=' demand 'binPath=' $target
        if ($LASTEXITCODE -ne 0) { throw 'Cannot create driver service.' }
        $created = $true
        Start-Service -Name $service
    } catch {
        if ($created) { & $sc delete $service }
        if ($copied) { Remove-Item -LiteralPath $target -Force }
        throw
    }
}
if ((Get-Service -Name $service).Status -ne 'Running') { throw 'Driver did not start.' }
exit 0
