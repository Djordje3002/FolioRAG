# Replay window
Relay keeps acknowledged events for 72 hours. Consumers can rewind a partition to any offset inside that replay window.

## Expired offsets
When Relay returns OFFSET_GONE, load the newest snapshot and resume from its checkpoint. Older records cannot be recovered from the broker.

## Duplicate delivery
A consumer stores each event ID alongside the committed effect for seven days. Repeated deliveries with the same ID are skipped.

## Hot partitions
If partition lag exceeds 5000 events for ten minutes, split the busiest key range and rebalance the consumer group.
