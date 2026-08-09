# Meridian WMS — API Integration Guide

**Product:** Meridian WMS API · **Version:** v2 · **Audience:** Customer integration engineers

## Base URL and versioning

```
https://api.meridianlogistics.example/v2
```

The v1 API is **deprecated and will be removed on 1 December 2026**. v2 is the
current version. Meridian commits to a minimum of **12 months' notice** before
removing any API version.

## Authentication

The API uses bearer tokens. Generate an API key under **Settings → Integrations → API
Keys** in the WMS; only Administrators can create keys.

```
Authorization: Bearer mws_live_a1b2c3...
```

Keys are scoped to a single site and to a permission set (`read`, `write`, or
`admin`). Keys are shown once at creation and cannot be retrieved afterwards — store
them in a secrets manager.

Keys do not expire automatically, but rotating them quarterly is strongly
recommended. When a key is rotated the previous key stays valid for **1 hour** so
integrations can cut over without dropped requests.

## Rate limits

| Plan | Requests per minute | Burst |
|---|---|---|
| Starter | 60 | 100 |
| Growth | 300 | 500 |
| Enterprise | 1,200 | 2,000 |

Rate limit state is returned on every response in `X-RateLimit-Limit`,
`X-RateLimit-Remaining`, and `X-RateLimit-Reset`. Exceeding the limit returns
**HTTP 429** with a `Retry-After` header in seconds. Clients should honour
`Retry-After` and back off exponentially; retrying immediately will extend the
throttle.

## Pagination

List endpoints are cursor-paginated. Pass `?limit=` (default 50, maximum **500**) and
follow the `next_cursor` value in the response body until it is `null`. Offset
pagination is not supported.

## Core endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/inventory` | List inventory records for a site |
| `GET` | `/inventory/{sku}` | Fetch a single SKU's stock across zones |
| `POST` | `/inventory/adjustments` | Create an inventory adjustment (requires `admin` scope) |
| `GET` | `/orders` | List orders |
| `POST` | `/orders` | Create an order for fulfilment |
| `GET` | `/tasks` | List pick/putaway tasks |
| `GET` | `/audit-log` | Read the audit log (requires `admin` scope) |

## Idempotency

All `POST` endpoints accept an `Idempotency-Key` header. Meridian stores the result
against the key for **24 hours**, so a retried request returns the original response
rather than creating a duplicate record. **Idempotency keys are strongly recommended
for order creation** — network retries without one are the most common cause of
duplicate orders.

## Webhooks

Configure webhook endpoints under **Settings → Integrations → Webhooks**. Available
events: `order.created`, `order.fulfilled`, `inventory.adjusted`, `task.completed`,
and `cycle_count.variance_detected`.

Webhook payloads are signed with HMAC-SHA256; the signature is in the
`X-Meridian-Signature` header. **Always verify the signature before acting on a
payload.** The signing secret is shown once when the webhook is created.

Failed deliveries are retried with exponential backoff for **24 hours**, after which
the event is dropped and the endpoint is marked unhealthy. Meridian expects a 2xx
response within 5 seconds.

## Error format

```json
{
  "error": {
    "code": "insufficient_stock",
    "message": "SKU MRD-8841 has 3 units available, 10 requested",
    "request_id": "req_01HXYZ..."
  }
}
```

Always log `request_id` — Support needs it to trace a failed call.
