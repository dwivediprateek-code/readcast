# 0004 Listen reports under share links

- **Status:** Accepted
- **Date:** 2026-12-22
- **Decided by:** Owner (approved `006-listen-stats` with this ADR listed as an acceptance point, D-063 and D-065)
- **Reversibility:** Costly. The route can be removed later, and old pages would then just get `405`. Stats already gathered would be lost.
- **Amends:** [0003](0003-share-links-and-one-step-recordings.md), whose rule was "only `GET` and `HEAD` are allowed" under `/s`.

## Context

Feature 006 shows the sharer anonymous listening stats for each link. Only the listener's page knows how long audio played, so that page has to tell the server. ADR 0003 made `/s` read-only. Detail: `specs/features/006-listen-stats/`, D-060 to D-064.

## Decision

- **`POST` is accepted at exactly one path, `/s/<token>/listen`.** Every other path under `/s` keeps 0003's rules unchanged, including `405 Allow: GET, HEAD`. The route goes through the share dispatcher, so it keeps the same constant-time lookup, the same gone `404`, the same headers, no cookie and the masked log. The same-origin rule for non-`GET` requests applies to it as it does to every route.
- **Stats are kept per link in `READCAST_AUTH_DIR/listens/<sha256(token)[:32]>.json`**, next to `shares.json`, outside episode folders. Every write holds the auth folder lock, so creating, stopping and counting are serialised, and a report can't outlive its link.
- **The server only counts and caps.** It stores no name, IP address, user agent, referrer, cookie or device id, and bodies are never logged.

## Alternatives rejected

- **Counting audio `GET` requests on the server:** browsers fetch audio in `Range` pieces, preload, and re-request after seeking. Request counts can't tell a play from a preload, and say nothing about time listened.
- **A third-party analytics service:** it sends listeners' data off the machine, needs a cookie or fingerprint, and costs money.
- **A path outside `/s` (for example `/api/listen`):** it would sit on the signed-in side of the gate and need its own exception there. Under `/s`, the existing dispatcher already gives the right headers and `404`.

## Consequences

- **Easier:** the sharer learns whether a link landed, and the listener's page stays visually unchanged.
- **Harder:** `/s` is no longer read-only, so anyone with a link can write small amounts of data. The caps in AC-006.4 bound this, but they don't stop plausible fake plays at real-time speed (accepted by the owner). The auth folder lock now also serialises report writes.
- **Revisit when:** there is more than one server process, reports need per-day history, or the gear moves to `commercial-mvp` (consider a database and a listener notice).
