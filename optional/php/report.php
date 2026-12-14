<?php
// Optional, local-only read-only view. Bind PHP's development server to 127.0.0.1.
declare(strict_types=1);

$base = getenv('WIFISCOPE_API_URL') ?: 'http://127.0.0.1:8765';
$parts = parse_url($base);
if (!is_array($parts) || !in_array(strtolower($parts['scheme'] ?? ''), ['http', 'https'], true) || empty($parts['host']) || isset($parts['user']) || isset($parts['pass'])) {
    http_response_code(500);
    exit('Invalid WiFiScope API URL configuration.');
}
$token = getenv('WIFISCOPE_DASHBOARD_TOKEN') ?: '';
$headers = "Accept: application/json\r\n";
if ($token !== '') {
    $headers .= "Authorization: Bearer " . $token . "\r\n";
}
$context = stream_context_create([
    'http' => [
        'method' => 'GET',
        'header' => $headers,
        'timeout' => 3,
        'ignore_errors' => true,
        'follow_location' => 0,
    ],
]);
$url = rtrim($base, '/') . '/api/snapshot';
$body = @file_get_contents($url, false, $context);
if ($body === false) {
    http_response_code(502);
    exit('Could not read the local WiFiScope API.');
}
$data = json_decode($body, true);
if (!is_array($data) || isset($data['error'])) {
    http_response_code(502);
    exit('WiFiScope API returned an error.');
}
function e(string $value): string {
    return htmlspecialchars($value, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}
$network = $data['network'] ?? [];
$devices = $data['devices'] ?? [];
header('Content-Type: text/html; charset=utf-8');
header("Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'");
header('X-Content-Type-Options: nosniff');
?>
<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>WiFiScope X · Local report</title>
<style>body{font:15px system-ui;max-width:900px;margin:3rem auto;padding:0 1rem;background:#10131b;color:#e7edf5}h1{color:#5ce1e6}section{background:#191f2a;padding:1rem 1.3rem;border-radius:12px;margin:1rem 0}small{color:#9ca8b8}code{color:#a9e9df}li{padding:.3rem}</style>
<h1>WiFiScope X · Local report</h1>
<p><small>Authorized monitoring only. Local-host counters are not per-device traffic.</small></p>
<section><h2>Network</h2><p>Gateway: <code><?= e((string)($network['default_gateway'] ?? 'unavailable')) ?></code></p><p>IPv4: <code><?= e(implode(', ', $network['local_ipv4'] ?? [])) ?></code></p><p>DNS: <code><?= e(implode(', ', $network['dns_servers'] ?? [])) ?></code></p></section>
<section><h2>Observed devices (<?= count($devices) ?>)</h2><ul><?php foreach ($devices as $device): ?><li><?= e((string)($device['alias'] ?? $device['hostname'] ?? $device['mac'] ?? 'Unknown device')) ?> — <?= e((string)($device['last_ip'] ?? 'address unavailable')) ?></li><?php endforeach; ?></ul></section>
</html>
