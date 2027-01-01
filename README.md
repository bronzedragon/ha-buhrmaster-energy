# Buhrmaster Energy (v0.3.2 preview)

Unofficial read-only Home Assistant integration for Buhrmaster Energy Group. Not affiliated with the provider. The account and delivery parsers were checked against captured portal responses. The core integration has been exercised on a live Home Assistant instance; new optional-page parsing still requires runtime acceptance.

## Installation
For HACS, add `https://github.com/bronzedragon/ha-buhrmaster-energy` as a custom repository of category Integration, then install once the repository has the complete release.

Copy `custom_components/buhrmaster_energy` into your Home Assistant `/config/custom_components/` directory. Restart Home Assistant. In Settings → Devices & services → Add integration, select Buhrmaster Energy. Enter credentials locally in Home Assistant. Do not share credentials or raw HAR files. Home Assistant config entries store credentials locally; protect backups and access to `/config`.

Single service account only. A six-hour cloud polling interval. The client discovers a single same-origin login form and verifies the captured fields (`xusername`, `xpassword`, `loginSubmit=Log in`, `action=loginuser`) before submission. Unsupported forms, challenges and unexpected redirects fail closed. The logged-out HAR verifies the form, not live login success. Login forms returned with HTTP 200 at account URLs are treated as session expiry. No payment, ordering or account changes are implemented. No automatic login retry loop within a single refresh. Diagnostics omit all account data. Account identity uses a separately stored service account/location fingerprint corroborated by the selector label on both core pages. The original config entry unique ID remains unchanged for entity and device registry compatibility. Existing entries bind the stable fingerprint automatically only when the original selector hash matches. If a legacy selector changes before binding, reauthentication can accept an optional original selector from the user's own private historical capture: its exact SHA256 must match the saved unique ID, and its account/location must match the current authenticated pages. The raw original selector is never persisted or logged. A different account/location or unverified live format is rejected; no archive is reassigned. A missing or unrecognizable live stable fingerprint is a retryable polling failure for a bound account, rather than a confirmed credential mismatch. A verified different service account/location still requires reauthentication. Refresh errors include non-sensitive reason codes. Each account and validation attempt uses a separate cookie session with Home Assistant's managed connector. Sessions created with manual cleanup are detached on setup failure, successful unload and config-flow completion, never closed directly.

## Entities
Account balance, balance date, credit balance, outstanding balance, amount due (reported by the optional billing page), account status, last payment amount/date, tank capacity (disabled by default), fuel type, fuel depot, delivery type, last delivery date/volume, account in credit, automatic delivery, budget billing. The portal's combined fuel type and depot label (e.g. `Propane - Saratoga`) is split into separate sensors, preserving known hyphenated fuel names such as On-Road Diesel. Unknown fuel names remain visible. If no depot is supplied, Fuel Depot is unknown. Negative balance indicates customer credit. Unknown enrollment or delivery method remains unknown; outstanding balance is not amount due. Delivery volume is a purchase, not energy consumption, and no cumulative energy statistics are created in this preview.

## Fuel classification

Fuel Type retains the provider's spelling and includes attributes `fuel_identifier`, `fuel_category`, `energy_conversion_units`, and `requires_blend_information`. Recognized products include propane, premium heating oil, Bioheat, kerosene, on-road diesel, off-road diesel, generic diesel, gasoline and Fuel Ox. Fuel Ox is an additive; unknown products and additives have no energy conversion eligibility. Bioheat requires blend information. The unit list describes conversion eligibility, not standalone price or energy sensors. Inferred purchase costs are estimates, not verified transaction records. Only the propane account layout has been verified; other labels are synthetic test cases.

## Fuel conversions

The default thermal basis is higher heating value (HHV); lower heating value (LHV) is also available as an estimate. Fuel Type exposes factors and source links. Last Delivery Volume exposes derived liters, HHV/LHV kWh and propane vapor ft³ as attributes; these are purchased quantities, never consumption or cumulative statistics. No new entities are created.

