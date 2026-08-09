# Postmortem — Task Generation Outage, 18 March 2026

**Incident:** INC-2026-03-18-task-gen · **Severity:** S1 · **Duration:** 2 hours 41 minutes
**Incident Commander:** R. Okafor · **Status:** Resolved · **Blameless**

## Summary

Between 06:12 and 08:53 UTC on 18 March 2026, the task generation service stopped
producing pick and putaway tasks for all customers in the `us-east` region. Operators
on 34 customer sites could scan and view inventory but received no new work
assignments. Picking was effectively halted at those sites for the duration.

No data was lost or corrupted. No customer data was exposed.

## Impact

- 34 customer sites affected, all in `us-east`
- Approximately 11,400 tasks delayed; all generated correctly after recovery
- 19 support tickets, 6 of them S1
- Three Enterprise customers claimed service credits under the SLA, all approved

## Timeline (UTC)

| Time | Event |
|---|---|
| 05:58 | Release 7.3.2 deployed to `us-east`, including a change to the task generation query |
| 06:12 | Task generation cycle runs and silently produces zero tasks |
| 06:31 | First customer ticket, reported as S2 by the customer |
| 06:44 | Second and third tickets; Support recognises a shared symptom and escalates |
| 06:49 | On-call engineer paged, acknowledges in 3 minutes |
| 06:58 | Incident declared, `#inc-2026-03-18-task-gen` opened, status page updated |
| 07:20 | Root cause identified as the 7.3.2 query change |
| 07:35 | Rollback to 7.3.1 begins |
| 08:14 | Rollback complete; task generation resumes |
| 08:53 | Backlog of 11,400 tasks fully drained; incident resolved |

## Root cause

The 7.3.2 release changed the task generation query to add zone-level filtering for
the upcoming wave picking feature. The new query joined against `zone_assignments`
using an inner join. On sites where a zone had no currently assigned Operator — a
valid and common configuration overnight — the inner join eliminated every candidate
row, so the query returned no tasks.

The change passed CI because the test fixtures always assigned at least one Operator
per zone. No test covered the unassigned-zone case, because until this release the
assignment table was not part of the query.

## What went wrong

- **The failure was silent.** Task generation returning zero rows was
  indistinguishable from "there is genuinely no work", so no alert fired. We learned
  about it from customers, 19 minutes after it started.
- **The test fixtures encoded an assumption** — every zone has an Operator — that is
  not enforced anywhere in the product.
- Rollback took 39 minutes, longer than our 15-minute target, because the deploy
  tooling required a manual approval step that the on-call engineer did not have
  permission to grant at 07:35.

## What went right

- Support correctly recognised a multi-customer pattern and escalated at the second
  and third tickets rather than treating them as isolated.
- On-call acknowledged in 3 minutes against a 5-minute target.
- The status page was updated within 15 minutes of declaration, as required.

## Action items

| # | Action | Owner | Due | Status |
|---|---|---|---|---|
| 1 | Alert when task generation produces zero tasks for a site that has open orders | S. Iyer | 25 Mar 2026 | Done |
| 2 | Change the join to a left join and add a test covering zones with no assigned Operator | R. Okafor | 25 Mar 2026 | Done |
| 3 | Grant on-call engineers standing deploy-rollback permission | D. Marchetti | 1 Apr 2026 | Done |
| 4 | Audit test fixtures for other implicit "always populated" assumptions | S. Iyer | 15 Apr 2026 | Done |
| 5 | Add a canary site check to the deploy pipeline that verifies task generation post-release | D. Marchetti | 30 Apr 2026 | Done |
