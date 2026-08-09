# Password and Multi-Factor Authentication Policy

**Owner:** Security Engineering · **Last reviewed:** May 2026

## Single sign-on

Okta is the single sign-on provider for all Meridian systems. Employees should never
have a separate password for an internal application; if you encounter one, report
it to IT so the application can be brought behind SSO.

## Password requirements

The Okta password must be **at least 14 characters**. Complexity rules (mandatory
symbols, mixed case) are deliberately not enforced — length and uniqueness matter
more. The password must not appear in the breached-password corpus Okta checks
against at set time.

Passwords **do not expire on a schedule**. Meridian removed 90-day rotation in 2024
because forced rotation produces weaker, more predictable passwords. A reset is
forced only when there is evidence of compromise.

Reusing a Meridian password on any external service is a policy violation. 1Password
is provided to every employee for storing unique credentials.

## Multi-factor authentication

MFA is mandatory for all employees, with no exceptions and no opt-out.

**Supported second factors, in order of preference:**

1. **Hardware security key** (WebAuthn / FIDO2) — required for all engineers,
   Security, Finance, and anyone with production access. Meridian issues YubiKey
   5C NFC and YubiKey 5 Nano.
2. **Okta Verify push with number matching** — acceptable for all other roles.
3. **TOTP authenticator app** — permitted only as a backup factor.

**SMS is not an accepted factor** at Meridian and was disabled across all
applications in 2023 due to SIM-swap risk.

Every employee must register **two factors**, so that losing one device does not
lock them out. New hires register their hardware key on day one.

## Lost or stolen factor

Report a lost or stolen security key or phone to the IT service desk immediately.
Out of hours, page the on-call IT engineer. The lost factor is revoked and a
temporary factor is issued after identity verification over video with a manager
present. Temporary factors expire after **72 hours**.

## Service accounts

Service accounts do not use passwords. They authenticate with short-lived tokens
issued by the internal secrets service, rotated automatically every **24 hours**.
Long-lived static API keys are prohibited in production. Customer-facing API keys
for the Meridian WMS API are a separate mechanism and are covered by the API
Integration Guide.
