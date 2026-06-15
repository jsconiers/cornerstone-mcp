# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com).

## [Unreleased] - 2026-06-15

### Added
- **ATTOM Data provider** (`providers/attom.py`): property records, sale AVM, multi-year
  tax history, ownership, sale/price history, and pre-foreclosure signals. Capabilities:
  `valuation`, `tax`, `ownership`, `price_history`, `details`. ATTOM has no listings feed,
  so search/rentals/market raise a clear NotSupported and the hybrid layer pairs it with a
  listings provider.
- **Hybrid data/enrichment backend**: new `REALESTATE_DATA_PROVIDER` (`auto`|`attom`|`rentcast`,
  default `auto`) selects the record backend independently of `REALESTATE_PROVIDER`. With
  `ATTOM_API_KEY` set, valuation/tax/ownership/price-history/details tools resolve through
  ATTOM first and fall back to the listings provider on empty/unsupported - wired via
  `get_data_provider()` and a hardened `record_call()` helper. `ServerContext` gains a
  `data_provider`. ATTOM is also selectable standalone (`REALESTATE_PROVIDER=attom`).
- **12 investment/tax calculators** (`tools/calculator_tools.py`): irr_analysis, npv_analysis,
  cash_on_cash_return, cap_rate, sensitivity_analysis, monte_carlo_simulation,
  depreciation_schedule, tax_benefits, capital_gains_tax, refinance_breakeven,
  str_revenue_estimate, exchange_1031.
- **14 deal-structuring calculators** (`tools/deal_tools.py`): house_hack_analysis,
  syndication_analysis, portfolio_growth_projection, mortgage_qualification, debt_to_income,
  compare_loans, construction_loan_analysis, subject_to_analysis, seller_financing_analysis,
  hard_money_analysis, joint_venture_analysis, property_management_compare, breakeven_occupancy,
  deal_pipeline.
- **8 external-data tools** (`tools/external_tools.py`): mortgage_rate_trends (FRED),
  walk_transit_score (Walk Score), census_demographics (Census ACS), broadband_lookup (FCC),
  flood_zone (FEMA, graceful MSC-link fallback), multi_stop_commute (Google Distance Matrix),
  pre_foreclosure_signals (ATTOM), blended_valuation (RentCast + ATTOM). Each degrades
  gracefully when its key is missing - no fabricated data.
- New env vars: `ATTOM_API_KEY`, `REALESTATE_DATA_PROVIDER`, `FRED_API_KEY`, `CENSUS_API_KEY`,
  `WALKSCORE_API_KEY`, `FBI_API_KEY` (reserved). Added `.env.example` and `LICENSE` (MIT).
- **12 marketing/media/export tools** (`tools/marketing_tools.py`): listing_flyer, social_media_post,
  landing_page, comp_grid, qr_code (offline SVG via segno), email_campaign, export_report (CSV/Markdown),
  staging_suggestions, floor_plan (schematic SVG), virtual_tour, map_image, community_rating. Media tools
  pass provided photo/URL data through and never fabricate it.
- **`doctor` self-test tool** (`tools/diagnostics_tools.py`): probes every configured provider/key
  (RentCast, ATTOM, Google, FRED, Census, Walk Score) and reports a health summary.
- **Packaging**: `pyproject.toml` (console script `realestate-mcp`, installable via pipx/uvx), root
  `__main__.py`, `Dockerfile`, and a GitHub Actions CI workflow (pytest on Python 3.10-3.12). Added
  `segno` to runtime dependencies.
- **9 alternative-acquisition tools** (`tools/acquisition_tools.py`): assumption_analysis, assumability_check,
  assumption_breakeven, absentee_owner_check (ATTOM), equity_position_estimate (ATTOM), distressed_deal_analyzer,
  redemption_period_reference, gov_reo_links, fsbo_search_links. Pure calculators plus two ATTOM-backed lead
  tools; REO/FSBO discovery returns authoritative search links (no licensed feed exists), and the reference
  tools are general guidance, not legal advice.
- **2 diligence tools** (`tools/diligence_tools.py`): crime_safety (FBI Crime Data Explorer resources
  plus a best-effort live state estimate when FBI_API_KEY is set) and detect_hoa (reads the HOA fee on
  the listing record; reports "not reported" rather than guessing).
- **current_mortgage_rates upgraded to live FRED**: returns live Freddie Mac PMMS 30/15-yr averages (and
  an estimated 5/1 ARM) when FRED_API_KEY is set, falling back to the documented default otherwise.
- **15 pre-release tools** across 6 new modules:
  - finance_extra (5): amortization_schedule, rate_buydown_analysis, cash_out_refinance, refi_vs_sell, insurance_estimate
  - tax_extra (3): property_tax_estimate, cost_segregation_estimate, schedule_e_summary
  - transaction (2): compare_offers, transaction_timeline
  - reference (2): str_regulation_check, landlord_tenant_reference
  - hazard (2): fema_nri_risk (FEMA National Risk Index, 18 hazards), air_quality (EPA AirNow)
  - meta (1): catalog (in-server tool discovery)
- New optional key AIRNOW_API_KEY (air_quality degrades gracefully without it).
- Tool count: **83 -> 156** across 31 tool modules.
- **Renamed the project to Cornerstone** (`cornerstone-mcp`): package name, console script, FastMCP
  server identity, and HTTP User-Agent updated; README, Dockerfile, and .env.example rebranded. The
  on-disk folder, the `realestate://` resource scheme, and the `REALESTATE_*` environment-variable
  prefix are unchanged for backward compatibility.

### Fixed
- `record_call()` no longer crashes when the ATTOM backend returns empty and the listings
  fallback raises (e.g. a 404 on an address-as-id lookup); the empty result degrades to a
  friendly "no data" message instead of leaking an HTTP error.
- ATTOM `_get` treats both 400 and 404 as "no record" (empty), matching ATTOM's inconsistent
  no-result status codes across endpoints.

### Notes
- All 165 existing tests remain green (record routing is a no-op under the `mock` provider).
- Real keys live only in `.env` (git-ignored); `.env.example` documents every variable.

## [Unreleased] — 2026-06-14

### Added
- RentCast adapter now implements `tax_history`, `ownership`, and
  `price_history` against RentCast property records (`/properties`), so the
  `property_tax_history`, `ownership_history`, and `get_price_history` tools
  return live data on the RentCast provider instead of "not supported". The
  provider's advertised capabilities now include `tax`, `ownership`, and
  `price_history`. Fields are mapped defensively and degrade gracefully when a
  given property record omits assessments or owner data.
- `.env` auto-loading: `config.py` loads a local `.env` via `python-dotenv`,
  resolved relative to the module (works regardless of the process working
  directory — important under MCP hosts like Claude Desktop). Credentials are
  now maintained in one place (`.env`); explicit environment variables still
  override the file. Added `python-dotenv` to `requirements.txt`.
- This `CHANGELOG.md`, linked from the README.

### Fixed
- RentCast city searches now accept "City, ST" (e.g. "Smyrna, GA"): the location
  is split into RentCast's separate `city` and `state` params instead of being
  sent whole (which returned zero results). ZIP and bare-city queries still work.

### Notes
- `.env` is git-ignored. Copy `.env.example` to `.env` and add your keys.
- RentCast area queries accept a ZIP, a "City, ST" pair, or a bare city name.
