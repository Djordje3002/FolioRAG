# Vector rebuilds
Rebuild the vector index on an idle replica after changing the embedding model. Swap the alias only once parity checks pass.

## Search snapshots
An index snapshot is retained for 48 hours while the replacement warms up.

## Alias rollback
Restore the previous alias if search recall drops by more than three percentage points during rollout.

## Refresh lag
The indexer batches updates for ten seconds before committing refreshed documents.
