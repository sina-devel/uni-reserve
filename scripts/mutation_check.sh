#!/bin/sh
# Mutation check for the M02 test suite (docs/agentic/m02-module-boundaries.md §4).
# Breaks one rule at a time, runs unit + integration tests, restores the file.
# A useful suite must FAIL for every mutant. Run inside the test image, e.g.:
#   docker compose --profile test run --rm tests sh scripts/mutation_check.sh
# M1 (node lock removed) needs the race test instead:
#   sed -i 's/        .with_for_update()$//' services/catalog/api.py && RACE_RUNS=5 pytest -s tests/load
set -u
run() {
  desc="$1"; file="$2"; expr="$3"
  cp "$file" /tmp/orig
  sed -i "$expr" "$file"
  if cmp -s "$file" /tmp/orig; then echo "NOT APPLIED | $desc"; return; fi
  out=$(pytest -q -p no:cacheprovider -x tests/unit tests/integration 2>&1 | tail -1)
  cp /tmp/orig "$file"
  echo "$desc | $out"
}
run "M2 skip audit entry on transitions" services/booking/service.py '/^    audit.record($/,/^    )$/{/^    audit.record($/s/^    audit.record(/    (lambda *a, **k: None)(/}'
run "M3 quota (BR-5) checked first" services/policy/validators.py 's/^    (br7_not_retired, False),$/    (br5_quota, True),\n    (br7_not_retired, False),/;s/^    (br5_quota, True),$//'
run "M5 late-cancellation flag inverted" services/booking/service.py 's/b.late_cancellation = now > b.start_at - cutoff/b.late_cancellation = now < b.start_at - cutoff/'
run "M8 closed intervals in availability" services/booking/availability.py 's/if load.start < b and load.end > a/if load.start <= b and load.end >= a/'
run "M9 everybody may view any booking" services/booking/service.py 's/return b.user_id == user.id or identity.can(user, "booking.view_department", department_id)/return True/'
run "M10 quota rule disabled" services/policy/validators.py 's/    if limit is None:\n        return None/X/;s/    limit = ctx.quota_limit_gpu_hours$/    limit = None/'
run "M11 own-overlap pre-check removed (DB exclusion constraint remains)" services/booking/service.py 's/    if own:$/    if False:/'
run "M12 pending booking does not expire" services/booking/service.py 's/PENDING_TTL = timedelta(hours=48)/PENDING_TTL = timedelta(hours=480)/'
