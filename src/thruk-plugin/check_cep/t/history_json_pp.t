# Runs history.t with the pure-Perl JSON::PP decoder, the fallback when
# Cpanel::JSON::XS is not installed: JSON number/string detection must agree.
use strict;
use warnings;
use FindBin;
use lib "$FindBin::Bin/../lib";
use JSON::PP ();
use Thruk::CheckCep::Storage::Local ();

$Thruk::CheckCep::Storage::Local::JSON = JSON::PP->new->utf8;
my $rc = do "$FindBin::Bin/history.t";
die $@ if $@;
