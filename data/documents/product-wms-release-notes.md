# Meridian WMS — Release Notes

**Product:** Meridian WMS · **Audience:** Customers and Support

## 7.4 — 12 May 2026

**New**

- **Wave picking.** Operators can now be assigned batched waves of up to 40 orders,
  reducing walking distance on high-volume sites. Enable under
  **Settings → Warehouse → Picking → Wave Picking**. Available on Growth and
  Enterprise plans.
- **FEFO pick strategy** (first expired, first out) for zones handling perishable or
  date-controlled stock.
- Cycle count variance tolerance is now configurable per site between 0% and 10%
  (previously fixed at 2%).

**Improved**

- Task generation cycle reduced from 30 minutes to **15 minutes**.
- The audit log export now streams, so exports over 1 million rows no longer time out.

**Fixed**

- Fixed a bug where a short pick approved by a Supervisor could be double-counted
  against the original order if the Operator refreshed the task list mid-approval.
- Fixed incorrect timezone handling in scheduled cycle count reports for sites in
  half-hour offset timezones.

**Deprecated**

- The v1 REST API is deprecated and will be **removed on 1 December 2026**. All
  integrations should migrate to v2. See the API Integration Guide for the migration
  path.

## 7.3 — 3 March 2026

**New**

- Microsoft Dynamics 365 Business Central connector.
- Auditor role, providing read-only access to all data including the audit log.

**Improved**

- Point-in-time recovery window extended from 14 days to **35 days**.
- Reduced SX-400 scanner sync latency by roughly 40% on sites with more than 50
  active devices.

**Fixed**

- Fixed `ERR_ZONE_LOCKED` being returned when two administrators edited different
  zones at the same time.

## 7.2 — 14 January 2026

**New**

- Custom roles for Enterprise plan customers.
- Bulk user import via CSV.

**Improved**

- Zone codes may now be up to 8 characters (previously 6). Existing zone codes are
  unaffected.

**Fixed**

- Fixed a regression in 7.1 where cycle count recount tasks were not assigned to the
  Operator who performed the original count.

## Support window

Meridian supports the **current release and the two preceding minor releases**. As of
7.4, that means 7.4, 7.3, and 7.2 are supported. Customers on 7.1 or earlier should
plan an upgrade; Support can assist but cannot issue fixes for unsupported versions.
