# Canary promotion
Promote the canary only after 20 minutes below the error budget and a successful smoke test.

## Rollback triggers
Roll back the canary when the error rate stays above 2 percent for five minutes. Freeze all pending promotions.

## Schema changes
Drop a deprecated column two releases after all readers migrate. The deployment pipeline checks for old readers.

## Worker shutdown
Drain the worker queue for 45 seconds before termination. Return unfinished jobs to the broker.
