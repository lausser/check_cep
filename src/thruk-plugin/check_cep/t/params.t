use strict;
use warnings;
use utf8;
use Test::More;
binmode(Test::More->builder->$_, ":encoding(UTF-8)") for qw(output failure_output todo_output);
use Encode ();
use FindBin;
use lib "$FindBin::Bin/../lib";

use Thruk::CheckCep::Params;

my $BASE = '/site/thruk/cgi-bin/check_cep.cgi';

sub parse { return Thruk::CheckCep::Params::parse_request($BASE . $_[0], $BASE) }

# ---------------------------------------------------------------------------
# page mode: forward / history
# ---------------------------------------------------------------------------
is_deeply(parse('?host=web01&service=Login&ts=1700000000'),
    { mode => 'page', host => 'web01', service => 'Login', ts => '1700000000', history => 0 },
    'forward with ts');
is_deeply(parse('?host=web01&service=Login'),
    { mode => 'page', host => 'web01', service => 'Login', ts => undef, history => 0 },
    'forward without ts');

for my $flag ('show_history=1', 'show_history=', 'show_history') {
    my $r = parse("?host=h&service=s&$flag");
    is($r->{history}, 1, "history mode for '$flag'");
}
is(parse('?show_history&host=h&service=s')->{history}, 1, 'bare show_history first');
is(parse('?host=h&service=s')->{history}, 0, 'no show_history: forward mode');

# query values decoded once, strict UTF-8
is(parse('?host=shop%20%26%20co&service=m5%20price')->{host}, 'shop & co', 'encoded & and space');
is(parse('?host=a+b&service=s')->{host}, 'a b', '+ is a space in the query');
is(parse('?host=a%2Bb&service=s')->{host}, 'a+b', '%2B is a plus');
is(parse('?host=M%C3%BCller&service=s')->{host}, 'Müller', 'UTF-8 decoded');
is(parse('?host=100%25&service=s')->{host}, '100%', '%25 decoded once');
is(parse('?host=%2541&service=s')->{host}, '%41', 'double-encoded stays literal after one decode');
is(parse('?host=a%23b%3Dc%3Fd&service=s')->{host}, 'a#b=c?d', 'query delimiters in a value');
is(parse('?host=%3Cscript%3E&service=s')->{host}, '<script>', 'markup is a literal value (escaped later)');
is(parse('?host=h&service=s&unrelated=1')->{host}, 'h', 'unknown parameters ignored');

# rejections
for my $q (
    '',                                     # nothing
    '?service=s',                           # missing host
    '?host=h',                              # missing service
    '?host=&service=s',                     # empty host
    '?host=h&service=',                     # empty service
    '?host',                                # bare host
    '?host=a&host=b&service=s',             # repeated host
    '?host=h&service=s&service=t',          # repeated service
    '?host=h&service=s&ts=1&ts=2',          # repeated ts
    '?host=h&service=s&show_history&show_history=1',   # repeated show_history
    '?host=h&service=s&ts=',                # empty ts
    '?host=h&service=s&ts=abc',
    '?host=h&service=s&ts=-1',
    '?host=h&service=s&ts=1234567890123',   # 13 digits
    '?host=h&service=s&ts=%D9%A3',          # Arabic-Indic digit
    '?host=..&service=s',
    '?host=.&service=s',
    '?host=%2e%2e&service=s',
    '?host=a%2Fb&service=s',                # encoded slash
    '?host=a/b&service=s',
    '?host=a%5Cb&service=s',                # backslash
    '?host=a%00b&service=s',                # NUL
    '?host=a%0Ab&service=s',                # control char
    '?host=a%7Fb&service=s',                # DEL
    '?host=a%C2%85b&service=s',             # C1 control (NEL)
    '?host=%FF&service=s',                  # invalid UTF-8
    '?host=%C3&service=s',                  # truncated UTF-8
    '?host=%zz&service=s',                  # invalid escape
    '?host=abc%&service=s',                 # dangling %
    '?host=' . ('x' x 256) . '&service=s',  # too long
    '?host=' . ('%C3%BC' x 128) . '&service=s',   # 256 bytes UTF-8
) {
    ok(!defined parse($q), "rejected: " . substr($q, 0, 60));
}
ok(defined parse('?host=' . ('x' x 255) . '&service=s'), '255 bytes accepted');
ok(defined parse('?host=' . ('%C3%BC' x 127) . '&service=s'), '254 bytes UTF-8 accepted');

