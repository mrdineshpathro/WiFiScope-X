[CmdletBinding()]
param()

# Passive local endpoint diagnostics only. This script does not probe remote hosts.
$ErrorActionPreference = 'Stop'
$adapters = @(Get-NetAdapter -ErrorAction SilentlyContinue | ForEach-Object {
    [PSCustomObject]@{
        name = $_.Name
        description = $_.InterfaceDescription
        status = $_.Status.ToString()
        mac = $_.MacAddress
        link_speed = $_.LinkSpeed
        kind = if ($_.NdisPhysicalMedium -eq 9) { 'wireless' } else { 'ethernet_or_virtual' }
    }
})
$addresses = @(Get-NetIPAddress -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -notin @('127.0.0.1', '::1') } | ForEach-Object {
    [PSCustomObject]@{
        interface = $_.InterfaceAlias
        address = $_.IPAddress
        family = $_.AddressFamily.ToString()
        prefix_length = $_.PrefixLength
        state = $_.AddressState.ToString()
    }
})
$routes = @(Get-NetRoute -ErrorAction SilentlyContinue | Where-Object { $_.DestinationPrefix -in @('0.0.0.0/0', '::/0') } | ForEach-Object {
    [PSCustomObject]@{
        family = if ($_.DestinationPrefix -eq '::/0') { 'IPv6' } else { 'IPv4' }
        interface = $_.InterfaceAlias
        next_hop = $_.NextHop
        metric = $_.RouteMetric
    }
})
$dns = @(Get-DnsClientServerAddress -ErrorAction SilentlyContinue | ForEach-Object {
    [PSCustomObject]@{ interface = $_.InterfaceAlias; servers = @($_.ServerAddresses) }
})
[PSCustomObject]@{
    generated_at = [DateTimeOffset]::UtcNow.ToString('o')
    source = 'local_windows_endpoint'
    interfaces = $adapters
    addresses = $addresses
    default_routes = $routes
    dns_servers = $dns
    scope_note = 'Local configuration only; no active scan, packet capture or per-device traffic attribution.'
} | ConvertTo-Json -Depth 7
