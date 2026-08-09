# Support Escalation Runbook

**Owner:** Customer Support · **Last reviewed:** April 2026 · **Audience:** Internal — Support and Engineering

## When to escalate

Escalate to Engineering when any of the following is true:

- The issue is S1 and not resolved within **30 minutes** of first response
- The issue is S2 and not resolved within **4 hours**
- The issue requires a database change, a code fix, or access to production logs
- Two or more customers report the same symptom within 24 hours — this may indicate
  an incident rather than an isolated ticket
- The customer has invoked `ESCALATE` and the Support engineer cannot resolve it

Do not escalate purely because a customer is frustrated. Loop in the Support Manager
instead; they own the relationship conversation.

## How to escalate

1. Set the ticket's **Escalated** flag in Zendesk. This starts the escalation clock
   and notifies the Support Manager automatically.
2. Page the on-call engineer via PagerDuty using the **Support Escalation** service.
   For S1 only, use the *Urgent* priority, which bypasses do-not-disturb.
3. Post in `#support-escalations` with the ticket link, severity, customer name and
   plan, a one-paragraph symptom summary, and what has already been tried.
4. Stay on the ticket. The Support engineer remains the customer's single point of
   contact throughout — Engineering communicates through Support, not directly to
   the customer, unless the Support Manager arranges otherwise.

## On-call response expectations

| Severity | On-call acknowledgement | Engineering engaged |
|---|---|---|
| S1 | 5 minutes | Immediately, 24/7 |
| S2 | 30 minutes | Within business hours |
| S3 / S4 | Next business day | Triaged into the sprint backlog |

If the on-call engineer does not acknowledge an S1 page within 5 minutes, PagerDuty
escalates automatically to the Engineering Manager, and after a further 5 minutes to
the VP of Engineering.

## Declaring an incident

Any S1 affecting more than one customer is declared an incident. The on-call engineer
becomes Incident Commander until relieved. On declaration:

- Open an incident channel `#inc-YYYY-MM-DD-short-name`
- Post to the status page within **15 minutes** of declaration
- Update the status page at least every **30 minutes** while the incident is open
- Nominate a scribe to keep the timeline

Support owns customer communication; the Incident Commander owns the technical
response. These are never the same person.

## After resolution

- Confirm the fix with the customer before closing the ticket
- A **postmortem is required for every S1 and for any incident affecting more than
  one customer**. It is due within **5 business days** of resolution.
- Postmortems are blameless. The goal is to fix the system, not to identify who made
  a mistake.
- Any action item from a postmortem is filed as a ticket with a named owner and a
  due date. Action items without an owner are not accepted.