# ---------------------------------------------------------------------------
# file mode: /<host>/<service>/<ts>/<relpath>
# ---------------------------------------------------------------------------
is_deeply(parse('/web01/Login/1700000000/playwright-report/index.html'),
    { mode => 'file', host => 'web01', service => 'Login', ts => '1700000000',
      relpath => ['playwright-report', 'index.html'] },
    'file path');
is_deeply(parse('/shop%20%26%20co/m5%20price/1700000000/data/a%20b.png')->{relpath},
    ['data', 'a b.png'], 'relpath segments decoded once');
is(parse('/shop%20%26%20co/m5%20price/1700000000/x')->{host}, 'shop & co', 'host segment decoded');
is(parse('/a+b/s/1/x')->{host}, 'a+b', '+ stays a plus in the path');
is(parse('/M%C3%BCller/s/1/x')->{host}, 'Müller', 'UTF-8 path segment');
is(parse('/h/s/1/trace/index.html?trace=../data/x.zip')->{relpath}[1], 'index.html',
    'query string ignored in file mode');
is(parse('/h/s/1/%2541')->{relpath}[0], '%41', '%25 decoded exactly once');

for my $p (
    '/',                                     # nothing
    '/h',                                    # host only
    '/h/s',                                  # no ts
    '/h/s/1',                                # no relpath
    '/h/s/1/',                               # empty relpath
    '/h/s/1/a//b',                           # empty segment
    '/h/s/1/./x',
    '/h/s/1/../x',
    '/h/s/1/%2e%2e/x',
    '/h/s/1/%2E%2E/x',
    '/h/s/1/data/..',
    '/h/s/1/data%2F..%2Ftest-meta.json',     # encoded slash
    '/h/s/1/a%00b',                          # NUL
    '/h/s/1/a%FFb',                          # invalid UTF-8
    '/h/s/x/index.html',                     # bad ts
    '/../s/1/x',
    '/%2e%2e/s/1/x',
    '/h/../1/x',
    '/%2Fetc/s/1/passwd',
    '/h%2F..%2F..%2Fetc/s/1/passwd',
    '//etc/passwd',
    '/h/s/1/%zz',
) {
    ok(!defined parse($p), "rejected path: $p");
}

# every accepted result never contains a path separator in any component
my @payloads = ('..', '%2e%2e', '%252e', '%252e%252e', '%2F', '%252F', '/etc/passwd',
                '%2Fetc%2Fpasswd', '<script>', '%3Cscript%3E', '%25', 'ü', '%C3%BC', 'a b', 'a%20b',
                '%5C', '\\', '%00');
my $accepted = 0;
for my $x (@payloads) {
    for my $uri ("?host=$x&service=$x&ts=1", "/$x/s/1/$x", "/h/$x/1/a/$x/b") {
        my $r = parse($uri) or next;
        $accepted++;
        for my $v (grep { defined } $r->{host}, $r->{service}, @{ $r->{relpath} // [] }) {
            unlike($v, qr{[/\\\x00]}, "no separator from $uri");
            ok($v ne '..' && $v ne '.', "no dot segment from $uri");
        }
    }
}
ok($accepted > 0, 'some payloads decode to harmless literals');

# outside the base
ok(!defined Thruk::CheckCep::Params::parse_request('/site/thruk/cgi-bin/other.cgi?host=h&service=s', $BASE),
    'other cgi rejected');
ok(!defined Thruk::CheckCep::Params::parse_request($BASE . 'x?host=h&service=s', $BASE),
    'base prefix without separator rejected');

done_testing();
