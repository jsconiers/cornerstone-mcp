# Cornerstone - Tool Reference

Cornerstone exposes **156 tools** across 31 modules over the Model Context Protocol (STDIO).
Every tool is read-only or a pure calculation; the only writes are to your local saved-search file.
Live-data tools degrade gracefully to links or labels when an API key is absent.

Generated from the running server. To list tools live, call the `catalog` tool; to see which data
sources are configured, call `doctor`.

## Modules

- [`acquisition_tools`](#acquisition-tools) - 9 tools
- [`agent_tools`](#agent-tools) - 6 tools
- [`analytics_tools`](#analytics-tools) - 3 tools
- [`area_tools`](#area-tools) - 6 tools
- [`calculator_tools`](#calculator-tools) - 12 tools
- [`deal_tools`](#deal-tools) - 14 tools
- [`developer_tools`](#developer-tools) - 4 tools
- [`diagnostics_tools`](#diagnostics-tools) - 1 tools
- [`diligence_tools`](#diligence-tools) - 2 tools
- [`external_tools`](#external-tools) - 8 tools
- [`finance_extra_tools`](#finance-extra-tools) - 5 tools
- [`finance_tools`](#finance-tools) - 5 tools
- [`geo_tools`](#geo-tools) - 5 tools
- [`hazard_tools`](#hazard-tools) - 2 tools
- [`investor_tools`](#investor-tools) - 6 tools
- [`landlord_tools`](#landlord-tools) - 6 tools
- [`map_tools`](#map-tools) - 3 tools
- [`market_tools`](#market-tools) - 6 tools
- [`marketing_tools`](#marketing-tools) - 12 tools
- [`mcp_features`](#mcp-features) - 4 tools
- [`meta_tools`](#meta-tools) - 1 tools
- [`monitoring_tools`](#monitoring-tools) - 1 tools
- [`place_tools`](#place-tools) - 7 tools
- [`property_tools`](#property-tools) - 7 tools
- [`reference_tools`](#reference-tools) - 2 tools
- [`rental_tools`](#rental-tools) - 3 tools
- [`saved_search_tools`](#saved-search-tools) - 4 tools
- [`system_tools`](#system-tools) - 3 tools
- [`tax_extra_tools`](#tax-extra-tools) - 3 tools
- [`transaction_tools`](#transaction-tools) - 2 tools
- [`valuation_tools`](#valuation-tools) - 4 tools

---

<a id="acquisition-tools"></a>
## `acquisition_tools` (9 tools)

> Alternative-acquisition tools: assumptions, distressed/foreclosure, FSBO, REO.
> 
> Pure calculators plus two ATTOM-backed lead tools. Nothing here fabricates data:
> the data tools degrade gracefully when the backend lacks a record, and the
> foreclosure/FSBO/REO discovery tools return authoritative search links (no
> licensed FSBO/REO feed exists to query directly). Reference tools (assumability,
> redemption periods) are general guidance, not legal advice.

### `assumption_analysis`
Assume a low-rate loan and finance the equity gap: blended payment vs market.

Computes the payment on the assumed balance plus a second loan covering
(price - balance - down payment), the blended payment and weighted rate,
and the monthly/annual savings versus financing the whole purchase at
today's market rate. Returns JSON. Very relevant when market rates are high
and the seller has a sub-4 pct loan.

**Parameters:** `purchase_price*`: integer, `assumable_balance*`: integer, `assumable_rate_pct`: number, `assumable_remaining_years`: number, `market_rate_pct`: number, `down_payment`: integer, `gap_financing_rate_pct`: number/null, `gap_financing_years`: integer  *(\* = required)*

### `assumability_check`
Whether a loan type can be assumed, and the conditions (general guidance).

FHA/VA/USDA loans are generally assumable with lender qualification;
conventional loans almost never are (due-on-sale clause). Returns JSON with
the verdict, requirements, and caveats. Not legal/lending advice.

**Parameters:** `loan_type*`: string, `buyer_is_veteran`: boolean  *(\* = required)*

### `assumption_breakeven`
How long the rate savings take to recoup the assumption's upfront cost.

Break-even months = upfront cost / monthly savings. Returns JSON.

**Parameters:** `monthly_savings*`: number, `upfront_cost`: number  *(\* = required)*

### `absentee_owner_check`
Flag whether a property is owner-occupied or held by an absentee owner (ATTOM).

Absentee owners with long tenure are classic motivated-seller leads.
Returns JSON with occupancy, owner names, and years held. Degrades to a
clear 'unavailable' note when the data backend lacks the record.

**Parameters:** `address*`: string  *(\* = required)*

### `equity_position_estimate`
Estimate an owner's equity: current AVM minus an amortized original loan.

Pulls the current value (AVM) and the last sale price/date, assumes an
original LTV and rate, amortizes to today, and reports estimated equity, a
tenure figure, and a motivated-lead score. All estimate-based and clearly
flagged. Returns JSON.

**Parameters:** `address*`: string, `original_ltv_pct`: number, `assumed_rate_pct`: number  *(\* = required)*

### `distressed_deal_analyzer`
Maximum bid on a distressed/auction property after all the messy costs.

Backs out a max bid from ARV minus profit, repairs, back taxes, liens,
holding, and redemption/eviction, then removes the auction premium. Also
shows the classic 70-pct-rule number and recommends the more conservative
of the two. Returns JSON.

**Parameters:** `arv*`: integer, `repair_cost`: integer, `back_taxes`: integer, `liens`: integer, `holding_months`: integer, `monthly_holding_cost`: integer/null, `redemption_eviction_cost`: integer, `auction_premium_pct`: number, `target_profit_pct`: number, `max_arv_pct`: number  *(\* = required)*

### `redemption_period_reference`
Foreclosure process type and post-sale redemption period by state (guidance).

Returns whether the state is typically judicial or non-judicial and the
general statutory right-of-redemption after a mortgage foreclosure sale.
General guidance only - tax-sale redemption differs and rules change.

**Parameters:** `state*`: string  *(\* = required)*

### `gov_reo_links`
Authoritative search portals for government-owned (REO) and seized property.

Deterministic, keyless links to the official federal disposition sites.
No single API aggregates these, so this returns the portals to search.
Returns JSON.

**Parameters:** `state`: string/null  *(\* = required)*

### `fsbo_search_links`
For-Sale-By-Owner search links for an area (no licensed FSBO feed exists).

Builds deterministic search URLs for the major FSBO channels so you can
find unrepresented sellers. Returns JSON. (An Apify/scraper actor could
automate these but sits in a ToS gray area - not wired here.)

**Parameters:** `location*`: string  *(\* = required)*

<a id="agent-tools"></a>
## `agent_tools` (6 tools)

> Agent & broker tools: commission, seller net sheet, buyer cash-to-close,
> listing-price recommendation, days-to-sell estimate, and a programmatic CMA.

### `commission_calculator`
Break down a commission: gross, per-side, and the agent's net after the broker split.

Returns JSON with total commission, listing/buyer-side dollars, and the
agent's take-home after their split and any flat fee.

**Parameters:** `sale_price*`: integer, `total_commission_pct`: number, `listing_side_pct`: number, `agent_split_pct`: number, `transaction_fee`: integer  *(\* = required)*

### `seller_net_sheet`
Seller net proceeds at closing after commission, payoff, and costs.

Net = sale price - commission - loan payoff - concessions - closing costs -
Georgia transfer tax (~$1/$1,000). Returns JSON with the itemized deductions.

**Parameters:** `sale_price*`: integer, `loan_payoff`: integer, `commission_pct`: number, `seller_concessions`: integer, `other_closing_costs`: integer/null  *(\* = required)*

### `buyer_cash_to_close`
Estimate a buyer's total cash to close: down payment + closing - credits.

Returns JSON with down payment, estimated closing costs, credits, and the
net cash required at the table.

**Parameters:** `price*`: integer, `down_payment_pct`: number, `closing_cost_pct`: number, `earnest_money`: integer, `seller_credit`: integer  *(\* = required)*

### `listing_price_recommendation`
Recommend a list price from the AVM and current market direction.

Combines the sale AVM with the area's median sale price and YoY trend to
suggest a list price and a defensible range. Returns JSON with the inputs
and the recommendation.

**Parameters:** `address*`: string, `area`: string/null  *(\* = required)*

### `days_to_sell_estimate`
Estimate days-to-sell from the area's median DOM and price positioning.

Starts from the area median DOM and adjusts for how the list price sits
versus the area median sale price (priced high => slower). Returns JSON.

**Parameters:** `area*`: string, `list_price`: integer/null  *(\* = required)*

### `cma_report`
Assemble a comparative market analysis: subject + comps + AVM + suggested price.

Pulls the subject, its comparables (with similarity/distance), and the AVM,
then reconciles to a suggested price range. Returns JSON or a Markdown CMA.

**Parameters:** `property_id*`: string, `comps`: integer, `response_format`: string  *(\* = required)*

<a id="analytics-tools"></a>
## `analytics_tools` (3 tools)

> Listing analytics tools: side-by-side comparison, new inventory, value ranking.

### `compare_listings`
Compare multiple listings side by side and highlight the standouts.

Pulls each id, normalizes them, and flags the cheapest, best price-per-sqft,
newest (lowest days-on-market), and largest. Unknown ids are reported.
Returns JSON {count, listings, highlights, missing} or a Markdown table.

**Parameters:** `property_ids*`: string, `response_format`: string  *(\* = required)*

### `new_listings`
Surface fresh inventory: listings on the market for <= N days, newest first.

Useful for monitoring an area for new arrivals. Returns JSON/Markdown with a
``properties`` list (each annotated with days_on_market) and pagination meta.

**Parameters:** `area*`: string, `max_days_on_market`: integer, `status`: string, `limit`: integer, `response_format`: string  *(\* = required)*

### `rank_by_value`
Rank for-sale listings by value vs the area's median price-per-sqft.

Pulls the area's market $/sqft, then scores each listing's $/sqft against it;
a positive discount_pct means it's priced below the area norm (a potential
deal). Sorted by discount descending. Listings without sqft are skipped.
Returns JSON.

**Parameters:** `area*`: string, `max_price`: integer/null, `beds_min`: number/null, `limit`: integer  *(\* = required)*

<a id="area-tools"></a>
## `area_tools` (6 tools)

> Area / neighborhood intelligence tools.

### `area_report`
Full neighborhood report: demographics, schools, walkability, amenities.

Returns: an Area object (JSON) or a formatted brief (Markdown). Returns an
error if the active provider has no area intelligence.

**Parameters:** `area*`: string, `response_format`: string  *(\* = required)*

### `neighborhood_schools`
Return the school rating and named schools for an area.

Returns: {area, school_rating, schools[]} JSON.

**Parameters:** `area*`: string  *(\* = required)*

### `neighborhood_amenities`
Return categorized amenities (parks, shopping, healthcare, schools) for an area.

Returns: {area, amenities{...}} JSON.

**Parameters:** `area*`: string  *(\* = required)*

### `area_demographics`
Return population, median household income, and median home value for an area.

Returns: {area, population, median_household_income, median_home_value} JSON.

**Parameters:** `area*`: string  *(\* = required)*

### `walkability_transit`
Return walk score and transit score (0-100) for an area.

Returns: {area, walk_score, transit_score} JSON.

**Parameters:** `area*`: string  *(\* = required)*

### `compare_neighborhoods`
Compare multiple neighborhoods across price, schools, and walkability.

Returns: list of area summaries (JSON) or a comparison table (Markdown).

**Parameters:** `areas*`: string, `response_format`: string  *(\* = required)*

<a id="calculator-tools"></a>
## `calculator_tools` (12 tools)

> Investment & tax calculators (pure functions, no external data).
> 
> Parity with the common real-estate investment calculator suites: IRR, NPV,
> cash-on-cash, cap rate, sensitivity, Monte Carlo, tax benefits, depreciation,
> capital-gains/recapture, refinance break-even, short-term-rental revenue, and
> 1031 exchange. Every assumption is an explicit parameter with a sensible
> default; outputs are JSON so the model can present them. None of these call a
> provider, so they work on any backend including mock.

### `irr_analysis`
Internal Rate of Return for a hold with annual cash flows and a sale.

Builds the flow series [-initial, cf1, cf2, ..., cfN + sale_proceeds] and
solves for IRR, also reporting NPV at 8/10/12% and the equity multiple.
Returns JSON.

**Parameters:** `initial_investment*`: number, `annual_cash_flows*`: array, `sale_proceeds`: number  *(\* = required)*

### `npv_analysis`
Net Present Value of an investment at a chosen discount rate.

Discounts [-initial, cf1..cfN + sale] at the given rate. A positive NPV
means the deal beats your required return. Returns JSON with NPV, the
profitability index, and IRR for context.

**Parameters:** `initial_investment*`: number, `annual_cash_flows*`: array, `discount_rate_pct`: number, `sale_proceeds`: number  *(\* = required)*

### `cash_on_cash_return`
Cash-on-Cash Return: annual pre-tax cash flow / total cash invested.

Cash in = down payment + closing/rehab. Cash flow = rent - operating
expenses - debt service. Defaults operating expenses to ~45% of rent when
not given. Returns JSON with CoC%, monthly cash flow, and cap rate.

**Parameters:** `price*`: integer, `down_payment_pct`: number, `interest_rate`: number, `loan_term_years`: integer, `monthly_rent`: integer, `monthly_expenses`: integer/null, `closing_and_rehab`: integer  *(\* = required)*

### `cap_rate`
Capitalization rate: NOI / price, with an effective-gross-income haircut.

Applies vacancy to gross rent, subtracts operating expenses (default 40%
of gross), and divides NOI by price. Returns JSON with NOI and cap rate.

**Parameters:** `price*`: integer, `monthly_rent*`: integer, `annual_operating_expenses`: integer/null, `vacancy_pct`: number  *(\* = required)*

### `sensitivity_analysis`
Two-way sensitivity grid of monthly cash flow vs rate and rent.

Varies interest rate and rent around the base case and reports the monthly
cash flow at each cell. Returns JSON with a labeled grid so you can see how
fragile the deal is.

**Parameters:** `price*`: integer, `monthly_rent*`: integer, `down_payment_pct`: number, `interest_rate`: number, `loan_term_years`: integer, `opex_pct_of_rent`: number  *(\* = required)*

### `monte_carlo_simulation`
Monte Carlo of total profit over a hold, randomizing appreciation & rent.

Each run draws annual appreciation ~ Normal(mean, stddev) and a rent
multiplier, accumulates cash flow + equity (paydown + appreciation) net of
~8% sale costs, and reports the distribution (p10/p50/p90), mean, and the
probability of a positive return. Returns JSON.

**Parameters:** `price*`: integer, `monthly_rent*`: integer, `down_payment_pct`: number, `interest_rate`: number, `hold_years`: integer, `mean_appreciation_pct`: number, `appreciation_stddev_pct`: number, `runs`: integer, `seed`: integer/null  *(\* = required)*

### `depreciation_schedule`
Straight-line depreciation schedule and the annual tax shield.

Splits out land (non-depreciable), depreciates the improvement over 27.5y
(residential) or 39y (commercial), and shows the yearly deduction plus the
tax savings at your marginal rate. Returns JSON.

**Parameters:** `purchase_price*`: integer, `land_value_pct`: number, `method`: string, `years_to_show`: integer, `marginal_tax_rate_pct`: number  *(\* = required)*

### `tax_benefits`
First-year rental tax picture: depreciation + interest + expenses.

Computes taxable rental income = rent - opex - mortgage interest -
depreciation, then the tax due (or paper loss / shelter) at your marginal
rate. Returns JSON with the deduction stack and after-tax effect.

**Parameters:** `purchase_price*`: integer, `annual_rent*`: integer, `annual_operating_expenses*`: integer, `annual_mortgage_interest*`: integer, `land_value_pct`: number, `marginal_tax_rate_pct`: number  *(\* = required)*

### `capital_gains_tax`
Capital-gains tax on sale, including depreciation recapture.

Adjusted basis = price + improvements - depreciation. Gain = net sale -
basis. Splits recapture (taxed up to 25%) from the remaining LTCG, applies
a Sec.121 primary-residence exclusion when elected (500k joint/250k
single), and adds state tax. Returns JSON.

**Parameters:** `purchase_price*`: integer, `sale_price*`: integer, `years_held`: number, `capital_improvements`: integer, `depreciation_taken`: integer, `selling_costs_pct`: number, `federal_ltcg_rate_pct`: number, `state_tax_rate_pct`: number, `is_primary_residence`: boolean, `filing_jointly`: boolean  *(\* = required)*

### `refinance_breakeven`
Refinance break-even: monthly savings vs closing costs, in months.

Compares the current payment to the new payment and divides closing costs
by the monthly saving to get the break-even month, plus lifetime interest
impact. Returns JSON with a recommendation.

**Parameters:** `current_balance*`: integer, `current_rate_pct*`: number, `current_remaining_years*`: integer, `new_rate_pct*`: number, `new_term_years`: integer, `closing_costs`: integer  *(\* = required)*

### `str_revenue_estimate`
Estimate Airbnb/STR annual revenue and net income.

Revenue = ADR x occupancy x 365 plus per-stay cleaning fees. Nets out
management, supplies, and fixed costs. Returns JSON with gross/net and
effective monthly cash flow.

**Parameters:** `average_daily_rate*`: number, `occupancy_pct`: number, `cleaning_fee`: number, `avg_stay_nights`: number, `monthly_fixed_costs`: number, `mgmt_fee_pct`: number, `supplies_pct`: number  *(\* = required)*

### `exchange_1031`
1031 like-kind exchange: deferred gain, boot, and reinvestment targets.

Checks the two core rules - buy equal-or-greater value and replace the
debt - computes realized gain, any taxable boot (cash or debt relief), and
the deferred amount, plus the 45-day/180-day deadlines. Returns JSON.

**Parameters:** `relinquished_sale_price*`: integer, `relinquished_basis*`: integer, `relinquished_debt`: integer, `replacement_price`: integer, `replacement_debt`: integer, `selling_costs_pct`: number  *(\* = required)*

<a id="deal-tools"></a>
## `deal_tools` (14 tools)

> Deal-structure & financing calculators (pure functions, no external data).
> 
> Completes the investment-calculator suite: house hacking, syndication, portfolio
> growth, mortgage qualification, DTI, loan comparison, construction draws,
> subject-to, seller financing, hard money, joint ventures, management cost, rental
> break-even occupancy, and a stateless deal-pipeline scorer. All outputs are JSON.

### `house_hack_analysis`
Owner-occupy multi-unit: your effective housing cost and move-out cash flow.

Nets rent from the other units against PITI to get your out-of-pocket
housing cost while living there, then shows full cash flow once you move
out and rent your unit too. Returns JSON.

**Parameters:** `price*`: integer, `down_payment_pct`: number, `interest_rate`: number, `loan_term_years`: integer, `units`: integer, `rent_per_other_unit`: integer, `monthly_expenses`: integer/null, `your_unit_market_rent`: integer  *(\* = required)*

### `syndication_analysis`
LP returns on a syndication: pref, cash flow, and exit IRR.

Models annual cash distributions plus a lump exit sized to hit the target
equity multiple, then computes the LP IRR. Returns JSON.

**Parameters:** `investment*`: integer, `pref_return_pct`: number, `hold_years`: integer, `lp_split_pct`: number, `projected_annual_cash_pct`: number, `projected_equity_multiple`: number  *(\* = required)*

### `portfolio_growth_projection`
Project portfolio value, equity, and cumulative cash flow over N years.

Compounds appreciation on value, adds principal paydown (and optionally
cash flow) to equity each year. Returns JSON with a yearly table.

**Parameters:** `starting_value*`: integer, `starting_equity*`: integer, `annual_appreciation_pct`: number, `annual_principal_paydown`: integer, `annual_cash_flow`: integer, `years`: integer, `reinvest_cash_flow`: boolean  *(\* = required)*

### `mortgage_qualification`
Max loan and home price you qualify for, by front- and back-end DTI.

Uses dual income, applies both DTI caps, removes taxes/ins/HOA to isolate
P&I, then inverts the amortization factor to a max loan. Returns JSON.

**Parameters:** `annual_income*`: integer, `co_borrower_annual_income`: integer, `monthly_debts`: integer, `interest_rate`: number, `loan_term_years`: integer, `down_payment`: integer, `front_end_dti_pct`: number, `back_end_dti_pct`: number, `taxes_ins_hoa_monthly`: integer  *(\* = required)*

### `debt_to_income`
Front-end and back-end DTI ratios with a pass/fail vs common limits.

Front-end = housing / income; back-end = (housing + debts) / income.
Returns JSON with both ratios and typical-threshold flags (28/36 conv,
31/43 FHA-ish).

**Parameters:** `annual_income*`: integer, `proposed_housing_payment*`: integer, `monthly_debts`: integer, `co_borrower_annual_income`: integer  *(\* = required)*

### `compare_loans`
Compare up to four loan options on payment and lifetime cost.

For each option computes monthly P&I, upfront points+fees, total interest,
and total cost of credit, then flags the cheapest by lifetime cost.
Returns JSON.

**Parameters:** `loan_amount*`: integer, `loans*`: array  *(\* = required)*

### `construction_loan_analysis`
Construction financing: interest-during-build, reserve, and total cost.

Interest-only on the average drawn balance over the build period (draws
ramp up, so avg < full). Returns JSON with the interest reserve to budget
and the all-in project cost.

**Parameters:** `land_cost*`: integer, `construction_cost*`: integer, `loan_to_cost_pct`: number, `interest_rate`: number, `build_months`: integer, `avg_outstanding_pct`: number  *(\* = required)*

### `subject_to_analysis`
Buy 'subject-to' the existing loan: cash in, cash flow, and entry equity.

You take over the seller's payments; cash invested is just cash-to-seller +
closing. Returns JSON with monthly cash flow and day-one equity.

**Parameters:** `purchase_price*`: integer, `existing_loan_balance*`: integer, `existing_payment_piti*`: integer, `cash_to_seller`: integer, `monthly_rent`: integer, `other_monthly_expenses`: integer  *(\* = required)*

### `seller_financing_analysis`
Seller-carried note: payment, balloon balance, and rental cash flow.

Amortizes the carried balance at the seller's rate, computes the remaining
balance at the balloon date, and (if rented) the monthly cash flow.
Returns JSON.

**Parameters:** `price*`: integer, `down_payment`: integer, `seller_rate_pct`: number, `amortization_years`: integer, `balloon_years`: integer, `monthly_rent`: integer, `monthly_expenses`: integer  *(\* = required)*

### `hard_money_analysis`
Short-term hard-money cost for a flip: interest + points + fees.

Computes monthly interest (interest-only typical), upfront points, and the
total financing cost over the term. Returns JSON.

**Parameters:** `loan_amount*`: integer, `interest_rate_pct`: number, `points_pct`: number, `term_months`: integer, `other_fees`: integer, `interest_only`: boolean  *(\* = required)*

### `joint_venture_analysis`
Two-partner JV: capital split, profit split, and each partner's return.

Splits the required cash and the projected profit, then reports each
partner's return on their own cash. Returns JSON.

**Parameters:** `total_cash_needed*`: integer, `partner_a_cash*`: integer, `projected_profit*`: integer, `profit_split_a_pct`: number  *(\* = required)*

### `property_management_compare`
Self-manage vs hire a PM: dollar cost vs the value of your time.

Annual PM cost = monthly fee + amortized leasing fee. Self-manage 'cost' =
your hours x hourly value. Returns JSON with the net difference.

**Parameters:** `monthly_rent*`: integer, `mgmt_fee_pct`: number, `leasing_fee_pct_of_one_month`: number, `avg_tenancy_years`: number, `your_hours_per_month`: number, `your_hourly_value`: number  *(\* = required)*

### `breakeven_occupancy`
Occupancy needed to cover operating expenses plus debt service.

Break-even occupancy = (opex + debt service) / gross potential rent.
Returns JSON with the percentage and the implied vacancy cushion.

**Parameters:** `gross_potential_rent_annual*`: integer, `operating_expenses_annual*`: integer, `annual_debt_service*`: integer  *(\* = required)*

### `deal_pipeline`
Score and rank a batch of candidate deals (stateless).

For each deal computes the 1% rule, gross yield, and an estimated cap rate
(opex defaulting to 45% of rent), then ranks by cap rate. Returns JSON.

**Parameters:** `deals*`: array  *(\* = required)*

<a id="developer-tools"></a>
## `developer_tools` (4 tools)

> Developer tools: residual land value, construction pro forma, buildable-units
> density math, and subdivision feasibility.

### `land_residual_value`
Residual land value: what you can pay for land after costs and required profit.

Residual = GDV - construction - soft costs - selling costs - profit. Use to
back into a land offer. Returns JSON with the residual and the cost stack.

**Parameters:** `gross_development_value*`: integer, `construction_cost*`: integer, `soft_cost_pct`: number, `developer_profit_pct`: number, `selling_cost_pct`: number  *(\* = required)*

### `construction_pro_forma`
Build a development pro forma: total cost, profit, and margin on GDV.

Sums land, hard costs (sqft x $/sqft), soft costs, contingency, and selling
costs, then compares to GDV for profit and margin. Returns JSON.

**Parameters:** `land_cost*`: integer, `building_sqft*`: integer, `hard_cost_per_sqft*`: number, `gross_development_value*`: integer, `soft_cost_pct`: number, `contingency_pct`: number, `selling_cost_pct`: number  *(\* = required)*

### `buildable_units`
Estimate the buildable unit count for a lot from zoning density (and optional FAR).

Uses units/acre or a minimum-lot-per-unit, net of a coverage-loss factor for
roads/setbacks. If FAR + avg unit size are given, also reports the FAR-implied
cap and takes the binding (smaller) number. Returns JSON. Verify against the
actual zoning code.

**Parameters:** `lot_sqft*`: integer, `units_per_acre`: number/null, `min_lot_sqft_per_unit`: integer/null, `max_floor_area_ratio`: number/null, `avg_unit_sqft`: integer/null, `coverage_loss_pct`: number  *(\* = required)*

### `subdivision_analysis`
Subdivision feasibility: revenue, total cost, profit, margin, and profit-per-lot.

Revenue = lots x price/lot; cost = land + (dev/lot x lots) + soft + selling.
Returns JSON with the full stack and per-lot economics.

**Parameters:** `land_cost*`: integer, `num_lots*`: integer, `price_per_lot*`: integer, `development_cost_per_lot*`: integer, `soft_cost_pct`: number, `selling_cost_pct`: number  *(\* = required)*

<a id="diagnostics-tools"></a>
## `diagnostics_tools` (1 tools)

> Diagnostics: the `doctor` self-test tool.
> 
> Probes every configured provider/key and reports a health summary so you can
> confirm the server is wired correctly before relying on live data.

### `doctor`
Health-check the server: providers, geocoder, and every API key.

Reports, per component, whether it is configured and (when probe=True) a
lightweight live reachability check. Use this right after setup or when a
live tool misbehaves. Returns JSON with a checks list and a summary.

**Parameters:** `probe`: boolean  *(\* = required)*

<a id="diligence-tools"></a>
## `diligence_tools` (2 tools)

> Diligence tools: crime/safety and HOA detection.
> 
> crime_safety returns authoritative crime-data resources for an area and, when
> FBI_API_KEY is set, makes a best-effort live pull from the FBI Crime Data
> Explorer (degrades gracefully on any error - no fabricated figures). detect_hoa
> reads the HOA fee already carried on a listing record.

### `crime_safety`
Crime data resources for an area, plus a live FBI estimate when keyed.

Always returns the authoritative FBI Crime Data Explorer portal (address-
level crime requires local PD or commercial sources). When FBI_API_KEY is
set and a state is given, makes a best-effort pull of state-level violent
and property crime estimates. Returns JSON; never fabricates figures.

**Parameters:** `state`: string/null, `year`: integer/null  *(\* = required)*

### `detect_hoa`
Detect an HOA and its fee for a listing, from the property record.

Reads the HOA fee carried on the listing (RentCast/mock expose it; ATTOM
records may not). Returns JSON with monthly/annual HOA and a clear note
when the fee is not reported by the active provider - it does not guess.

**Parameters:** `property_id*`: string  *(\* = required)*

<a id="external-tools"></a>
## `external_tools` (8 tools)

> External-data tools: live government & third-party APIs.
> 
> Each tool degrades gracefully when its key is missing (returns a short
> "unavailable" payload with the signup URL) and never fabricates data. Backends:
> FRED (mortgage rates), Walk Score (walkability), US Census ACS (demographics),
> FCC (geography/broadband), Google Distance Matrix (multi-stop commute), and the
> configured ATTOM data provider (pre-foreclosure). Blended valuation queries both
> the data provider and the listings provider.

### `mortgage_rate_trends`
Current 30- and 15-year fixed mortgage rates with a recent trend (FRED).

Pulls Freddie Mac PMMS series (MORTGAGE30US / MORTGAGE15US) from the St.
Louis Fed. Returns JSON with the latest rate, the change vs the prior
reading and vs N weeks ago, and the weekly series. Requires FRED_API_KEY
(free: https://fredaccount.stlouisfed.org/apikeys).

**Parameters:** `weeks`: integer  *(\* = required)*

### `walk_transit_score`
Real Walk Score, Transit Score, and Bike Score for an address.

Geocodes the address, then calls the Walk Score API. Returns JSON with
each 0-100 score and its description. Requires WALKSCORE_API_KEY (free:
https://www.walkscore.com/professional/api-sign-up.php).

**Parameters:** `address*`: string  *(\* = required)*

### `census_demographics`
Real county demographics from the US Census ACS 5-year tables.

Resolves the address to a county (via FCC area lookup), then pulls median
home value, median household income, median gross rent, population, and
owner-occupancy rate. Returns JSON. Requires CENSUS_API_KEY (free:
https://api.census.gov/data/key_signup.html).

**Parameters:** `address*`: string  *(\* = required)*

### `broadband_lookup`
Census block, county, and population for an address, plus the FCC
National Broadband Map link for provider/speed detail.

Uses the keyless FCC area API for geography. Provider-level availability
requires the FCC BDC dataset; this returns the official map deep-link for
that location so you can see carriers and speeds. Returns JSON.

**Parameters:** `address*`: string  *(\* = required)*

### `flood_zone`
FEMA flood-zone lookup for an address.

Geocodes the address and attempts the FEMA National Flood Hazard Layer.
FEMA's public GIS endpoint is intermittently gated; when it is, this
returns the official FEMA Map Service Center deep-link for the address
(no fabricated zone). Returns JSON with the zone when available, otherwise
a verified lookup link.

**Parameters:** `address*`: string  *(\* = required)*

### `multi_stop_commute`
Drive/transit times from a home to several destinations (work, gym, church).

Uses Google Distance Matrix for real-world travel time and distance to each
stop in one call, and totals the round-trip daily minutes. Returns JSON.
Requires GOOGLE_MAPS_API_KEY.

**Parameters:** `home_address*`: string, `destinations*`: array, `mode`: string, `labels`: array/null  *(\* = required)*

### `pre_foreclosure_signals`
Pre-foreclosure / distress signal for an address (ATTOM).

Calls the ATTOM data backend's pre-foreclosure endpoint when available.
Returns JSON; if the active data provider isn't ATTOM or the foreclosure
package isn't in the subscription, returns a clear 'not available' note
rather than guessing.

**Parameters:** `address*`: string  *(\* = required)*

### `blended_valuation`
Cross-check value from both backends and blend them.

Queries the data provider (ATTOM) and the listings provider (RentCast) for
a sale AVM, then reports each estimate and a confidence-weighted blend.
Falls back to whichever single source responds. Returns JSON.

**Parameters:** `address*`: string  *(\* = required)*

<a id="finance-extra-tools"></a>
## `finance_extra_tools` (5 tools)

> Extra financing calculators: amortization schedule, rate buydowns,
> cash-out refinance / HELOC, refi-vs-sell, and a homeowner's-insurance estimate.
> 
> All are pure calculators (no external data). insurance_estimate is an explicitly
> documented rough heuristic that links out for real quotes - it does not price a policy.

### `amortization_schedule`
Full amortization with optional extra principal: payoff acceleration and interest saved.

Returns the base monthly P&I, an annual summary (principal/interest/balance per year), total
interest with and without the extra payments, and the months and dollars saved. Set
include_monthly=true for the complete per-payment schedule.

**Parameters:** `loan_amount*`: integer, `annual_rate_pct*`: number, `years`: integer, `extra_monthly`: number, `extra_annual`: number, `one_time_extra`: number, `one_time_month`: integer, `include_monthly`: boolean  *(\* = required)*

### `rate_buydown_analysis`
Cost and payment path of a temporary buydown (3-2-1 / 2-1 / 1-0) or permanent points.

Temporary: payment rises each year to the note rate; reports the per-year payment and the
total subsidy (usually seller/builder funded into escrow). Permanent points: reports the
points cost, monthly savings vs the note rate, and the breakeven in months.

**Parameters:** `loan_amount*`: integer, `note_rate_pct*`: number, `years`: integer, `buydown_type`: string, `points`: number, `bought_down_rate_pct`: number/null  *(\* = required)*

### `cash_out_refinance`
Equity you can pull at a max CLTV, the new payment, and net cash after costs.

cash_out_refi replaces the first mortgage with a new loan up to the CLTV cap. heloc keeps the
first mortgage and adds a second lien on the available equity (interest-only and amortizing shown).

**Parameters:** `current_value*`: integer, `current_loan_balance*`: integer, `new_rate_pct*`: number, `mode`: string, `max_cltv_pct`: number, `new_term_years`: integer, `closing_cost_pct`: number, `requested_cash_out`: integer/null  *(\* = required)*

### `refi_vs_sell`
Compare selling now vs a cash-out refi (keep the asset). Numbers only; you decide.

Sell: net proceeds after costs, payoff, and capital-gains tax. Refi/keep: net cash you can
pull today, plus the annual cash flow and appreciation you retain by holding.

**Parameters:** `current_value*`: integer, `current_loan_balance*`: integer, `selling_cost_pct`: number, `capital_gains_tax`: integer, `annual_cash_flow`: number, `appreciation_pct`: number, `max_cltv_pct`: number, `refi_closing_cost_pct`: number  *(\* = required)*

### `insurance_estimate`
A rough homeowner's-insurance premium estimate - NOT a quote.

Uses a simple per-$1,000-of-coverage heuristic with an optional regional factor and a
high-risk surcharge. Always get real quotes; this is only for first-pass budgeting.

**Parameters:** `dwelling_replacement_cost*`: integer, `state`: string/null, `rate_per_1000`: number, `high_risk`: boolean  *(\* = required)*

<a id="finance-tools"></a>
## `finance_tools` (5 tools)

> Buyer finance tools: mortgage, affordability, closing costs, rent-vs-buy, cost of ownership.
> 
> These are pure calculators (no external data) except ``monthly_cost_of_ownership``,
> which reads one listing to seed price/HOA. They help a primary-residence buyer
> size payments and budgets. All assumptions are explicit tool parameters with
> sensible defaults; outputs are JSON so the model can present them.

### `mortgage_payment`
Full monthly housing payment (PITI) for a purchase price and financing terms.

Computes principal+interest, plus monthly taxes, insurance, HOA, and PMI
(PMI applied only when the down payment is under 20%). Defaults: taxes 1.1%
of price, insurance $1,400/yr. Returns a JSON breakdown and the total.

**Parameters:** `price*`: integer, `down_payment_pct`: number, `interest_rate`: number, `loan_term_years`: integer, `annual_taxes`: integer/null, `annual_insurance`: integer/null, `monthly_hoa`: integer, `pmi_rate_pct`: number  *(\* = required)*

### `affordability_estimate`
Estimate the maximum home price a buyer can afford from income and debts.

Uses a back-end DTI cap: max monthly debt = income/12 x DTI, minus existing
debts, gives the housing budget; a reserve fraction is set aside for
taxes/insurance/HOA, and the remainder is inverted into a supportable loan
and added to the down payment. Simplified (no PMI/credit nuance). Returns
JSON with max_home_price, the payment, and the assumptions.

**Parameters:** `annual_income*`: integer, `monthly_debts`: integer, `down_payment`: integer, `interest_rate`: number, `loan_term_years`: integer, `target_dti_pct`: number, `ti_reserve_pct`: number  *(\* = required)*

### `closing_costs_estimate`
Estimate buyer closing costs with a typical itemization and a 2-5% band.

Itemizes lender/origination, title, settlement, appraisal, recording +
Georgia transfer tax, and (optionally) prepaid escrows. Returns JSON with
each line, a point estimate, and a low/high range (~2-5% of price). Actuals
vary by lender and county.

**Parameters:** `price*`: integer, `down_payment_pct`: number, `include_prepaids`: boolean  *(\* = required)*

### `rent_vs_buy`
Compare the total cost of buying vs renting over a holding horizon.

Accumulates buying costs (down payment + PITI + ~1%/yr maintenance, less
equity from amortization and home appreciation, plus ~8% sale costs at
exit) against cumulative rent (growing yearly), then reports the net cost of
each and a breakeven year if buying wins. Simplified; ignores taxes/
investment of the down payment. Returns JSON with a recommendation.

**Parameters:** `price*`: integer, `monthly_rent*`: integer, `down_payment_pct`: number, `interest_rate`: number, `loan_term_years`: integer, `annual_appreciation_pct`: number, `annual_rent_growth_pct`: number, `horizon_years`: integer  *(\* = required)*

### `monthly_cost_of_ownership`
Full monthly cost to own a specific listing (PITI + HOA), seeded from the listing.

Pulls the listing's price and HOA, estimates taxes (1.1%) and insurance
($1,400/yr), and returns the same PITI breakdown as mortgage_payment but
tied to a real property id. Returns JSON.

**Parameters:** `property_id*`: string, `down_payment_pct`: number, `interest_rate`: number, `loan_term_years`: integer  *(\* = required)*

<a id="geo-tools"></a>
## `geo_tools` (5 tools)

> Geospatial tools: geocoding, commute filtering, map links, bounding boxes.
> 
> These add mapping capability on top of the listing data — the main feature the
> upstream demo/aggregator servers lack. Commute filtering uses a straight-line
> drive-time proxy by default (no key); set REALESTATE_GEOCODER=google with a key
> for real geocoding (and wire Distance Matrix for true drive times).

### `geocode_address`
Resolve an address/place to latitude, longitude, and a display name.

Geocoder backend is set by REALESTATE_GEOCODER (mock|nominatim|google).

Returns: {address, lat, lng, display_name, geocoder} JSON, or an error if
the address could not be resolved.

**Parameters:** `address*`: string  *(\* = required)*

### `filter_by_commute`
Search for-sale listings near a location and keep only those within a commute budget.

Geocodes the anchor (commute_to), pulls listings, and keeps those whose
approximate one-way drive time (straight-line miles at the configured
average speed, default 30 mph) is within max_minutes. Each result is
annotated with distance_mi and approx_commute_min, sorted nearest-first.

Returns: JSON/Markdown ``properties`` list plus the anchor and how many
listings were dropped for distance or missing coordinates.

**Parameters:** `location*`: string, `commute_to*`: string, `max_minutes`: integer, `max_price`: integer/null, `beds_min`: number/null, `property_type`: string/null, `limit`: integer, `response_format`: string  *(\* = required)*

### `map_links_for_property`
Build map links (Google Maps, OpenStreetMap, optional static image) for a listing.

Returns: {property_id, address, lat, lng, google_maps, openstreetmap,
static_map} JSON. static_map is null unless GOOGLE_MAPS_API_KEY is set.

**Parameters:** `property_id*`: string  *(\* = required)*

### `directions_to_property`
Build a directions link from an origin to a listing and estimate distance.

Returns: {property_id, origin, destination, mode, directions_url,
straight_line_mi, approx_min} JSON. approx_min/straight_line_mi require
coordinates and the mock/geocoded anchor.

**Parameters:** `property_id*`: string, `origin*`: string, `mode`: string  *(\* = required)*

### `area_boundary_box`
Compute a lat/lng bounding box of a given radius around a center place.

Useful for feeding bbox-based listing queries.

Returns: {center, lat, lng, radius_miles, bbox{min_lat,min_lng,max_lat,max_lng}} JSON.

**Parameters:** `center*`: string, `radius_miles`: number  *(\* = required)*

<a id="hazard-tools"></a>
## `hazard_tools` (2 tools)

> Hazard / livability data tools: FEMA National Risk Index (multi-hazard) and
> EPA AirNow air quality. Both reach external services and degrade gracefully.

### `fema_nri_risk`
FEMA National Risk Index for a county: composite of 18 natural hazards.

Resolves the county (via the address or a 5-digit FIPS), attempts a live NRI data pull, and
always returns the official NRI county report and map links plus the hazard checklist. The
FEMA NRI host is not reachable from every network; the report link always works in a browser.

**Parameters:** `address`: string/null, `county_fips`: string/null  *(\* = required)*

### `air_quality`
Current air-quality index (AQI) for a US location via EPA AirNow.

Requires AIRNOW_API_KEY (free). Without it, returns the AirNow link and signup. With a key,
returns current AQI observations (ozone, PM2.5, PM10) and the category.

**Parameters:** `zip_code`: string/null, `address`: string/null  *(\* = required)*

<a id="investor-tools"></a>
## `investor_tools` (6 tools)

> Real-estate investor tools: BRRRR, max allowable offer, wholesale spread,
> DSCR loan sizing, portfolio summary, and fix-and-flip P&L.

### `brrrr_analysis`
Full BRRRR workup: cash left in the deal and post-refinance cash-on-cash.

Computes the all-in basis, the cash-out refinance loan at the target LTV, the
cash recovered vs. left in the deal, the new debt service, monthly cash flow,
and cash-on-cash on the trapped capital (infinite if fully recovered).
Returns JSON.

**Parameters:** `purchase_price*`: integer, `rehab_budget*`: integer, `after_repair_value*`: integer, `monthly_rent*`: integer, `refinance_ltv_pct`: number, `interest_rate`: number, `loan_term_years`: integer, `closing_and_holding`: integer/null, `expense_ratio`: number  *(\* = required)*

### `max_allowable_offer`
Max allowable offer for a flip/BRRRR via the ARV rule (default 70%).

MAO = ARV x rule% - rehab - holding (- desired_profit if given). Returns JSON
with the MAO and the implied margin.

**Parameters:** `after_repair_value*`: integer, `rehab_budget*`: integer, `rule_pct`: number, `desired_profit`: integer/null, `holding_costs`: integer  *(\* = required)*

### `wholesale_spread`
Wholesale assignment math: spread between your contract and the end-buyer's MAO.

Computes the end buyer's max offer (ARV rule - rehab), the available spread
over your contract price, and whether your target assignment fee fits.
Returns JSON.

**Parameters:** `contract_price*`: integer, `after_repair_value*`: integer, `rehab_budget*`: integer, `end_buyer_rule_pct`: number, `assignment_fee`: integer/null  *(\* = required)*

### `dscr_loan_sizing`
Size the max DSCR-loan a rental supports at a target coverage ratio.

NOI = rent x 12 x (1 - expense_ratio); max annual debt service = NOI / DSCR;
invert the amortization to the supported loan principal. Returns JSON.

**Parameters:** `monthly_rent*`: integer, `target_dscr`: number, `interest_rate`: number, `loan_term_years`: integer, `expense_ratio`: number  *(\* = required)*

### `portfolio_analysis`
Aggregate a portfolio of properties: total value, equity, cash flow, blended cap.

For each id, estimates NOI (rent x 12 x (1-expense_ratio)), debt service, and
cash flow, then totals value, loan balances, equity, and monthly cash flow,
plus a blended cap rate. Returns JSON with per-property and totals.

**Parameters:** `property_ids*`: string, `down_payment_pct`: number, `interest_rate`: number, `loan_term_years`: integer, `expense_ratio`: number  *(\* = required)*

### `flip_analysis`
Fix-and-flip P&L: gross profit, margin, and annualized ROI.

Accumulates purchase, rehab, financing (interest over the hold), and selling
costs against ARV to get gross profit, margin on ARV, ROI on cash, and an
annualized ROI. Returns JSON.

**Parameters:** `purchase_price*`: integer, `rehab_budget*`: integer, `after_repair_value*`: integer, `hold_months`: integer, `financing_rate_pct`: number, `selling_cost_pct`: number  *(\* = required)*

<a id="landlord-tools"></a>
## `landlord_tools` (6 tools)

> Rental-property-ownership tools for landlords: rent roll, operating cash flow,
> expense breakdown, rent-increase analysis, vacancy cost, and total return.

### `rent_roll`
Build a rent roll across rental units: per-unit and total gross/effective income.

Pulls each listing's monthly rent, applies a vacancy allowance, and totals
gross and effective annual/monthly income. Returns JSON {units, totals}.

**Parameters:** `property_ids*`: string, `vacancy_pct`: number  *(\* = required)*

### `rental_cash_flow`
Operating statement and cash flow for a rental: NOI, debt service, DSCR.

Builds effective income from rent less vacancy, subtracts operating expenses
(taxes, insurance, HOA, management, maintenance) for NOI, then nets mortgage
debt service for monthly cash flow and a DSCR. Returns JSON with the full
statement and key ratios.

**Parameters:** `property_id*`: string, `monthly_rent`: integer/null, `purchase_price`: integer/null, `down_payment_pct`: number, `interest_rate`: number, `loan_term_years`: integer, `vacancy_pct`: number, `management_pct`: number, `maintenance_pct`: number  *(\* = required)*

### `operating_expense_breakdown`
Typical landlord operating-expense breakdown in dollars and % of rent.

Itemizes management, maintenance, capex reserves, vacancy, taxes, insurance,
and HOA, with a total expense ratio. Defaults: taxes proxy 0 unless given;
insurance $1,400/yr. Returns JSON.

**Parameters:** `monthly_rent*`: integer, `annual_taxes`: integer/null, `annual_insurance`: integer/null, `monthly_hoa`: integer, `management_pct`: number, `maintenance_pct`: number, `capex_pct`: number, `vacancy_pct`: number  *(\* = required)*

### `rent_increase_analysis`
Analyze a rent increase: % change, annual gain, and a retention-risk flag.

Compares current rent to a proposed rent (or a market estimate for a listing)
and reports the increase %, added annual income, and whether it exceeds a
typical retention cap. Returns JSON.

**Parameters:** `current_rent*`: integer, `proposed_rent`: integer/null, `property_id`: string/null, `typical_cap_pct`: number  *(\* = required)*

### `vacancy_cost`
Total cost of a vacancy: lost rent + turn cost + leasing fee.

Returns JSON {lost_rent, turn_cost, leasing_fee, total_cost,
effective_days_rent_lost}.

**Parameters:** `monthly_rent*`: integer, `days_vacant`: integer, `turn_cost`: integer, `leasing_fee_pct`: number  *(\* = required)*

### `landlord_total_return`
First-year (or N-year) total return: cash flow + principal paydown + appreciation.

Decomposes annualized return on invested cash into cash flow, loan principal
reduction, and price appreciation. Simplified; ignores tax effects. Returns
JSON with each component and a combined return %.

**Parameters:** `property_id*`: string, `down_payment_pct`: number, `interest_rate`: number, `loan_term_years`: integer, `annual_appreciation_pct`: number, `hold_years`: integer  *(\* = required)*

<a id="map-tools"></a>
## `map_tools` (3 tools)

> Map & distance tools: mileage-radius search, multi-listing maps, real drive time.
> 
> These extend the single-property mapping tools with set-level mapping and a true
> drive-time path. ``drive_time`` calls the Google Distance Matrix API when a key
> is configured (REALESTATE_GEOCODER=google + GOOGLE_MAPS_API_KEY); otherwise it
> returns the straight-line proxy used elsewhere. All map links are keyless; the
> static-map *image* URL requires GOOGLE_MAPS_API_KEY.

### `search_by_radius`
Find listings within a straight-line mileage radius of a center point.

Geocodes the center and asks the provider for listings around that
lat/lng within ``radius_miles`` (RentCast does the radius server-side; up
to ~1500 candidates are paged in so dense areas aren't truncated).
``max_price``/``beds_min``/``baths_min`` are then applied locally as TRUE
minimums (the provider treats bedroom/bathroom counts as exact-match), and
results are annotated with ``distance_mi`` and sorted nearest-first.

``garage`` is an optional record-backed filter: when set, each of the 40
nearest matches is checked against its property record (assessor data) for
a garage, so leave it unset for the fastest response. Garage data is only
available from providers that expose property-record features (e.g.
RentCast); otherwise the filter is skipped with a note. Unlike
filter_by_commute this is pure distance, not drive time.

Returns JSON/Markdown with the center, radius, count, dropped, optional
garage info, and a ``properties`` list.

**Parameters:** `center*`: string, `radius_miles`: number, `location`: string/null, `max_price`: integer/null, `beds_min`: number/null, `baths_min`: number/null, `property_type`: string/null, `garage`: boolean/null, `status`: string, `limit`: integer, `response_format`: string  *(\* = required)*

### `map_for_listings`
Build a map of a whole result set: GeoJSON, per-pin links, bbox, and a static map.

Runs a search, then returns a GeoJSON FeatureCollection of the matching
properties (drop into any map tool), a bounding box and center, per-listing
Google/OSM pin links, and a multi-marker Google Static Maps image URL
(null unless GOOGLE_MAPS_API_KEY is set). JSON only.

**Parameters:** `location*`: string, `max_price`: integer/null, `beds_min`: number/null, `property_type`: string/null, `status`: string, `limit`: integer  *(\* = required)*

### `drive_time`
Estimate travel time and distance between two places.

Uses the Google Distance Matrix API for real drive time when configured
(REALESTATE_GEOCODER=google + GOOGLE_MAPS_API_KEY); otherwise falls back to
a straight-line proxy at the configured average speed. The ``method`` field
states which was used. Always returns a Google Maps directions link.

Returns: {origin, destination, mode, duration_min, distance_mi, method,
directions_url} JSON.

**Parameters:** `origin*`: string, `destination*`: string, `mode`: string  *(\* = required)*

<a id="market-tools"></a>
## `market_tools` (6 tools)

> Market intelligence tools: overview, area stats, trends, investment, comparisons.

### `market_overview`
High-level market snapshot for one area, or all known areas if omitted.

Returns: a single MarketStats object, or a list of them, as JSON/Markdown.

**Parameters:** `area`: string/null, `response_format`: string  *(\* = required)*

### `area_market_stats`
Full market statistics for a single ZIP/area.

Returns: MarketStats {median_list_price, median_sale_price, median_ppsf,
median_dom, active_inventory, new_listings, months_supply,
yoy_price_change_pct, as_of} JSON or Markdown.

**Parameters:** `area*`: string, `response_format`: string  *(\* = required)*

### `price_trends`
Report current median price and year-over-year trend for an area.

Returns: {area, median_price, yoy_price_change_pct, direction, as_of}.
Note: point-in-time providers expose YoY rather than a full time series.

**Parameters:** `area*`: string  *(\* = required)*

### `days_on_market_report`
Assess supply/demand balance for an area from DOM, inventory, and months-supply.

Returns: {area, median_dom, active_inventory, months_supply,
market_condition} where condition is seller/balanced/buyer market.

**Parameters:** `area*`: string  *(\* = required)*

### `compare_areas`
Compare market statistics across multiple areas side by side.

Returns: a list of MarketStats (JSON) or a comparison table (Markdown).

**Parameters:** `areas*`: string, `response_format`: string  *(\* = required)*

### `investment_analysis`
Run a buy-and-hold investment analysis for an address.

Pulls the sale AVM and rent AVM (unless overridden), then computes NOI, cap
rate, gross rent multiplier, the 1% rule, monthly debt service, monthly
cash flow, and cash-on-cash return assuming 3% closing costs.

Returns: JSON with inputs and computed metrics plus a short verdict.

**Parameters:** `address*`: string, `purchase_price`: integer/null, `monthly_rent`: integer/null, `down_payment_pct`: number, `interest_rate`: number, `loan_term_years`: integer, `expense_ratio`: number  *(\* = required)*

<a id="marketing-tools"></a>
## `marketing_tools` (12 tools)

> Marketing, media & export tools.
> 
> Self-contained generators for listing collateral and data export: print flyer,
> social posts, single-property landing page, CMA comp grid, QR code (offline SVG
> via segno), email campaigns, CSV/Markdown export, staging checklist, schematic
> floor plan, photo virtual tour, static-map markup, and a composite community
> rating. Media tools pass through provided photo/URL data and never fabricate it.

### `listing_flyer`
Print-ready single-page HTML flyer for a listing (import to Canva/print to PDF).

Returns a self-contained HTML document. Photos are passed through as-is.

**Parameters:** `address*`: string, `price*`: integer, `beds`: integer, `baths`: number, `sqft`: integer, `features`: array/null, `photo_urls`: array/null, `headline`: string/null, `agent_name`: string/null, `agent_phone`: string/null  *(\* = required)*

### `social_media_post`
Platform-tuned caption + hashtags for a listing (deterministic, no LLM needed).

Returns JSON with caption, hashtags, and character count tuned to the
platform's norms.

**Parameters:** `address*`: string, `price*`: integer, `beds`: integer, `baths`: number, `sqft`: integer, `highlights`: array/null, `platform`: string, `open_house`: string/null  *(\* = required)*

### `landing_page`
Single-property landing page (hero, gallery, details, lead-capture markup, map link).

Returns a self-contained HTML document with an OSM/Google map link for the
address. The lead form is static markup (wire it to your CRM/endpoint).

**Parameters:** `address*`: string, `price*`: integer, `description*`: string, `beds`: integer, `baths`: number, `sqft`: integer, `photo_urls`: array/null, `agent_name`: string/null, `agent_email`: string/null  *(\* = required)*

### `comp_grid`
Side-by-side CMA grid: subject vs comps with $/sqft and a price indication.

Returns JSON with an HTML table plus a summary (avg/median $/sqft, implied
value range for the subject). Pure formatting over the rows you provide.

**Parameters:** `subject*`: object, `comps*`: array  *(\* = required)*

### `qr_code`
Generate an offline QR code as inline SVG (segno). No network needed.

Encodes a URL (e.g. a listing landing page) or text. Returns JSON with the
SVG string.

**Parameters:** `data*`: string, `scale`: integer, `dark`: string, `light`: string  *(\* = required)*

### `email_campaign`
Draft a real-estate email (subject, preview, text + HTML body) by campaign type.

Deterministic templates for the common listing lifecycle emails. Returns
JSON ready to paste into your ESP.

**Parameters:** `campaign_type`: string, `address`: string/null, `price`: integer/null, `highlights`: array/null, `open_house`: string/null, `agent_name`: string/null  *(\* = required)*

### `export_report`
Export rows to CSV or a Markdown table; optionally write to disk.

Returns JSON with the rendered content and, if output_path is given and
its directory exists, the path written. Turns any tool's row output into a
shareable artifact.

**Parameters:** `title*`: string, `rows*`: array, `columns`: array/null, `format`: string, `output_path`: string/null  *(\* = required)*

### `staging_suggestions`
Room-by-room staging & prep checklist (deterministic, no LLM needed).

Returns JSON keyed by room with concrete prep actions, plus whole-home and
seasonal notes tuned to the stated condition.

**Parameters:** `property_type`: string, `rooms`: array/null, `condition`: string, `season`: string/null  *(\* = required)*

### `floor_plan`
Schematic (not measured) floor-plan SVG from room dimensions.

Packs labeled, to-scale room boxes left-to-right and wraps rows. Useful as
a quick visual; it is NOT an architectural drawing. Returns JSON with SVG.

**Parameters:** `rooms*`: array, `px_per_ft`: integer  *(\* = required)*

### `virtual_tour`
Self-contained HTML photo tour (CSS scroll-snap gallery, no JS).

Passes provided photo URLs through into a swipeable/scrollable gallery.
Returns JSON with the HTML document.

**Parameters:** `title*`: string, `photos*`: array  *(\* = required)*

### `map_image`
Static-map image URL (Google when keyed) + an OSM link for a location.

Geocodes the address when lat/lng are not supplied. Returns JSON; the
Google static-map URL is included only when GOOGLE_MAPS_API_KEY is set.

**Parameters:** `address`: string/null, `lat`: number/null, `lng`: number/null, `zoom`: integer  *(\* = required)*

### `community_rating`
Composite 0-100 livability score from available signals (honest about gaps).

Pulls walk/transit/bike from Walk Score (when keyed) and blends optional
school/commute/amenity inputs with documented weights. Lists which signals
were present vs estimated. Returns JSON.

**Parameters:** `address*`: string, `school_rating_0_10`: number/null, `commute_minutes`: number/null, `amenity_count`: integer/null  *(\* = required)*

<a id="mcp-features"></a>
## `mcp_features` (4 tools)

> MCP protocol-feature demonstrations: argument completions, sampling,
> elicitation, progress + logging, and structured (typed) output.
> 
> Each tool that depends on a client capability (sampling, elicitation) degrades
> gracefully when the connected client doesn't support it, so the server is useful
> everywhere and remains testable offline.

### `generate_listing_description`
Draft a marketing description for a listing using MCP sampling.

Asks the connected client's LLM (via sampling) to write the copy; if the
client doesn't support sampling, returns a deterministic template built from
the listing's facts. Returns JSON {property_id, description, method}.

**Parameters:** `property_id*`: string, `tone`: string  *(\* = required)*

### `guided_buyer_intake`
Collect buyer criteria via MCP elicitation, then run an initial search.

If criteria are missing and the client supports elicitation, prompts the user
for them; otherwise returns a structured request for the needed fields. With
criteria in hand, runs filter-style search and returns the first matches.
Returns JSON.

**Parameters:** `location`: string/null, `max_price`: integer/null, `beds_min`: integer/null  *(\* = required)*

### `bulk_area_analysis`
Analyze every active listing in an area, emitting progress and log events.

Iterates the area's listings (reporting MCP progress and logging each step
when a client is connected) and returns aggregate stats. Demonstrates
progress notifications + structured logging. Returns JSON.

**Parameters:** `area*`: string  *(\* = required)*

### `market_snapshot`
Return a typed market snapshot as MCP structured output (with output schema).

Unlike the JSON-string tools, this returns a typed model so the client gets
a machine-readable structured result and a generated output schema.

**Parameters:** `area*`: string  *(\* = required)*

<a id="meta-tools"></a>
## `meta_tools` (1 tools)

> Meta tools: in-server discovery of the tool catalog.

### `catalog`
List this server's tools (name + one-line summary), optionally filtered by a keyword.

A discovery aid for the full tool set: pass a query like 'rent', 'tax', or 'flood' to find
relevant tools, or call with no query for the complete catalog.

**Parameters:** `query`: string/null, `limit`: integer  *(\* = required)*

<a id="monitoring-tools"></a>
## `monitoring_tools` (1 tools)

> Monitoring tools: detect what changed in a saved search since it last ran.

### `saved_search_diff`
Re-run a saved search and report what's new, removed, or price-changed.

Compares the current matches against the snapshot stored from the last run
(ids + prices), then optionally updates the baseline. On the first run
everything is 'new'. Use to monitor an area without re-reading the full list.

Returns JSON {saved_search, total, new, removed, price_changed,
first_run, snapshot_updated}.

**Parameters:** `search_id*`: string, `update_snapshot`: boolean  *(\* = required)*

<a id="place-tools"></a>
## `place_tools` (7 tools)

> Place & data tools: nearby POIs, schools, environmental risk, commute shed,
> mortgage rates, and property tax / ownership history.
> 
> The link-builder tools (nearby_places, school_search_links,
> environmental_risk_links) are keyless and offline. commute_shed approximates an
> isochrone with a radius derived from the configured average speed. tax/ownership
> history and live mortgage rates are provider/feed-backed: the mock provider
> returns synthetic data; real providers (RentCast/ATTOM, FRED/Freddie Mac PMMS)
> require keys and a one-time endpoint check.

### `nearby_places`
Build map-search links to nearby amenities (grocery, schools, parks, transit, …).

Keyless: returns Google Maps and OpenStreetMap "near here" search links per
category for an address or listing. Use to gauge convenience/walkability
without a Places API key. Returns JSON {location, lat, lng, places:[...]}.

**Parameters:** `address`: string/null, `property_id`: string/null, `categories`: string/null  *(\* = required)*

### `school_search_links`
Authoritative school-lookup links (GreatSchools, Niche, NCES) for an address.

Keyless. For attendance-zone-accurate ratings, wire a GreatSchools/NCES key
into a provider method. Returns JSON {location, links:{...}}.

**Parameters:** `address`: string/null, `property_id`: string/null  *(\* = required)*

### `environmental_risk_links`
Flood/climate risk lookup links (FEMA flood map, NOAA, USGS) for an address.

Keyless. For a numeric flood-zone/risk score, wire FEMA NFHL or a risk API
into a provider method. Returns JSON {location, links:{...}}.

**Parameters:** `address`: string/null, `property_id`: string/null  *(\* = required)*

### `commute_shed`
Approximate a commute 'shed': listings reachable within N minutes of an anchor.

Derives a radius from max_minutes x the configured average speed and keeps
listings inside it (a circular approximation of an isochrone — a true
drive-time polygon needs a routing API). Each result is annotated with
approx_commute_min. Returns JSON/Markdown with the implied radius.

**Parameters:** `commute_to*`: string, `max_minutes`: integer, `location`: string/null, `max_price`: integer/null, `limit`: integer, `response_format`: string  *(\* = required)*

### `current_mortgage_rates`
Return current 30/15-yr fixed (and an estimated 5/1 ARM) mortgage rates.

Uses LIVE FRED data (Freddie Mac PMMS: MORTGAGE30US / MORTGAGE15US) when
FRED_API_KEY is set; otherwise returns a documented default with reference
sources. Returns JSON {as_of, rates, source, references, note}.

**Parameters:** none

### `property_tax_history`
Assessed value and property-tax history for a listing (by year).

Provider-backed: mock returns synthetic history; RentCast/ATTOM provide real
assessments. Returns JSON {property_id, history:[{year, assessed_value,
tax_amount, tax_rate_pct}]}.

**Parameters:** `property_id*`: string  *(\* = required)*

### `ownership_history`
Owner, last sale, hold period, and prior sales for a listing.

Provider-backed: mock returns synthetic records; RentCast/ATTOM provide real
deed/owner data. Returns JSON with owner_type, owner_occupied,
last_sale_date/price, years_held, deed_type, prior_sales.

**Parameters:** `property_id*`: string  *(\* = required)*

<a id="property-tools"></a>
## `property_tools` (7 tools)

> Property search, lookup, comparables, and history tools.

### `search_properties`
Search active for-sale listings by location with optional keyword and price bounds.

Use for a quick location-first search. For multi-criteria filtering (beds,
baths, sqft, property type) use ``filter_properties`` instead.

Returns: JSON or Markdown with pagination metadata (total, count, offset,
has_more, next_offset) and a ``properties`` list. Each property includes
id, address, price, price_per_sqft, beds, baths, sqft, year_built,
days_on_market, source, and url.

**Parameters:** `location*`: string, `keywords`: string/null, `max_price`: integer/null, `min_price`: integer/null, `limit`: integer, `offset`: integer, `response_format`: string  *(\* = required)*

### `filter_properties`
Filter for-sale listings by full structured criteria (beds, baths, sqft, type, price).

This is the workhorse search. All filters are optional and combine with AND.
``sort`` accepts relevance, price_asc, price_desc, or newest.

Returns: JSON/Markdown with pagination metadata and a ``properties`` list
(same schema as search_properties).

**Parameters:** `location`: string/null, `min_price`: integer/null, `max_price`: integer/null, `beds_min`: number/null, `baths_min`: number/null, `property_type`: string/null, `min_sqft`: integer/null, `max_sqft`: integer/null, `sort`: string, `limit`: integer, `offset`: integer, `response_format`: string  *(\* = required)*

### `get_property`
Get full details for one listing by its id.

Returns: a single property object (JSON) or a formatted card (Markdown).
Returns an error string if the id is not found.

**Parameters:** `property_id*`: string, `response_format`: string  *(\* = required)*

### `properties_by_area`
List all for-sale properties in a given area, sorted newest-first.

Returns: JSON/Markdown with pagination metadata and a ``properties`` list.

**Parameters:** `area*`: string, `limit`: integer, `offset`: integer, `response_format`: string  *(\* = required)*

### `find_comparables`
Find comparable properties for a subject listing, scored by similarity.

Each comp includes a similarity score (0-1) and distance in miles. Use to
sanity-check a list price or build a CMA.

Returns: JSON/Markdown ``comparables`` list ordered by similarity desc.

**Parameters:** `property_id*`: string, `limit`: integer, `response_format`: string  *(\* = required)*

### `find_similar_properties`
Find other active listings whose profile resembles a reference listing.

Differs from find_comparables: this re-runs a live search using the
reference's area, price band (+/-15%), and bed count to surface things you
could actually go see, not valuation comps.

Returns: JSON/Markdown ``properties`` list.

**Parameters:** `property_id*`: string, `limit`: integer, `response_format`: string  *(\* = required)*

### `get_price_history`
Get the listing/price-change/sale history for a property.

Returns: JSON list of {date, event, price} or a Markdown timeline.

**Parameters:** `property_id*`: string, `response_format`: string  *(\* = required)*

<a id="reference-tools"></a>
## `reference_tools` (2 tools)

> Reference tools: short-term-rental regulation pointers and landlord-tenant
> law resources. These return authoritative links and a what-to-check framework
> plus cautious, well-known flags - they are starting points, not legal advice.

### `str_regulation_check`
Starting-point pointers for short-term-rental (Airbnb/VRBO) legality in a city.

STR rules are hyper-local and change often. Returns the categories of rules to verify, a
targeted ordinance search, and - for widely-reported-restrictive markets - a heads-up note
with the city's official site. Always confirm the current ordinance before relying on this.

**Parameters:** `city`: string/null, `state`: string/null  *(\* = required)*

### `landlord_tenant_reference`
Landlord-tenant law resources and a what-to-check framework for a state.

Returns authoritative resource links, the items that vary by state (deposit limits, notice
periods, entry rules, just-cause), and cautious well-known flags on rent regulation. Not
legal advice - confirm the current statute for your state.

**Parameters:** `state`: string/null  *(\* = required)*

<a id="rental-tools"></a>
## `rental_tools` (3 tools)

> Rental tools: rental search, rental detail, rental market stats.

### `search_rentals`
Search active long-term rental listings by location.

Returns: JSON/Markdown with pagination metadata and a ``properties`` list;
the unified ``price`` field carries monthly rent for rentals.

**Parameters:** `location*`: string, `max_rent`: integer/null, `beds_min`: number/null, `property_type`: string/null, `limit`: integer, `offset`: integer, `response_format`: string  *(\* = required)*

### `get_rental`
Get details for a single rental listing by id.

Returns: a property object (JSON) or card (Markdown); error if not found.

**Parameters:** `property_id*`: string, `response_format`: string  *(\* = required)*

### `rental_market_stats`
Summarize the rental market for an area using a representative rent estimate.

Returns: {area, sample_beds, estimated_rent, low, high, source} JSON.

**Parameters:** `area*`: string, `beds`: integer/null  *(\* = required)*

<a id="saved-search-tools"></a>
## `saved_search_tools` (4 tools)

> Saved-search tools: persist criteria and re-run them on demand.

### `create_saved_search`
Save a set of search criteria under a name so it can be re-run later.

This is the only stateful tool group; searches persist to a JSON file when
REALESTATE_SAVED_SEARCH_PATH is configured, otherwise they live for the
session.

Returns: the created saved search {id, name, criteria, created_at_iso} JSON.

**Parameters:** `name*`: string, `location`: string/null, `min_price`: integer/null, `max_price`: integer/null, `beds_min`: number/null, `baths_min`: number/null, `property_type`: string/null, `sort`: string, `status`: string  *(\* = required)*

### `list_saved_searches`
List all saved searches, newest first.

Returns: {count, saved_searches:[{id, name, criteria, created_at_iso}]} JSON.

**Parameters:** none

### `run_saved_search`
Execute a saved search by id and return current matching listings.

Returns: JSON/Markdown ``properties`` list with pagination metadata, or an
error if the id is unknown.

**Parameters:** `search_id*`: string, `limit`: integer, `offset`: integer, `response_format`: string  *(\* = required)*

### `delete_saved_search`
Delete a saved search by id.

Returns: {deleted: bool, search_id} JSON.

**Parameters:** `search_id*`: string  *(\* = required)*

<a id="system-tools"></a>
## `system_tools` (3 tools)

> System tools: provider info, cache refresh, server stats.

### `provider_info`
Report the active data provider, its capabilities, and config summary.

Use this first to learn what the current backend can do — area/market/comp
support varies by provider. The mock provider supports everything offline.

Returns: {requested_provider, active_provider, source_label, capabilities,
geocoder, commute_avg_mph, cache_ttl_seconds} JSON.

**Parameters:** none

### `refresh_cache`
Clear the in-memory response cache.

Returns: {cleared_entries} JSON.

**Parameters:** none

### `server_stats`
Report runtime stats: active provider, cache size, saved-search count.

Returns: {active_provider, cache_entries, saved_searches, geocoder} JSON.

**Parameters:** none

<a id="tax-extra-tools"></a>
## `tax_extra_tools` (3 tools)

> Tax-oriented calculators: forward property-tax estimate, a simplified
> cost-segregation illustration, and a Schedule E organizer. Pure calculators;
> the cost-seg and Schedule E tools are organizers/illustrations, not tax advice.

### `property_tax_estimate`
Forward property-tax estimate from assessed value and a millage or effective rate.

Subtracts the homestead exemption, then applies millage (mills/1000) or an effective rate.
For historical actuals use property_tax_history. Many states reassess to market at sale and
cap annual increases - confirm with the county assessor.

**Parameters:** `assessed_value*`: integer, `millage_rate`: number/null, `effective_tax_rate_pct`: number/null, `homestead_exemption`: integer, `market_value`: integer/null  *(\* = required)*

### `cost_segregation_estimate`
Illustrative cost-segregation estimate: reclassified amounts and a first-year tax shield.

Reclassifies part of the basis into 5- and 15-year buckets that can take bonus depreciation,
and compares the rough first-year deduction to straight-line. SIMPLIFIED ESTIMATE - engage a
cost-segregation professional and confirm the current bonus depreciation percentage.

**Parameters:** `building_basis*`: integer, `property_class`: string, `reclass_5yr_pct`: number, `reclass_15yr_pct`: number, `bonus_depreciation_pct`: number, `marginal_tax_rate_pct`: number  *(\* = required)*

### `schedule_e_summary`
Organize rental income and expenses into IRS Schedule E (Form 1040) lines.

Totals the expense lines and computes net income or loss. Organizer only - not tax advice;
passive-activity loss limits, QBI, and at-risk rules are not applied.

**Parameters:** `rents_received*`: number, `advertising`: number, `auto_travel`: number, `cleaning_maintenance`: number, `commissions`: number, `insurance`: number, `legal_professional`: number, `management_fees`: number, `mortgage_interest`: number, `other_interest`: number, `repairs`: number, `supplies`: number, `taxes`: number, `utilities`: number, `depreciation`: number, `other_expenses`: number  *(\* = required)*

<a id="transaction-tools"></a>
## `transaction_tools` (2 tools)

> Transaction tools: compare competing buyer offers and build a closing timeline.

### `compare_offers`
Rank multiple buyer offers by net-to-seller and terms strength.

For each offer computes net proceeds (price - concessions - commission - closing - payoff) and
a terms-strength score (financing certainty, fewer contingencies, faster close), then ranks
them and flags the highest-net and strongest-terms offers.

**Parameters:** `offers*`: array, `loan_payoff`: integer, `commission_pct`: number, `other_closing_pct`: number  *(\* = required)*

### `transaction_timeline`
Generate a closing timeline from the contract date, with optional 1031 deadlines.

Returns milestone dates (inspection, appraisal, financing, title, closing). For a 1031, adds
the strict 45-day identification and 180-day exchange deadlines from the sale date.

**Parameters:** `contract_date*`: string, `inspection_days`: integer, `appraisal_days`: integer, `financing_days`: integer, `title_days`: integer, `closing_days`: integer, `is_1031`: boolean, `relinquished_sale_date`: string/null  *(\* = required)*

<a id="valuation-tools"></a>
## `valuation_tools` (4 tools)

> Valuation tools: sale AVM, rent AVM, value range, and market comparison.

### `estimate_property_value`
Estimate the market sale value (AVM) for an address.

Returns: {address, kind:'sale', value, low, high, confidence, as_of,
source} as JSON, or a formatted card.

**Parameters:** `address*`: string, `response_format`: string  *(\* = required)*

### `estimate_rent_value`
Estimate the long-term monthly rent (AVM) for an address.

Returns: {address, kind:'rent', value, low, high, confidence, ...} JSON or card.

**Parameters:** `address*`: string, `response_format`: string  *(\* = required)*

### `get_value_range`
Return just the low/expected/high sale value band for an address (compact JSON).

Returns: {address, low, expected, high, spread_pct}.

**Parameters:** `address*`: string  *(\* = required)*

### `compare_to_market`
Compare an address's estimated value against an area's median sale price.

Combines estimate_property_value + market_stats and reports the delta.

Returns: {address, estimated_value, area, median_sale_price,
delta_vs_median, delta_pct} JSON, or a short Markdown summary.

**Parameters:** `address*`: string, `area*`: string, `response_format`: string  *(\* = required)*
