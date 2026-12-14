#!/usr/bin/env ruby
# Render a compact, escaped-as-text summary from a WiFiScope JSON report on stdin.
require 'json'

report = JSON.parse($stdin.read)
network = report.fetch('network', {})
usage = report.fetch('bandwidth', {}).fetch('last_24_hours', {})
devices = report.fetch('devices', [])
puts 'WiFiScope X — authorized network report'
puts "Generated: #{report['generated_at'] || 'unknown'}"
puts "Gateway: #{network['default_gateway'] || 'unavailable'}"
puts "Local IPv4: #{Array(network['local_ipv4']).join(', ')}"
puts "Devices observed: #{devices.length}"
puts "Host RX (24h): #{usage.fetch('rx', 0)} bytes"
puts "Host TX (24h): #{usage.fetch('tx', 0)} bytes"
puts 'Scope: local host interfaces only; not per-device or whole-LAN traffic.'
