#!/usr/bin/env perl
use strict;
use warnings;
use JSON::PP qw(encode_json);
use Socket qw(inet_aton);

my @leases;
while (my $line = <STDIN>) {
    chomp $line;
    my @field = split /\s+/, $line;
    next unless @field >= 4;
    my ($expiry, $mac, $ip, $hostname) = @field[0..3];
    next unless $mac =~ /\A(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}\z/;
    next unless defined inet_aton($ip);
    $hostname = '' if $hostname eq '*' || $hostname eq '-';
    push @leases, { expiry => $expiry, mac => lc($mac), ipv4 => $ip, hostname => $hostname };
}
print encode_json(\@leases), "\n";
