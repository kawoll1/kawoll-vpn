# Run while kawollVPN is connected, from a separate PowerShell window.
# Use two copies of Windows curl.exe in different paths. Add only ExcludedCurl to
# kawollVPN's exclusion list; record the direct and VPN IPs before this check.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$ExcludedCurl,
    [Parameter(Mandatory)][string]$TunneledCurl,
    [Parameter(Mandatory)][string]$DirectIPv4,
    [Parameter(Mandatory)][string]$VpnIPv4,
    [string]$DirectIPv6,
    [string]$VpnIPv6
)

$ErrorActionPreference = 'Stop'
$excluded = (Get-Item -LiteralPath $ExcludedCurl).FullName
$tunneled = (Get-Item -LiteralPath $TunneledCurl).FullName
if ($excluded -ieq $tunneled) { throw 'Use a different executable path for each policy.' }
if ([bool]$DirectIPv6 -ne [bool]$VpnIPv6) { throw 'Supply both IPv6 addresses or neither.' }

function Confirm-Egress($Family, $Url, $Direct, $Vpn) {
    $expectedDirect = [ipaddress]::Parse($Direct)
    $expectedVpn = [ipaddress]::Parse($Vpn)
    if ($expectedDirect.AddressFamily -ne $Family -or $expectedVpn.AddressFamily -ne $Family) {
        throw "Expected IPs must both belong to $Family."
    }
    if ($expectedDirect.Equals($expectedVpn)) { throw 'Direct and VPN reference IPs must differ.' }
    foreach ($probe in @(@{Path=$excluded; Expected=$expectedDirect; Role='excluded'},
                          @{Path=$tunneled; Expected=$expectedVpn; Role='tunneled'})) {
        $force = if ($Family -eq 'InterNetwork') { '-4' } else { '-6' }
        $value = & $probe.Path -q --noproxy '*' $force --silent --show-error --fail --max-time 12 $Url
        if ($LASTEXITCODE -ne 0) { throw "$($probe.Role) $Family probe failed (curl exit $LASTEXITCODE)." }
        if (-not ([ipaddress]::Parse(($value -join '').Trim()).Equals($probe.Expected))) {
            throw "$($probe.Role) $Family used the wrong egress."
        }
        Write-Output "PASS $($probe.Role) $Family egress"
    }
}

Confirm-Egress 'InterNetwork' 'https://api.ipify.org' $DirectIPv4 $VpnIPv4
if ($DirectIPv6) {
    Confirm-Egress 'InterNetworkV6' 'https://api6.ipify.org' $DirectIPv6 $VpnIPv6
} else {
    Write-Output 'SKIP IPv6: no reference addresses supplied.'
}
