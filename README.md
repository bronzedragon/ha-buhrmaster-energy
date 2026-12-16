# Buhrmaster Energy (v0.2.4 preview)

Unofficial read-only Home Assistant integration for Buhrmaster Energy Group. Not affiliated with the provider. The account and delivery parsers were checked against captured portal responses; live authentication and Home Assistant runtime are not yet verified.

## Installation
For HACS, add `https://github.com/bronzedragon/ha-buhrmaster-energy` as a custom repository of category Integration, then install once the repository has the complete release.

Copy `custom_components/buhrmaster_energy` into your Home Assistant `/config/custom_components/` directory. Restart Home Assistant. In Settings → Devices & services → Add integration, select Buhrmaster Energy. Enter credentials locally in Home Assistant. Do not share credentials or raw HAR files. Home Assistant config entries store credentials locally; protect backups and access to `/config`.

Single service account only. A six-hour cloud polling interval. The client discovers a single same-origin login form and verifies the captured fields (`xusername`, `xpassword`, `loginSubmit=Log in`, `action=loginuser`) before submission. Unsupported forms, challenges and unexpected redirects fail closed. The logged-out HAR verifies the form, not live login success. Login forms returned with HTTP 200 at account URLs are treated as session expiry. No payment, ordering or account changes are implemented. No automatic login retry loop within a single refresh. Diagnostics omit all account data. Account identity uses a separately stored service account/location fingerprint corroborated by the selector label on both core pages. The original config entry unique ID remains unchanged for entity and device registry compatibility. Existing entries bind the stable fingerprint automatically only when the original selector hash matches. If a legacy selector changes before binding, reauthentication can accept an optional original selector from the user's own private historical capture: its exact SHA256 must match the saved unique ID, and its account/location must match the current authenticated pages. The raw original selector is never persisted or logged. A different account/location or unverified live format is rejected; no archive is reassigned. Each account and validation attempt uses a separate cookie session with Home Assistant's managed connector. Sessions created with manual cleanup are detached on setup failure, successful unload and config-flow completion, never closed directly.

## Entities
Account balance, balance date, credit balance, outstanding balance, account status, last payment amount/date, tank capacity (disabled by default), fuel type, fuel depot, delivery type, last delivery date/volume, account in credit, automatic delivery, budget billing. The portal's combined fuel type and depot label (e.g. `Propane - Saratoga`) is split into separate sensors, preserving known hyphenated fuel names such as On-Road Diesel. Unknown fuel names remain visible. If no depot is supplied, Fuel Depot is unknown. Negative balance indicates customer credit. Unknown enrollment or delivery method remains unknown; outstanding balance is not amount due. Delivery volume is a purchase, not energy consumption, and no cumulative energy statistics are created in this preview.

## Fuel classification

Fuel Type retains the provider's spelling and includes attributes `fuel_identifier`, `fuel_category`, `energy_conversion_units`, and `requires_blend_information`. Recognized products include propane, premium heating oil, Bioheat, kerosene, on-road diesel, off-road diesel, generic diesel, gasoline and Fuel Ox. Fuel Ox is an additive; unknown products and additives have no energy conversion eligibility. Bioheat requires blend information. The unit list describes conversion eligibility, not standalone price or energy sensors. No purchase prices or transactions are invented. Only the propane account layout has been verified; other labels are synthetic test cases.

## Fuel conversions

The default thermal basis is higher heating value (HHV); lower heating value (LHV) is also available as an estimate. Fuel Type exposes factors and source links. Last Delivery Volume exposes derived liters, HHV/LHV kWh and propane vapor ft³ as attributes; these are purchased quantities, never consumption or cumulative statistics. No new entities are created.

