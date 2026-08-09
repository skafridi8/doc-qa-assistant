# Meridian WMS — Administrator Manual

**Product:** Meridian WMS · **Version:** 7.4 · **Audience:** Customer warehouse administrators

## Overview

Meridian WMS is the warehouse management platform that tracks inventory, directs
picking and putaway, and reconciles stock across a customer's sites. This manual
covers administrative configuration. End-user picking workflows are covered in the
in-app help.

## User roles

Meridian WMS ships with four built-in roles. Custom roles are available on the
Enterprise plan only.

| Role | Capabilities |
|---|---|
| Operator | Execute picks, putaways, and cycle counts on an assigned zone |
| Supervisor | Everything an Operator can do, plus reassign tasks and approve short picks |
| Administrator | Configure zones, users, and integrations; view all reports |
| Auditor | Read-only access to all data including the full audit log |

A user may hold only one role per site but may hold different roles at different
sites.

## Zone configuration

Zones are configured under **Settings → Warehouse → Zones**. Each zone requires a
unique code (maximum 8 characters, uppercase alphanumeric), a pick strategy, and at
least one assigned Operator.

Available pick strategies are `FIFO`, `LIFO`, `FEFO` (first expired, first out), and
`NEAREST`. FEFO requires that inventory records carry an expiry date; items without
one are picked last under FEFO.

Changing a zone's pick strategy takes effect on the **next task generation cycle**,
which runs every 15 minutes. In-flight tasks retain the strategy they were created
with.

## Cycle counts

Cycle counts are scheduled under **Operations → Cycle Counts**. Meridian supports
scheduled counts (recurring by zone) and ad-hoc counts. A count that finds a variance
above the site's tolerance threshold — **2% by default** — automatically creates a
recount task and notifies the site Supervisor.

Variance tolerance is configured per site and can be set between 0% and 10%. Setting
it to 0% means every variance, however small, triggers a recount.

## Inventory adjustments

Manual inventory adjustments require the Administrator role and a reason code. All
adjustments are written to the audit log with the acting user, timestamp, before and
after quantities, and reason code. **Audit log entries cannot be edited or deleted by
any role, including Administrator.** The audit log is retained for 7 years.

## Integrations

Meridian WMS integrates with ERP systems over the REST API described in the API
Integration Guide. Built-in connectors are available for NetSuite, SAP Business One,
and Microsoft Dynamics 365 Business Central.

Integration credentials are configured under **Settings → Integrations** and are
visible only to Administrators. Rotating an integration credential does not
interrupt in-flight syncs; the old credential remains valid for **1 hour** after
rotation to allow a clean cutover.

## Backups

Customer data is backed up continuously with point-in-time recovery to any moment in
the previous **35 days**. Customers on the Enterprise plan may request a data export
at any time through Support; exports are delivered within 2 business days as
newline-delimited JSON.
