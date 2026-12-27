# Rate limits
The gateway permits 120 requests per minute per workspace. A burst can consume up to 30 additional tokens.

## Throttling
On HTTP 429, observe the Retry-After header before sending another request. Random jitter spreads retries across clients.

## Request deadlines
A request times out after 800 milliseconds. The gateway cancels unfinished upstream calls at the deadline.

## Webhook retries
A webhook gets six delivery attempts over 24 hours before it moves to the dead letter queue.
