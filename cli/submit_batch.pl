#!/usr/bin/env perl
# cli/submit_batch.pl
# Usage: perl cli/submit_batch.pl --design chip-A100 --type simulation --count 3 --priority 8

use strict;
use warnings;
use Getopt::Long;       # argument parsing  (like argparse)
use LWP::UserAgent;     # HTTP client       (like httpx)
use JSON;               # JSON encode/decode
use Time::HiRes qw(time);

# ---- Parse arguments ----
my ($design, $job_type, $count, $priority) = ("chip-A100", "simulation", 1, 5);

GetOptions(
    "design=s"   => \$design,
    "type=s"     => \$job_type,
    "count=i"    => \$count,
    "priority=i" => \$priority,
) or die "Usage: $0 --design <id> --type <type> --count <n> --priority <1-10>\n";

# ---- Config ----
my $API_BASE = "http://localhost:8000";
my $API_KEY  = "MY-API-KEY";

# ---- HTTP client ----
my $ua = LWP::UserAgent->new(timeout => 30);

# ---- Submit one job ----
sub submit_job {
    my ($payload) = @_;

    my $response = $ua->post(
        "$API_BASE/jobs",
        "Content-Type" => "application/json",
        "x-api-key"    => $API_KEY,
        Content        => encode_json($payload),
    );

    unless ($response->is_success) {
        warn "  Failed: " . $response->status_line . "\n";
        return undef;
    }

    return decode_json($response->decoded_content);
}

# ---- Main ----
print "\nSubmitting $count $job_type job(s) for $design (priority $priority)...\n\n";

my $start     = time();
my @submitted = ();

for my $i (1 .. $count) {
    my $job = submit_job({
        job_type  => $job_type,
        priority  => $priority,
        design_id => $design,
        config    => { batch_index => $i },
    });

    if ($job) {
        my $short_id = substr($job->{job_id}, 0, 8);
        printf "  ✓ %s... | %-12s | priority %d\n",
               $short_id, $job->{job_type}, $job->{priority};
        push @submitted, $job->{job_id};
    }
}

my $duration = time() - $start;
printf "\nDone: %d submitted in %.2fs\n", scalar @submitted, $duration;

# ---- Poll status ----
if (@submitted) {
    print "\nPolling for completion...\n";
    my %remaining = map { $_ => 1 } @submitted;

    while (%remaining) {
        sleep 2;
        foreach my $job_id (keys %remaining) {
            my $response = $ua->get(
                "$API_BASE/jobs/$job_id",
                "x-api-key" => $API_KEY,
            );
            next unless $response->is_success;

            my $job    = decode_json($response->decoded_content);
            my $status = $job->{status};

            if ($status eq "passed" || $status eq "failed") {
                my $icon     = $status eq "passed" ? "✓" : "✗";
                my $short_id = substr($job_id, 0, 8);
                printf "  %s %s... → %s\n", $icon, $short_id, $status;
                delete $remaining{$job_id};
            }
        }
        printf "  ... %d job(s) still running\n", scalar keys %remaining
            if %remaining;
    }
    print "All jobs complete.\n";
}