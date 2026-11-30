# ELDAHEHA Media Ticket Service (Go)

A small internal service for issuing and validating short-lived, HMAC-SHA256 playback tickets. It is intentionally not exposed as a public reverse-proxy route.

## Security boundaries
- Only callers holding `MEDIA_INTERNAL_KEY` can issue or validate tickets.
- Tickets are bearer credentials; keep them private and never log them.
- Ticket lifetime is constrained to 30–180 seconds.
- Tokens contain user ID, course ID, private asset key, issue/expiry timestamps, and a random token ID.
- Signing and internal authentication use separate secrets (minimum 32 bytes each).
- The service does not store or serve video bytes and does not replace authorization checks. The API must confirm enrollment or preview eligibility before requesting a ticket.
- Short-lived URLs reduce sharing windows but cannot prevent external camera recording or guarantee screenshot blocking.

## Local checks
```sh
go test ./...
go vet ./...
```

## Runtime
The container listens on port 8080 on the private Docker network. Only `GET /health` is intended for health checks; ticket routes require the internal key and remain private.
