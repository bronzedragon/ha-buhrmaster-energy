# Buhrmaster Energy (v0.1.4 preview)

Unofficial read-only Home Assistant integration for Buhrmaster Energy Group. Not affiliated with the provider. The account and delivery parsers were checked against captured portal responses; live authentication and Home Assistant runtime are not yet verified.

## Installation
For HACS, add `https://github.com/bronzedragon/ha-buhrmaster-energy` as a custom repository of category Integration, then install once the repository has the complete release.

Copy `custom_components/buhrmaster_energy` into your Home Assistant `/config/custom_components/` directory. Restart Home Assistant. In Settings → Devices & services → Add integration, select Buhrmaster Energy. Enter credentials locally in Home Assistant. Do not share credentials or raw HAR files. Home Assistant config entries store credentials locally; protect backups and access to `/config`.

Single service account only. A six-hour cloud polling interval. The client discovers a single same-origin login form and verifies the captured fields (`xusername`, `xpassword`, `loginSubmit=Log in`, `action=loginuser`) before submission. Unsupported forms, challenges and unexpected redirects fail closed. The logged-out HAR verifies the form, not live login success. Login forms returned with HTTP 200 at account URLs are treated as session expiry. No payment, ordering or account changes are implemented. No automatic login retry loop within a single refresh. Diagnostics omit all account data.

## Entities
Account balance, balance date, credit balance, outstanding balance, account status, last payment amount/date, tank capacity (disabled by default), fuel type, fuel depot, delivery type, last delivery date/volume, account in credit, automatic delivery, budget billing. The portal's combined fuel type and depot label (e.g. `Propane - Saratoga`) is split at the first hyphen into separate sensors. If no depot is supplied, Fuel Depot is unknown. Negative balance indicates customer credit. Unknown enrollment or delivery method remains unknown; outstanding balance is not amount due. Delivery volume is a purchase, not energy consumption, and no cumulative energy statistics are created in this preview.

## Development
Run `python -m pip install aiohttp beautifulsoup4==4.14.3 pytest` then `python -m pytest -q`. Synthetic fixtures only. CI workflows for HACS (branding ignored for now), Hassfest and unit tests are included but not yet run on GitHub. Minimum Home Assistant version is provisional pending runtime verification.

Transaction history is optional and is not fetched in this release; accounts without history are supported by the core polling path. Actual fuel pricing and history sensors are deferred until representative sanitized records become available. Next: validate live login and add optional history parsing. No raw captures or account-specific identifiers are included.

## Branding

The approved community integration icon ships in `custom_components/buhrmaster_energy/brand/` for Home Assistant 2026.3 and newer. This project is not an official Home Assistant or Buhrmaster product.

![Buhrmaster Energy icon](custom_components/buhrmaster_energy/brand/icon.png)
