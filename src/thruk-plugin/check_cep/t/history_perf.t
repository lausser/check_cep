use strict;
use warnings;
use Test::More;
use FindBin;
use lib "$FindBin::Bin/lib", "$FindBin::Bin/../lib";
use Time::HiRes qw(time);

use Fixtures;
use Thruk::CheckCep::Storage;
use Thruk::CheckCep::History;

# SC-003 budget for the non-rendering part: 1,500 runs (one per minute, 24 h)
my %spec;
my $start = 1700000000;
for my $i (0 .. 1499) {
    my $ts = $start + 60 * $i;
    my $status = (qw(OK OK OK WARNING CRITICAL UNKNOWN))[$i % 6];
    $spec{"h/s/$ts"} = {
        meta => { started => "$ts", finished => $ts + 8, hostname => 'h', servicedescription => 's',
                  exitcode => 0, duration => '7.510', probe_location => 'local', status => $status,
                  layers => [{ position => 1, path => '/omd/sites/x/etc/check_cep/tests/h/s', type => 'directory' }],
                  versions => { plugin => '0.26.0', image => '0.26.0', playwright => '1.65.1' } },
        ($i % 3 ? (final => { schema => 1, status => $status, exitcode => { OK => 0, WARNING => 1, CRITICAL => 2, UNKNOWN => 3 }->{$status},
                              summary => "$status - test s", written => "$ts", plugin_version => '0.26.0' }) : ()),
        report => 1,
    };
}
my $root = Fixtures::build(\%spec);

my $t0      = time();
my $store   = Thruk::CheckCep::Storage->create({ storage => 'local', report_root => $root });
my $entries = Thruk::CheckCep::History::entries($store->list_runs('h', 's'));
my $summary = Thruk::CheckCep::History::summary($entries);
my $elapsed = time() - $t0;

is(scalar @{$entries}, 1500, '1,500 entries');
is($summary->{count_total}, 1500, 'summary total');
cmp_ok($elapsed, '<', 1.0, sprintf('list_runs + classification in %.3f s (< 1 s, well under the 2 s page budget)', $elapsed));

done_testing();
