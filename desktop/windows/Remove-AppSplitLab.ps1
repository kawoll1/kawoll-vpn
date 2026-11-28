# Disconnect and close kawollVPN before running this on the test machine.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$service = 'KawollVPNSplitTunnel'
$sc = Join-Path $env:SystemRoot 'System32\sc.exe'
$driver = Join-Path $env:SystemRoot 'System32\drivers\kawoll-split-tunnel.sys'
$hasDriver = Test-Path -LiteralPath $driver
if ($hasDriver -and (Get-FileHash -LiteralPath $driver -Algorithm SHA256).Hash -ne '4056b22d08115c1a83bc2cafa17de0bb17db3705eac382de77fd7935eeff7edb') {
    throw 'Unexpected driver file: no changes made.'
}
$registered = Get-Service -Name $service -ErrorAction SilentlyContinue
if ($registered) {
    if ($registered.Status -ne 'Stopped') {
        Stop-Service -InputObject $registered -ErrorAction Stop
        $registered.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(10))
    }
    & $sc delete $service
    if ($LASTEXITCODE -ne 0) { throw 'Test driver service removal failed.' }
}
if ($hasDriver) {
    Remove-Item -LiteralPath $driver
}
Remove-Item Env:KAWOLL_EXPERIMENTAL_APP_SPLIT -ErrorAction SilentlyContinue
Write-Output 'Test driver removed. Remove saved .exe exclusions in the app before returning to normal mode.'
