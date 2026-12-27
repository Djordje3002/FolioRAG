# Snapshot retention
The archive retains daily snapshots for 35 days. Each export is compressed before transfer.

## Restore procedure
To restore a snapshot, pause consumers, verify its checksum and import the manifest before replaying events.

## Expired export links
A download link expires after 15 minutes. Request a fresh link from the archive console to retry the transfer.

## Cold storage
Cold storage holds one monthly recovery point per region for twelve months. Retrieval can take six hours.