Compatibility defaults: 26.8 kWh/gal propane and 35.97 vapor ft³/gal match [Tank Utility NG](https://github.com/bronzedragon/home-assistant-tank-utility-ng/blob/main/custom_components/tank_utility_ng/const.py); 35.97 ft³/gal, 40.7 kWh/gal heating oil and 39.56 kWh/gal kerosene match [NYSERDA Heating Fuels](https://github.com/bronzedragon/ha-nyserda-heating-fuels/blob/main/custom_components/nyserda_heating_fuels/sensor.py). The legacy vapor factor has no documented temperature/pressure reference; it is an approximate accounting convention, not a standard-condition gas measurement. US gallon = 3.785411784 L.

Other factors use [DOE AFDC fuel properties](https://afdc.energy.gov/fuels/properties) and [ORNL Transportation Energy Data Book edition 38, Table B.4](https://info.ornl.gov/sites/publications/Files/Pub132663.pdf). The LHV factors for heating oil and kerosene are representative distillate and kerosene-type jet fuel proxies; gasoline uses the midpoint of the AFDC gasoline/E10 range. All heating values are estimates, not supplier-certified composition or useful heat output. Bioheat conversion requires an explicitly supplied biodiesel volume percentage (0–100); the portal does not report a blend, so its energy attributes stay unknown. Unknown fuels and additives have no energy factors. Last-purchase unit-price sensors use the same conversion helpers when verified fuel charge and volume data become available.

## Development
Run `python -m pip install aiohttp beautifulsoup4==4.14.3 pytest` then `python -m pytest -q`. Synthetic fixtures only. CI workflows for HACS (branding ignored for now), Hassfest and unit tests are included and run on GitHub. Minimum Home Assistant version is provisional pending runtime verification.

## Optional transaction history and billing

After a successful core refresh, the client attempts read-only GET requests for the transaction history and billing/payments pages. These are nonessential: optional HTTP, authentication, account identity or layout failures do not invalidate core account and delivery data. No additional login is attempted for optional pages. Configuration validation still uses only the core pages.

Two diagnostic sensors report Transaction History Status and Billing Status. An explicit empty-result message in the expected transaction history page can produce `empty` and `visible_transaction_count: 0`. Empty messages are provisional synthetic patterns, not confirmed portal markup. The count describes only the displayed result, not all-time transactions. Missing or unknown markup, populated unverified tables and billing layouts report `unverified`, with unknown count. A successful billing GET does not establish any billing amounts. An account without transactions remains supported.

The versioned per-config-entry local archive supports stable provider transaction IDs, signed Decimal amounts, dates, classification, deduplication and correction upserts. Empty pages do not erase previously stored records. No real populated transaction records are imported until their layout and stable identifiers are verified. The archive is removed with its config entry; raw HTML, credentials, payment information and account-specific captures are not stored in the archive. No historical statistics are generated.

## Actual last-purchase pricing

Three new sensors expose the last verified purchase rate in USD/gal, USD/kWh (HHV) and USD/ft³ (propane vapor only; disabled by default). They are historical purchase rates, not current market prices or inventory-weighted consumption costs. The fuel-only subtotal must be explicitly verified (net of fuel discounts, excluding taxes and non-fuel fees), denominated in USD and matched to positive liquid gallons on the same delivery record. Generic transaction amounts, payments, balances and regional rates never substitute for the fuel subtotal. The newest dated matching delivery is selected; multiple matching deliveries on the latest date are ambiguous, so no rate is published. A newer unpriced delivery does not fall back to an older price. Unknown products and additives are excluded; Bioheat can expose USD/gal without a blend but requires a verified blend for USD/kWh. Non-propane vapor rates remain unknown. The energy and vapor conversions are estimates even when the original price is verified.

The sensors have no state class; attributes identify posting date, fuel, rate basis and pricing status. A currently unverified or failed history refresh suppresses the rates, not the core sensors. An explicitly empty history may retain previously verified historical archive records; it never fabricates zero prices. Older archived records load without the new optional fields. No populated portal transaction mapping is implemented yet, so actual prices will remain unknown until a representative authenticated record verifies fuel-only subtotal, currency, quantity and stable ID. Keep the existing regional pricing source in the Energy dashboard until verified purchase data and a consumption-cost policy are available.

Next: verify sanitized authenticated transaction and billing markup, then implement provider-specific field mapping. No raw captures or account-specific identifiers are included.

## Branding

The approved community integration icon ships in `custom_components/buhrmaster_energy/brand/` for Home Assistant 2026.3 and newer. This project is not an official Home Assistant or Buhrmaster product.

![Buhrmaster Energy icon](custom_components/buhrmaster_energy/brand/icon.png)