Compatibility defaults: 26.8 kWh/gal propane and 35.97 vapor ft³/gal match [Tank Utility NG](https://github.com/bronzedragon/home-assistant-tank-utility-ng/blob/main/custom_components/tank_utility_ng/const.py); 35.97 ft³/gal, 40.7 kWh/gal heating oil and 39.56 kWh/gal kerosene match [NYSERDA Heating Fuels](https://github.com/bronzedragon/ha-nyserda-heating-fuels/blob/main/custom_components/nyserda_heating_fuels/sensor.py). The legacy vapor factor has no documented temperature/pressure reference; it is an approximate accounting convention, not a standard-condition gas measurement. US gallon = 3.785411784 L.

Other factors use [DOE AFDC fuel properties](https://afdc.energy.gov/fuels/properties) and [ORNL Transportation Energy Data Book edition 38, Table B.4](https://info.ornl.gov/sites/publications/Files/Pub132663.pdf). The LHV factors for heating oil and kerosene are representative distillate and kerosene-type jet fuel proxies; gasoline uses the midpoint of the AFDC gasoline/E10 range. All heating values are estimates, not supplier-certified composition or useful heat output. Bioheat conversion requires an explicitly supplied biodiesel volume percentage (0–100); the portal does not report a blend, so its energy attributes stay unknown. Unknown fuels and additives have no energy factors. Last-purchase unit-price sensors use the same conversion helpers for verified fuel rates or explicitly labeled gross balance-delta estimates.

## Development
Run `python -m pip install aiohttp beautifulsoup4==4.14.3 pytest` then `python -m pytest -q`. Synthetic fixtures only. CI workflows for HACS (branding ignored for now), Hassfest and unit tests are included and run on GitHub. Minimum Home Assistant version is provisional pending runtime verification.

## Optional transaction history and billing

After a successful core refresh, the client attempts read-only GET requests for the transaction history and billing/payments pages. These are nonessential: optional HTTP, authentication, account identity or layout failures do not invalidate core account and delivery data. No additional login is attempted for optional pages. Configuration validation still uses only the core pages.

Two diagnostic sensors report Transaction History Status and Billing Status. The verified Transaction History card explicitly reports “No transactions were found within the past year.” The parser accepts this specific scoped empty layout and exposes `empty`, `visible_transaction_count: 0` and `reported_period: past_year`. It does not infer all-time transaction count or zero actual purchases from this message. The captured billing page contains Current Balance, Total A/R Due, Last Payment Date and Last Payment Amount. The parser accepts the observed credit notation and explicit dollar amounts, requires consistent account selection and validates the fields. Billing Status becomes `available` when these fields are verified. Amount Due is the nonnegative amount from Total A/R Due; the signed reported value (negative for credit), reported current balance and last payment fields are exposed as attributes on Amount Due and Billing Status. This value is not inferred from outstanding balance. Missing or unknown billing fields remain unverified; the core account data is unaffected. No payment buttons or forms are submitted, and no invoice line items have been captured. A real delivery may appear in the delivery summary even when transaction history reports no transactions. Unknown or populated unverified history remains `unverified`.

The versioned per-config-entry local archive supports stable provider transaction IDs, signed Decimal amounts, dates, classification, deduplication and correction upserts. Empty pages do not erase previously stored records. No real populated transaction records are imported until their layout and stable identifiers are verified. The archive is removed with its config entry; raw HTML, credentials, payment information and account-specific captures are not stored in the archive. No historical statistics are generated.

## Last-purchase pricing and balance-change inference

Three existing sensors expose USD/gal, USD/kWh (HHV) and USD/ft³ (propane vapor only; disabled by default). A verified transaction price remains a fuel-only subtotal divided by matching positive gallons (net of fuel discounts, excluding taxes and non-fuel fees, in USD). Unknown fuel or ambiguous transaction matches are not used. The captured portal does not expose invoice line items or actual fuel prices. Price sensors suggest display precision of 3 decimal places for USD/gal and 5 for USD/kWh and USD/ft³. This affects frontend display only; native values and calculations retain full precision. Existing user-selected entity display precision may override these defaults.

When verified current pricing is unavailable, the integration can estimate **gross purchase cost** from consecutive authenticated core snapshots:

```
inferred charge = current signed account balance - previous signed account balance
inferred gross USD/gal = inferred charge / newly reported delivery gallons
```

A valid comparison requires a newly advanced delivery date, positive gallons, matching fuel, unchanged known last-payment date and amount, a positive balance increase, and an account balance date not earlier than the delivery date. The tracker records the latest baseline after successful identity validation. A persistent, private per-entry store retains the baseline and latest estimate across restarts; removal of the config entry removes this state. It does not store raw portal pages, cookies or credentials. The comparison rejects gaps over 48 hours between observations and can wait up to 48 hours after a newly reported delivery for a balance increase. A changed payment, overlapping delivery, same-date volume correction, negative delta, mismatched optional account or inconsistent verified billing summary prevents inference. An initial refresh only creates a baseline. It cannot recover the pre-delivery balance retroactively; no historical records are fabricated.

The heuristic cannot detect every unrelated fee, credit, correction or multiple deliveries between observations. A gross estimate may include tax, other charges or adjustments; no tax rate is assumed by default. Gross inferred prices are identified by `pricing_status: inferred_balance_change`, `price_basis: inferred_gross_account_balance_change`, `price_inferred: true`, `inferred_charge`, `inferred_volume_gal`, `delivery_on` and `inference_status` attributes. A verified current transaction rate takes precedence and retains its fuel-only basis; ambiguous populated records do not get silently replaced with an estimate. Bioheat still needs an explicit blend for energy conversion; non-propane vapor rates remain unknown. Rates have no state class and represent historical purchase costs, not current market prices or inventory-weighted consumption costs. Do not treat them as measured consumption or authoritative invoices.

### Optional local fuel tax rate

Under **Settings → Devices & services → Buhrmaster Energy → Configure**, enter the effective fuel sales tax percentage (e.g. `4` for 4%). Leave the field blank to show gross estimates, or enter `0` for an explicitly tax-free delivery. The integration reloads when saved.

When configured, estimated pretax charge = gross inferred charge / (1 + tax rate / 100). The price sensors divide that estimated pretax charge by gallons and use the same pretax rate for the energy and vapor conversions. The original signed balance delta remains intact in local storage and the `inferred_charge` attribute. Additional attributes expose `tax_rate_percent`, `estimated_pretax_charge`, and `gross_price_per_gal`, `gross_price_per_kwh`, and `gross_price_per_ft3` as applicable. The adjusted price has `price_basis: estimated_pretax_from_gross_and_configured_tax` and is still inferred.

This is a user-supplied **effective rate on the fuel**, not necessarily the general local sales-tax rate. Separate fees, discounts, tax exemptions or differences in historical tax rates may make the estimated pretax price inaccurate. Changing the setting recalculates the currently retained gross estimate (including a manually reconciled delivery) but neither modifies its stored amount nor rewrites past Home Assistant recorder history. Verified fuel-only prices are never tax-adjusted.

### One-time reconciliation of the latest delivery

If the integration was installed after the latest delivery, open **Developer tools → Actions → Buhrmaster Energy: Reconcile last delivery cost**. Select your config entry, enter the exact latest delivery date and gallons, the signed portal balances before and after that delivery, and the after-balance date as reported by the portal. Confirm the balance difference is attributable to the delivery alone (no intervening payments, fees or other adjustments). The example below is synthetic; replace every field with your own observed values:

```yaml
action: buhrmaster_energy.reconcile_delivery
data:
  config_entry_id: YOUR_CONFIG_ENTRY_ID
  delivery_date: "2025-02-02"
  volume_gal: "35"
  balance_before: "-250.00"
  balance_after: "-110.00"
  balance_after_date: "2025-02-05"
  confirmed: true
```

The admin-only action refreshes account data, verifies date and quantity against the latest authenticated delivery, and requires the after-balance date to be no later than the current portal balance date. If the current balance is reported for the same date, it must match the supplied after-balance. An earlier historical after-balance may be entered when a later payment changed the current balance; the user's confirmation is required because the portal does not expose the historical ledger. Conflicting or verified current estimates are not overwritten. A successful reconciliation is persisted with `inference_source: user_confirmed_portal_balances` and updates the existing price sensors. Repeating an identical reconciliation is safe. No new account data is submitted to the utility; the action affects only the local inferred-cost store. It does not automatically rewrite past recorder data or historical statistics. Future deliveries continue to use the automatic balance-change tracker.

Next: validate inference against additional actual deliveries and consider verified invoice imports. No raw captures or account-specific identifiers are included.

## Branding

The approved community integration icon ships in `custom_components/buhrmaster_energy/brand/` for Home Assistant 2026.3 and newer. This project is not an official Home Assistant or Buhrmaster product.

![Buhrmaster Energy icon](custom_components/buhrmaster_energy/brand/icon.png)
