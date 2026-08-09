# Device and BYOD Policy

**Owner:** IT Operations · **Last reviewed:** April 2026

## Company-issued hardware

Every employee receives a company laptop. The standard issue is a **MacBook Pro 14"
(M4, 24 GB RAM)** for engineering and design, and a **MacBook Air 13" (M4, 16 GB)**
for all other roles. Windows machines (Dell Latitude 7450) are issued on request
where a role requires Windows-only software.

Laptops are refreshed on a **3-year cycle**. Employees may request an early refresh
if the machine no longer meets the needs of the role; requests are reviewed by IT and
the employee's manager.

All company laptops are enrolled in MDM before issue. The MDM agent enforces
full-disk encryption, automatic OS patching, screen lock after 10 minutes, and remote
wipe capability. Removing or disabling the MDM agent is a serious policy violation
and results in immediate loss of corporate access.

## Personal devices — what is allowed

Personal devices may be used for a **limited** set of low-risk activities:

- Email and calendar, via the Gmail and Google Calendar mobile apps
- Slack, via the official mobile app
- Okta Verify for MFA push approvals

Personal devices used for any of the above must have a device passcode, automatic OS
updates enabled, and be enrolled in mobile MDM, which manages only the corporate
apps and can wipe corporate data without touching personal data.

## Personal devices — what is prohibited

Personal devices may **not** be used to:

- Access Meridian WMS production, staging, or any customer environment
- Clone, view, or edit source code
- Access customer inventory data or any Restricted-tier data
- Run Meridian VPN or connect to internal networks

There is no exception process for these. If a role genuinely requires a second
machine, IT will issue one.

## Peripherals and external drives

USB mass-storage devices are **blocked by default** on all company laptops. A
time-limited exception can be requested through the IT service desk with a business
justification and expires after 30 days. USB peripherals that are not mass storage —
keyboards, mice, headsets, docking stations, and the SX-400 charging cradle — are
unaffected.

## Lost or stolen devices

Report a lost or stolen device to `it-help@meridianlogistics.example` and page the
on-call IT engineer **within one hour**. IT will remote-wipe the device. Employees
are not charged for a first lost device; repeated losses are handled with the
employee's manager.

## Return

Hardware is returned within 5 business days of departure using the prepaid label
issued by IT. Unreturned hardware after 30 days is deducted from final pay where
state law permits.
