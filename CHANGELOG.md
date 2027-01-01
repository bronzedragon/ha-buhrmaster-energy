## v0.3.3

- Suggest display precision of three decimal places for USD/gal and five for USD/kWh and USD/ft³. Keep native price values, entity IDs, stored delivery estimates, and calculations unchanged.

## v0.3.2

- Add an optional per-account effective fuel tax percentage, with automatic options reload, estimated pretax rates and preserved gross charge/rate attributes. Leave unset for backward-compatible gross pricing; never adjust verified fuel-only transactions.

- Add administrator-only `reconcile_delivery` action for a missing latest-delivery estimate, using historical signed portal balances explicitly confirmed by the user.
- Refresh and validate the account and exact latest delivery date/volume before writing; reject inconsistent billing, nonpositive deltas, mismatched dates, existing conflicting estimates, pending deliveries, and unconfirmed input.
- Persist the reconciled estimate with `user_confirmed_portal_balances` provenance, no invented observation timestamps, and no provider transaction creation. Preserve automatic inference for future deliveries and old automatic storage format compatibility.
- Add coverage for action registration, live snapshot checks, idempotence, persistence, and continued automatic inference.

## v0.3.1

- Restore the missing delivery-price tracker and private inference store, fixing the v0.3.0 setup ImportError and entry-removal path.
- Exercise the real coordinator and storage modules in regression tests, mocking only Home Assistant storage and framework APIs; verify persisted observations across coordinator reconstruction and both stores' removal.
- Preserve v0.3.0 entity IDs, verified history and pricing behavior.

## v0.3.0

- Recognize the verified Transaction History empty-state card and its explicit past-year scope; reject unverified populated or changed layouts.
- Verify the account number within the optional-page card against the corroborated authenticated selector before accepting the response.
- Parse the verified Billing / Payment Information fields, including signed credit values and explicitly reported Total A/R Due.
- Add Amount Due (nonnegative; derived from the billing page, not from the account summary or payment forms) and billing metadata, without changing existing entity IDs.
- Infer the latest gross purchase cost from a positive signed balance change and a newly dated delivery with positive volume, matching fuel, and unchanged known payment information. Persist the comparison baseline and latest estimate separately from verified records.
- Allow up to 48 hours between observations and up to 48 hours for delayed balance posting after a new delivery is observed; invalidate ambiguous changes, missing baselines and overlapping deliveries.
- Use the existing last-purchase price entities for explicitly labeled inferred gross costs when verified current pricing is unavailable. No tax rate or fuel-only subtotal is assumed; a verified transaction price takes precedence.
- No historical backfill on first install, payment actions, fabricated ledger transactions, or historical consumption statistics.

## v0.2.5

- Distinguish a temporarily unverifiable live identity from a confirmed different service account/location.
- Keep polling after missing stable identity evidence without accepting unverified data, modifying account bindings, or touching history.
- Keep reauthentication for verified mismatches and include privacy-safe reason codes in refresh errors.
- Report unsupported portal identity evidence separately from a wrong service account during reauthentication.

## v0.2.4

- Separate stable account/location verification from the mutable portal selector, preserving config entry and entity identifiers.
- Bind legacy entries automatically only on exact legacy identity matches; otherwise require original-selector proof during reauthentication plus matching live account/location.
- Keep optional-page checks tied to the current authenticated selector; never store the original-selector proof.
- Add stable identity migration regression coverage. Unrecognized selector formats remain conservative.

## v0.2.3

- Classify saved account identity failures without logging account identifiers or credentials.
- Request reauthentication instead of repeatedly retrying an account identity mismatch. Reauthentication must still match the original account.
- Never silently rebind an existing entry or its transaction archive to a different account.

## v0.2.2

- Fix Home Assistant managed aiohttp session cleanup: detach instead of close on failed setup, successful unload, and credential validation completion (including reauthentication).
- Preserve isolated portal cookies and Home Assistant's shared connector.
- Add standalone lifecycle regression tests for successful and failed setup/unload cleanup.

## v0.2.1

- Add three last-purchase price sensors (USD/gal, HHV USD/kWh, propane vapor USD/ft³), with the vapor sensor disabled by default.
- Require an explicit fuel-only subtotal, USD currency, matching fuel and positive gallons; never derive prices from generic ledger amounts.
- Select the latest dated matching delivery conservatively; suppress prices on unverified history, ambiguous dates or missing charge details.
- Preserve archive compatibility, add optional blend metadata, recognize canonical fuel identifiers and add regression tests.
- Actual portal price population remains blocked on verified populated records; no synthetic prices or consumption statistics.

## v0.2.0

- Add failure-isolated optional transaction and billing page retrieval after core polling.
- Add two diagnostic status sensors; recognize provisional explicit empty messages without interpreting unknown pages as zero.
- Add normalized transaction models and versioned per-entry archival/upsert groundwork; never erase history from empty responses.
- Defer populated transaction and billing amount parsing pending authenticated representative layouts.
- Keep all existing IDs, conversion behavior and read-only account access.

## v0.1.6

- Add Decimal-based volume, HHV/LHV energy and future unit-price conversion helpers.
- Match Tank Utility NG and NYSERDA accounting constants; document approximate vapor convention and external reference sources.
- Add estimated reference factors and converted delivery quantities as attributes, not consumption sensors.
- Require explicit Bioheat blend percentage, reject invalid values and preserve missing values.
- Add conversion regression tests; no new entities or portal requests.

## v0.1.5

- Add a fuel classification registry and metadata attributes to Fuel Type without adding entities.
- Preserve hyphenated fuel names when splitting the depot, including on-road and off-road diesel.
- Keep unknown products visible; defer energy conversions, pricing and Bioheat blend calculations.
- Add synthetic classification and parser regression tests.

## v0.1.4

- Split the portal fuel label at the first hyphen into Fuel Type and Fuel Depot sensors.
- Preserve the existing Fuel Type entity unique ID; enable the new Fuel Depot sensor by default.
- Handle absent depot information as unknown and test whitespace and hyphenated depot names.

## v0.1.3

- Correct manifest ordering and add energy/cloud discovery metadata.
- Allow Beautiful Soup versions starting at 4.14.3 to avoid conflicts with Home Assistant's dependency constraints; exercise 4.14.3 and 4.15.0 in CI.

- Prepare initial repository-backed prerelease and validation workflows.
- Explicitly document that transaction history is optional and is not polled in this version.
- Preserve approved branding, entity identifiers and account logic.
- Live authentication, HA runtime and hosted CI still require verification.

## v0.1.2

- Add approved connected-home flame branding in 256 × 256 and 512 × 512 PNG formats.
- Preserve existing authentication and entity behavior.
- Local brand images are supported by Home Assistant 2026.3 and newer.

# Changelog

## 0.1.1 (preview)
- Verify the portal login contract against the captured logged-out form before submitting credentials.
- Detect HTTP 200 login pages returned at authenticated URLs and refresh the session once.
- Keep v0.1.0 entity keys and credit accounting unchanged.
- Add seven authentication regression tests (27 standalone tests total).
- Live login and Home Assistant runtime are still unverified.
- Transaction history, billing, and price sensors remain deferred until the relevant page layouts are captured.
