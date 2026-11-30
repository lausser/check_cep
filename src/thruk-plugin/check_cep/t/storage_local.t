use strict;
use warnings;
use Test::More;
use FindBin;
use lib "$FindBin::Bin/lib", "$FindBin::Bin/../lib";
use File::Find ();
use File::Path qw(make_path);
use POSIX ();

use Fixtures;
use Thruk::CheckCep::Storage;

sub store { return Thruk::CheckCep::Storage->create({ storage => 'local', report_root => $_[0], %{ $_[1] // {} } }) }

my $META  = { status => 'OK', started => '1700000000', duration => '7.5' };
my $FINAL = { schema => 1, status => 'OK', exitcode => 0, summary => 'OK - fine' };

# ---------------------------------------------------------------------------
# factory
# ---------------------------------------------------------------------------
eval { Thruk::CheckCep::Storage->create({ storage => 's3', report_root => '/tmp' }) };
like($@, qr/unknown storage backend/i, 'unknown backend name dies');
eval { Thruk::CheckCep::Storage->create({ storage => '../Local', report_root => '/tmp' }) };
like($@, qr/unknown storage backend/i, 'backend name is an allow-list, not a class name');
isa_ok(store('/tmp'), 'Thruk::CheckCep::Storage::Local');

# ---------------------------------------------------------------------------
# list_runs / get_run
# ---------------------------------------------------------------------------
my $root = Fixtures::build({
    'h/s/1700000000' => { meta => $META, final => $FINAL, report => 1,
                          files => { 'data/a.png' => 'PNG', 'steps.json' => '{}' } },
    'h/s/1700000060' => { meta => \'{"status":', final => \'nope' },
    'h/s/1700000120' => { dir => 1 },
    'h/s/notarun'    => { dir => 1 },
    'h/s/1234567890123' => { dir => 1 },          # 13 digits: not a run
    'h/other/1700000000' => { meta => $META, report => 1 },
});
Fixtures::file($root, 'h/s/README', 'x');
Fixtures::file($root, 'h/s/1700000999', 'a file named like a run');
Fixtures::slink($root, 'h/s/1700000500', "$root/h/other/1700000000");   # symlinked run folder
Fixtures::slink($root, 'h/linked', "$root/h/other");                    # symlinked service folder

my $st   = store($root);
my $runs = $st->list_runs('h', 's');
is_deeply([sort map { $_->{ts} } @{$runs}], [1700000000, 1700000060, 1700000120],
    'only real epoch run folders listed; files, non-run names and symlinks ignored');
my %by_ts = map { $_->{ts} => $_ } @{$runs};
is_deeply($by_ts{1700000000}{meta}, $META, 'meta read');
is_deeply($by_ts{1700000000}{final}, $FINAL, 'trusted final read');
is($by_ts{1700000000}{has_report}, 1, 'has_report');
is($by_ts{1700000060}{meta}, undef, 'damaged meta → undef, no die');
is($by_ts{1700000060}{final}, undef, 'damaged final → undef');
is($by_ts{1700000120}{meta}, undef, 'empty run: meta undef');
is($by_ts{1700000120}{has_report}, 0, 'empty run: no report');

is_deeply($st->list_runs('h', 'missing'), [], 'missing service → empty list');
is_deeply($st->list_runs('nohost', 's'), [], 'missing host → empty list');
is_deeply($st->list_runs('h', 'linked'), [], 'symlinked service folder → empty list');
is_deeply(store("$root/does-not-exist")->list_runs('h', 's'), [], 'missing report root → empty list');

is($st->get_run('h', 's', 1700000000)->{has_report}, 1, 'get_run');
is($st->get_run('h', 's', 1700000001), undef, 'get_run of a missing run');
is($st->get_run('h', 's', 1700000500), undef, 'get_run of a symlinked run folder');
is($st->get_run('h', 'linked', 1700000000), undef, 'get_run through a symlinked service folder');

# metadata files that are symlinks or not regular files are absent
{
    my $r = Fixtures::build({ 'h/s/1700000000' => { report => 1 } });
    Fixtures::slink($r, 'h/s/1700000000/test-meta.json', "$root/h/s/1700000000/test-meta.json");
    Fixtures::slink($r, 'h/s/1700000000/cep-result.json', "$root/h/s/1700000000/cep-result.json");
    POSIX::mkfifo("$r/h/s/1700000000/playwright-report/fifo", 0644);
    my $run = store($r)->get_run('h', 's', 1700000000);
    is($run->{meta}, undef, 'symlinked test-meta.json ignored');
    is($run->{final}, undef, 'symlinked cep-result.json ignored');
    Fixtures::slink($r, 'h/s/1700000000/playwright-report/index.html', "$root/h/s/1700000000/playwright-report/index.html");
    is(store($r)->get_run('h', 's', 1700000000)->{has_report}, 0, 'symlinked index.html is no report');
    is(store($r)->locate('h', 's', 1700000000, ['playwright-report', 'fifo']), undef, 'FIFO refused without blocking');
}

# unreadable metadata of one run is data, not a store failure
SKIP: {
    skip 'running as root: permissions not enforced', 2 if $> == 0;
    my $r = Fixtures::build({ 'h/s/1700000000' => { meta => $META, meta_mode => 0000 } });
    my $run = eval { store($r)->get_run('h', 's', 1700000000) };
    is($@, '', 'EACCES on test-meta.json does not die');
    is($run->{meta}, undef, 'unreadable test-meta.json → undef');
}

# store failures
SKIP: {
    skip 'running as root: permissions not enforced', 3 if $> == 0;
    my $r = Fixtures::build({ 'h/s/1700000000' => { meta => $META } });
    chmod(0000, "$r/h/s");
    eval { store($r)->list_runs('h', 's') };
    isa_ok($@, 'Thruk::CheckCep::StoreError', 'unreadable service dir');
    chmod(0755, "$r/h/s");
    chmod(0000, $r);
    eval { store($r)->list_runs('h', 's') };
    isa_ok($@, 'Thruk::CheckCep::StoreError', 'unreadable report root');
    eval { store($r)->locate('h', 's', 1700000000, ['test-meta.json']) };
    isa_ok($@, 'Thruk::CheckCep::StoreError', 'locate on unreadable report root');
    chmod(0755, $r);
}

# ---------------------------------------------------------------------------
# trust of the final-result record
# ---------------------------------------------------------------------------
{
    my $r = Fixtures::build({
        'h/s/1' => { meta => $META, final => $FINAL, final_mode => 0666 },
        'h/s/2' => { meta => $META, final => $FINAL, final_mode => 0646 },
        'h/s/3' => { meta => $META, final => $FINAL, final_mode => 0600 },
    });
    my $s = store($r);
    is($s->get_run('h', 's', 1)->{final}, undef, 'final mode 0666 untrusted');
    is($s->get_run('h', 's', 2)->{final}, undef, 'final mode 0646 untrusted');
    is_deeply($s->get_run('h', 's', 3)->{final}, $FINAL, 'final mode 0600 trusted');
    is_deeply(store($r, { uid => $> + 1 })->get_run('h', 's', 3)->{final}, undef,
        'final owned by another UID than the viewer → untrusted');
  SKIP: {
        skip 'needs root to chown', 1 unless $> == 0;
        chown(65534, 65534, "$r/h/s/3/cep-result.json");
        is($s->get_run('h', 's', 3)->{final}, undef, 'final owned by nobody → untrusted');
    }
}

# ---------------------------------------------------------------------------
# locate
# ---------------------------------------------------------------------------
{
    my $loc = $st->locate('h', 's', 1700000000, ['playwright-report', 'index.html']);
    ok($loc && $loc->{fh}, 'locate index.html');
    my $content = do { local $/; my $fh = $loc->{fh}; <$fh> };
    is($content, '<html>report h/s/1700000000</html>', 'content');
    is($loc->{size}, length($content), 'size');
    ok($loc->{mtime} > 0, 'mtime');
    is($loc->{trusted}, 1, 'own file is trusted');

    is($st->locate('h', 's', 1700000000, ['data']), undef, 'directory refused');
    is($st->locate('h', 's', 1700000000, ['missing.png']), undef, 'missing file');
    is($st->locate('h', 's', 1700000500, ['playwright-report', 'index.html']), undef, 'symlinked run folder');
    is($st->locate('h', 'linked', 1700000000, ['playwright-report', 'index.html']), undef, 'symlinked service folder');

    Fixtures::slink($root, 'h/s/1700000000/data/x.png', '../test-meta.json');
    is($st->locate('h', 's', 1700000000, ['data', 'x.png']), undef, 'in-run symlink refused');
    Fixtures::slink($root, 'h/s/1700000000/etc', '/etc');
    is($st->locate('h', 's', 1700000000, ['etc', 'passwd']), undef, 'symlink to /etc refused');
    Fixtures::slink($root, 'h/s/1700000000/pw', '/etc/passwd');
    is($st->locate('h', 's', 1700000000, ['pw']), undef, 'symlink to a file outside refused');

    my $untrusted = store($root, { uid => $> + 1, trusted_uid_ranges => [] });
    is($untrusted->locate('h', 's', 1700000000, ['playwright-report', 'index.html'])->{trusted}, 0,
        'owner outside the trusted set → trusted 0');
    my $subuid = store($root, { uid => $> + 1, trusted_uid_ranges => [[$>, 1]] });
    is($subuid->locate('h', 's', 1700000000, ['playwright-report', 'index.html'])->{trusted}, 1,
        'owner inside a sub-UID range → trusted 1');
}

# /etc/subuid parsing
{
    my $f = Fixtures::file(Fixtures::build({}), 'subuid', "other:100000:65536\nme:1001:64536\n# c\n4242:5000:10\n");
    my $s = store('/tmp', { uid => 4242, user => 'me', subuid_file => $f });
    is_deeply($s->{trusted_uid_ranges}, [[1001, 64536], [5000, 10]], 'subuid ranges by user name and uid');
    $s = store('/tmp', { uid => 4242, user => 'me', subuid_file => '/nonexistent/subuid' });
    is_deeply($s->{trusted_uid_ranges}, [], 'unreadable subuid → only own UID');
}

# ---------------------------------------------------------------------------
# concurrent symlink swap: legitimate content or undef, never foreign content
# ---------------------------------------------------------------------------
{
    my $r = Fixtures::build({
        'h/s/1' => { files => { 'data/a.txt' => 'LEGIT' } },
        'h/secret/1' => { files => { 'data/a.txt' => 'FOREIGN' } },
    });
    make_path("$r/swap");
    my $pid = fork();
    die "fork: $!" unless defined $pid;
    if ($pid == 0) {
        my $file = "$r/h/s/1/data/a.txt";
        my $tmpl = "$r/swap/link";
        my $tmpf = "$r/swap/file";
        for (1 .. 1_000_000) {
            symlink("$r/h/secret/1/data/a.txt", $tmpl);
            rename($tmpl, $file);
            open(my $fh, '>', $tmpf); print {$fh} 'LEGIT'; close($fh);
            rename($tmpf, $file);
        }
        POSIX::_exit(0);
    }
    my $s = store($r);
    my ($legit, $absent, $foreign) = (0, 0, 0);
    for (1 .. 10_000) {
        my $loc = $s->locate('h', 's', 1, ['data', 'a.txt']);
        if (!$loc) { $absent++; next }
        my $c = do { local $/; my $fh = $loc->{fh}; <$fh> };
        $c eq 'LEGIT' ? $legit++ : $foreign++;
    }
    kill('KILL', $pid);
    waitpid($pid, 0);
    is($foreign, 0, "concurrent swap: never foreign content ($legit legit, $absent absent)");
    ok($legit > 0, 'concurrent swap: legitimate content served at least once');
}

# ---------------------------------------------------------------------------
# read-only (FR-017)
# ---------------------------------------------------------------------------
{
    my $r = Fixtures::build({
        'h/s/1700000000' => { meta => $META, final => $FINAL, report => 1, files => { 'data/a.png' => 'x' } },
        'h/s/1700000060' => { meta => \'{' },
        'h/s/1700000120' => { dir => 1 },
    });
    my $snap = sub {
        my %s;
        File::Find::find({ no_chdir => 1, wanted => sub {
            my @st = lstat($_);
            my $c  = '';
            if (-f _) { local $/; open(my $fh, '<', $_) or die "$_: $!"; $c = <$fh> // '' }
            $s{$_} = join(':', $st[2], $st[4], $st[7], $st[9], $c);
        } }, $r);
        return \%s;
    };
    my $before = $snap->();
    my $s = store($r);
    $s->list_runs('h', 's');
    for my $ts (1700000000, 1700000060, 1700000120) {
        $s->get_run('h', 's', $ts);
        for my $rel (['test-meta.json'], ['cep-result.json'], ['playwright-report', 'index.html'], ['data', 'a.png']) {
            my $loc = $s->locate('h', 's', $ts, $rel);
        }
    }
    is_deeply($snap->(), $before, 'report tree unchanged (paths, types, modes, sizes, mtimes, contents)');
}

done_testing();
