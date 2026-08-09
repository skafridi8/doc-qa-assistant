# SX-400 Handheld Scanner — Hardware Manual

**Product:** Meridian SX-400 · **Firmware:** 3.2 · **Audience:** Warehouse operators and site administrators

## Specifications

| Property | Value |
|---|---|
| Display | 4.7" capacitive touchscreen, 720 × 1280 |
| Scan engine | 2D imager, reads 1D and 2D barcodes including QR and DataMatrix |
| Scan range | 5 cm to 8 m (retro-reflective label) |
| Battery | 5200 mAh removable, **12 hours** typical shift use |
| Charge time | 3.5 hours in cradle, 4.5 hours via USB-C |
| Drop rating | 1.8 m onto concrete |
| Ingress rating | IP65 — dust-tight, protected against water jets |
| Operating temperature | −10 °C to 50 °C |
| Wireless | Wi-Fi 6, Bluetooth 5.2 |
| Weight | 385 g including battery |

The SX-400 is **not** rated for submersion. IP65 covers water jets, not immersion; a
device dropped in liquid should be taken out of service and returned for inspection.

## Charging

Use the SX-400 5-bay charging cradle or a USB-C PD charger rated at 20 W or higher.
Chargers below 20 W will charge the device very slowly or not at all while it is in
use.

Batteries are removable and hot-swappable: the device retains state for **90 seconds**
with the battery removed, so an operator can swap a depleted battery mid-shift
without logging back in.

Battery health degrades below 80% capacity after roughly 800 charge cycles, typically
18–24 months of daily use. Replacement batteries are ordered through Support.

## Pairing with Meridian WMS

1. Power on and connect to the site Wi-Fi network.
2. On the WMS, go to **Settings → Devices → Add Device** and generate a pairing code.
   Codes expire after **10 minutes**.
3. Enter the 6-digit pairing code on the scanner.
4. The device appears under **Settings → Devices** with its serial number and
   firmware version.

A device may be paired to only one site at a time. To move a device between sites,
unpair it from the first site first.

## Firmware updates

Firmware updates are pushed automatically from the WMS during the site's configured
maintenance window. A device must be in the cradle and above 40% battery to accept an
update. Updates take approximately 8 minutes; the device is unavailable during this
time.

Firmware may not be downgraded once applied.

## Error codes

| Code | Meaning | Action |
|---|---|---|
| `E-101` | Scan engine failure | Restart the device. If it persists, the imager has failed — return for service |
| `E-204` | Wi-Fi authentication failed | Verify the site network credentials in device settings |
| `E-207` | Cannot reach the WMS | Check the site network; the device queues scans offline and syncs when reconnected |
| `E-310` | Battery not recognised | Reseat the battery. Non-Meridian batteries are not supported |
| `E-402` | Device unpaired at server | Re-pair the device using a new pairing code |
| `E-511` | Firmware update failed | Return the device to the cradle; the update retries automatically |

## Offline mode

If the device loses connectivity it continues to operate and queues up to **2,000
scans** locally. Queued scans sync automatically on reconnection. If the queue reaches
2,000, the device stops accepting scans and displays `E-207` until connectivity is
restored.

## Warranty

The SX-400 carries a **24-month warranty** covering manufacturing defects. Physical
damage, liquid ingress beyond the IP65 rating, and use of non-Meridian batteries are
not covered. Advance-replacement service is available on the Enterprise support plan.
