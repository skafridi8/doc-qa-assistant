# Information Security Policy

**Owner:** Security Engineering · **Last reviewed:** May 2026 · **Acknowledgement required annually**

## Data classification

Meridian classifies all data into four tiers. The tier determines where the data may
be stored and who may access it.

| Tier | Examples | Storage rule |
|---|---|---|
| Public | Marketing site, published release notes | Anywhere |
| Internal | Org charts, roadmaps, internal runbooks | Company Google Workspace or Confluence only |
| Confidential | Customer contracts, pricing, source code | Approved systems only, access logged |
| Restricted | Customer inventory data, PII, credentials | Production systems only, never copied locally |

**Restricted data may never be downloaded to a laptop, pasted into a chat tool, or
sent to an external AI service.** This includes customer inventory extracts pulled
from Meridian WMS.

## Reporting a security incident

Report any suspected incident to `security@meridianlogistics.example` **within one
hour of discovery**, or immediately page the on-call security engineer via PagerDuty
for anything involving Restricted data or active unauthorised access.

Employees are never penalised for reporting an incident in good faith, including one
they caused themselves. Delay in reporting is treated far more seriously than the
original mistake.

## Phishing

Meridian runs simulated phishing campaigns quarterly. Employees who click a
simulated phish are automatically enrolled in a 20-minute refresher course. Three
clicks within a rolling 12-month period triggers a conversation with the employee's
manager and Security.

Real suspected phishing should be reported with the "Report Phishing" button in
Gmail. Do not forward suspicious mail to colleagues.

## Encryption

All company laptops run full-disk encryption, enforced and verified by the MDM agent.
A laptop that fails its encryption check is automatically blocked from corporate
resources until remediated. Data in transit uses TLS 1.2 or higher; TLS 1.0 and 1.1
are disabled across all Meridian services.

## Third-party services

No customer data may be entered into a third-party service that has not completed a
Meridian vendor security review. This applies to AI assistants, note-taking tools,
and browser extensions. Requests for a vendor review are opened through the IT
service desk and take approximately **10 business days**.

## Access reviews

Access to Confidential and Restricted systems is reviewed **quarterly**. Managers
must attest to their team's access within 10 business days of the review opening.
Access that is not attested is automatically revoked.

## Offboarding

All access is revoked within **4 hours of an employee's departure being recorded in
Workday**. Hardware must be returned within 5 business days using the prepaid
shipping label issued by IT.
