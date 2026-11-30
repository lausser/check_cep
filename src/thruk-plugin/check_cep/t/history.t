use strict;
use warnings;
use utf8;
use Test::More;
binmode(Test::More->builder->$_, ":encoding(UTF-8)") for qw(output failure_output todo_output);
use FindBin;
use lib "$FindBin::Bin/lib", "$FindBin::Bin/../lib";

use Fixtures;
use Thruk::CheckCep::Storage;
use Thruk::CheckCep::History;

my $FINAL_OK = { schema => 1, status => 'OK', exitcode => 0, summary => 'OK - test s succeeded' };

# Build one run from raw JSON texts, read it through Storage::Local and
# classify it — JSON decoding is part of every case.
my $n = 0;
sub run_from {
    my (%a) = @_;
    my $ts   = 1700000000 + $n++;
    my %spec = (report => $a{report} // 0);
    $spec{meta}       = ref $a{meta}  ? $a{meta}  : \$a{meta}  if defined $a{meta};
    $spec{final}      = ref $a{final} ? $a{final} : \$a{final} if defined $a{final};
    $spec{final_mode} = $a{final_mode} if defined $a{final_mode};
    my $root  = Fixtures::build({ "h/s/$ts" => \%spec });
    my $store = Thruk::CheckCep::Storage->create({ storage => 'local', report_root => $root });
    my $run   = $store->get_run('h', 's', $ts);
    return Thruk::CheckCep::History::classify($run);
}

sub result_of { my $c = run_from(@_); return [$c->{result}, $c->{result_source}] }

# ---------------------------------------------------------------------------
# Result precedence (data-model.md)
# ---------------------------------------------------------------------------
is_deeply(result_of(meta => '{}'), ['incomplete', 'incomplete'], '{} → incomplete');
is_deeply(result_of(meta => '{"exitcode":"x"}'), ['incomplete', 'incomplete'], 'exitcode "x"');
is_deeply(result_of(meta => '{"exitcode":1.5}'), ['incomplete', 'incomplete'], 'exitcode 1.5');
is_deeply(result_of(meta => '{"exitcode":true}'), ['incomplete', 'incomplete'], 'exitcode true');
is_deeply(result_of(meta => '{"exitcode":"-1"}'), ['incomplete', 'incomplete'], 'exitcode "-1" is no digit string');
is_deeply(result_of(meta => '{"status":"BAD"}'), ['incomplete', 'incomplete'], 'status BAD');
is_deeply(result_of(meta => '{"status":"BAD","exitcode":2}'), ['CRITICAL', 'container'], 'BAD + exitcode 2');
is_deeply(result_of(meta => '{"status":"ok"}'), ['incomplete', 'incomplete'], 'status is case sensitive');
is_deeply(result_of(meta => '{"status":"OK"'), ['incomplete', 'incomplete'], 'truncated JSON');
is_deeply(result_of(meta => '[1,2]'), ['incomplete', 'incomplete'], 'JSON array');
is_deeply(result_of(meta => 'not json at all'), ['incomplete', 'incomplete'], 'not JSON');
is_deeply(result_of(), ['incomplete', 'incomplete'], 'no files at all');
for my $case ([0, 'OK'], [1, 'WARNING'], [2, 'CRITICAL'], [7, 'UNKNOWN'], [-1, 'UNKNOWN']) {
    is_deeply(result_of(meta => qq({"exitcode":$case->[0]})), [$case->[1], 'container'], "exitcode $case->[0]");
}
for my $case (['0', 'OK'], ['1', 'WARNING'], ['2', 'CRITICAL'], ['3', 'UNKNOWN'], ['42', 'UNKNOWN']) {
    is_deeply(result_of(meta => qq({"exitcode":"$case->[0]"})), [$case->[1], 'container'], "exitcode \"$case->[0]\"");
}
is_deeply(result_of(meta => '{"status":"WARNING","exitcode":2}'), ['WARNING', 'container'], 'status wins over exitcode');

# final-result record
is_deeply(result_of(meta => '{"status":"OK"}', final => '{"schema":1,"status":"CRITICAL","exitcode":2}'),
    ['CRITICAL', 'final'], 'final record wins');
is_deeply(result_of(meta => '{"status":"OK"', final => '{"schema":1,"status":"WARNING","exitcode":1,"summary":"WARNING - x"}'),
    ['WARNING', 'final'], 'valid final beside damaged test-meta.json');
is_deeply(result_of(meta => '{"status":"CRITICAL"}', final => '{"schema":2,"status":"OK","exitcode":0}'),
    ['CRITICAL', 'container'], 'unknown schema major → fallback');
is_deeply(result_of(meta => '{"status":"CRITICAL"}', final => '{"schema":1,"status":"OK","exitcode":2}'),
    ['CRITICAL', 'container'], 'exitcode contradicts status → fallback');
is_deeply(result_of(meta => '{"status":"CRITICAL"}', final => '{"schema":1,"status":"OK","exitcode":"0"}'),
    ['CRITICAL', 'container'], 'final exitcode must be an integer, not a string');
is_deeply(result_of(meta => '{"status":"CRITICAL"}', final => '{"schema":1,"status":"BAD","exitcode":0}'),
    ['CRITICAL', 'container'], 'final status invalid → fallback');
is_deeply(result_of(meta => '{"status":"CRITICAL"}', final => '{"schema":1,"status":"OK","exitcode":0'),
    ['CRITICAL', 'container'], 'final truncated → fallback');
is_deeply(result_of(meta => '{"status":"CRITICAL"}', final => '{"schema":1,"status":"OK","exitcode":0}', final_mode => 0666),
    ['CRITICAL', 'container'], 'untrusted (0666) final → container');
is_deeply(result_of(meta => '{"status":"CRITICAL"}', final => '{"schema":1,"status":"OK","exitcode":0}', final_mode => 0664),
    ['CRITICAL', 'container'], 'group-writable final → container');
is_deeply(result_of(final => '{"schema":1,"status":"UNKNOWN","exitcode":3,"summary":"UNKNOWN - podman"}'),
    ['UNKNOWN', 'final'], 'final-only run (podman 125/126/127)');

# backend returns final => undef for an untrusted record
{
    my $c = Thruk::CheckCep::History::classify(
        { ts => 1700000000, meta => { status => 'CRITICAL' }, final => undef, has_report => 1 });
    is_deeply([$c->{result}, $c->{result_source}], ['CRITICAL', 'container'], 'final undef → container');
}

# summary from the final record
is(run_from(meta => '{"status":"OK"}', final => '{"schema":1,"status":"OK","exitcode":0,"summary":"OK - fine"}')->{summary},
    'OK - fine', 'summary taken from the final record');
is(run_from(meta => '{"status":"OK"}')->{summary}, undef, 'no summary without final record');

# ---------------------------------------------------------------------------
# complete / has_report (FR-001a)
# ---------------------------------------------------------------------------
{
    my $c = run_from(meta => '{"status":"OK"', report => 1);
    is($c->{complete}, 0, 'damaged files → incomplete');
    is($c->{has_report}, 0, 'incomplete run with index.html has no report');
    $c = run_from(meta => '{"status":"OK"}', report => 1);
    is($c->{complete}, 1, 'complete');
    is($c->{has_report}, 1, 'complete run with index.html has a report');
    $c = run_from(meta => '{"status":"OK"}');
    is($c->{has_report}, 0, 'complete run without index.html');
}

# ---------------------------------------------------------------------------
# Duration (data-model.md Run.duration), end-to-end from JSON text
# ---------------------------------------------------------------------------
sub duration_of { return run_from(meta => qq({"status":"OK","duration":$_[0]}))->{duration} }
for my $case (
    ['"abc"', '–'], ['"-1"', '–'], ['"1e3"', '–'], ['-1', '–'], ['1e8', '–'], ['true', '–'],
    ['null', '–'], ['"99999999"', '–'], ['{}', '–'], ['[]', '–'], ['""', '–'], ['"7."', '–'],
    ['1e3', '1000.0'], ['1000', '1000.0'], ['0', '0.0'], ['"0"', '0.0'],
    ['"7.45"', '7.5'], ['7.45', '7.5'], ['7.51', '7.5'], ['"7.510"', '7.5'], ['"7.44"', '7.4'],
    ['"9999999.96"', '10000000.0'], ['0.05', '0.1'], ['"0.049"', '0.0'], ['9999999', '9999999.0'],
) {
    is(duration_of($case->[0]), $case->[1], "duration $case->[0] → $case->[1]");
}
is(run_from(meta => '{"status":"OK"}')->{duration}, '–', 'missing duration');
is(run_from(final => '{"schema":1,"status":"UNKNOWN","exitcode":3}')->{duration}, '–', 'final-only run');
is(run_from(meta => '{"duration":"7.5"}')->{duration}, '–', 'incomplete run');

# ---------------------------------------------------------------------------
# started (FR-009), probe location and versions (FR-010, US5)
# ---------------------------------------------------------------------------
{
    my $root = Fixtures::build({
        'h/s/1700000000' => { meta => { status => 'OK', started => '1700000005',
                                        probe_location => 'eu-west',
                                        versions => { plugin => '0.26.0', image => '0.26.0', playwright => '1.65.1' } } },
        'h/s/1700000100' => { meta => { status => 'OK', started => 'garbage' } },
        'h/s/1700000200' => { meta => { status => 'OK', versions => { plugin => '0.24.0' } } },
        'h/s/1700000300' => { meta => { status => 'OK', versions => 'nope', probe_location => { x => 1 } } },
        'h/s/1700000400' => { dir => 1 },
    });
    my $store   = Thruk::CheckCep::Storage->create({ storage => 'local', report_root => $root });
    my $entries = Thruk::CheckCep::History::entries($store->list_runs('h', 's'));
    is_deeply([map { $_->{ts} } @{$entries}], [1700000400, 1700000300, 1700000200, 1700000100, 1700000000],
        'newest first');
    my %by_ts = map { $_->{ts} => $_ } @{$entries};
    is($by_ts{1700000000}{started}, 1700000005, 'started from test-meta.json');
    is($by_ts{1700000100}{started}, 1700000100, 'invalid started → folder name');
    is($by_ts{1700000400}{started}, 1700000400, 'incomplete run → folder name');
    like($by_ts{1700000000}{started_local}, qr/^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d \S+$/, 'local time with zone');
    is($by_ts{1700000000}{probe_location}, 'eu-west', 'probe location');
    is_deeply($by_ts{1700000000}{versions}, { plugin => '0.26.0', image => '0.26.0', playwright => '1.65.1' }, 'versions');
    is_deeply($by_ts{1700000200}{versions}, { plugin => '0.24.0', image => 'unknown', playwright => 'unknown' },
        'missing version parts → unknown');
    is($by_ts{1700000200}{probe_location}, 'unknown', 'missing probe location → unknown');
    is_deeply($by_ts{1700000300}{versions}, { plugin => 'unknown', image => 'unknown', playwright => 'unknown' },
        'versions not an object → unknown');
    is($by_ts{1700000300}{probe_location}, 'unknown', 'probe location not a string → unknown');
    is($by_ts{1700000300}{result}, 'OK', 'row otherwise complete');

    my $sum = Thruk::CheckCep::History::summary($entries);
    is($sum->{count_total}, 5, 'summary total');
    is_deeply($sum->{count_by_result}, { OK => 4, WARNING => 0, CRITICAL => 0, UNKNOWN => 0, incomplete => 1 },
        'summary counts');
    is($sum->{oldest_started}, 1700000005, 'oldest started');
    is($sum->{newest_started}, 1700000400, 'newest started');
}

# empty history
{
    my $sum = Thruk::CheckCep::History::summary([]);
    is($sum->{count_total}, 0, 'empty summary');
    is($sum->{oldest_started}, undef, 'no span for an empty history');
}

# ---------------------------------------------------------------------------
# newest_with_report, incomplete and final-only runs (T043b)
# ---------------------------------------------------------------------------
{
    my $root = Fixtures::build({
        'h/s/1700000000' => { meta => { status => 'OK' }, report => 1 },
        'h/s/1700000100' => { meta => { status => 'CRITICAL' }, report => 1 },
        'h/s/1700000200' => { meta => { status => 'UNKNOWN' } },                       # no report
        'h/s/1700000300' => { meta => \'{"status":', report => 1 },                    # damaged
        'h/s/1700000400' => { dir => 1 },                                              # incomplete
        'h/s/1700000500' => { final => { schema => 1, status => 'UNKNOWN', exitcode => 3, summary => 'UNKNOWN - x' } },
    });
    my $store   = Thruk::CheckCep::Storage->create({ storage => 'local', report_root => $root });
    my $entries = Thruk::CheckCep::History::entries($store->list_runs('h', 's'));
    my $newest  = Thruk::CheckCep::History::newest_with_report($entries);
    is($newest->{ts}, 1700000100, 'newest run with a report skips report-less and incomplete runs');
    my %by_ts = map { $_->{ts} => $_ } @{$entries};
    is_deeply([@{ $by_ts{1700000400} }{qw(result result_source duration)}], ['incomplete', 'incomplete', '–'],
        'incomplete run');
    is_deeply([@{ $by_ts{1700000500} }{qw(result result_source duration)}], ['UNKNOWN', 'final', '–'],
        'final-only run');
    is(Thruk::CheckCep::History::newest_with_report([]), undef, 'no runs → undef');
}

done_testing();
