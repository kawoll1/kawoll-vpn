# Disconnect and close kawollVPN before running this on the test machine.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$service = 'KawollVPNSplitTunnel'
$sc = Join-Path $env:SystemRoot 'System32\sc.exe'
$driver = Join-Path $env:SystemRoot 'System32\drivers\kawoll-split-tunnel.sys'
$hasDriver = Test-Path -LiteralPath $driver
if ($hasDriver) {
    $stream = [IO.File]::OpenRead($driver)
    $sha = [Security.Cryptography.SHA256]::Create()
    try { $digest = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '') }
    finally { $stream.Dispose(); $sha.Dispose() }
    if ($digest -ne '4056b22d08115c1a83bc2cafa17de0bb17db3705eac382de77fd7935eeff7edb') {
        throw 'Unexpected driver file: no changes made.'
    }
}
$registered = Get-CimInstance Win32_SystemDriver -Filter "Name='$service'"
if ($registered) {
    if ($registered.State -ne 'Stopped') {
        & $sc stop $service
        if ($LASTEXITCODE -ne 0) { throw 'Cannot stop test driver.' }
        for ($attempt = 0; $attempt -lt 20; $attempt++) {
            $registered = Get-CimInstance Win32_SystemDriver -Filter "Name='$service'"
            if ($registered.State -eq 'Stopped') { break }
            Start-Sleep -Milliseconds 250
        }
        if ($registered.State -ne 'Stopped') { throw 'Test driver is still running.' }
    }
    & $sc delete $service
    if ($LASTEXITCODE -ne 0) { throw 'Test driver service removal failed.' }
}
if ($hasDriver) {
    Remove-Item -LiteralPath $driver
}
Remove-Item Env:KAWOLL_EXPERIMENTAL_APP_SPLIT -ErrorAction SilentlyContinue
Write-Output 'Test driver removed. Remove saved .exe exclusions in the app before returning to normal mode.'
