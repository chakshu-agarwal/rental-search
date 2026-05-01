# Rental Property Investment Screener — Project Documentation

## 1. Project Goal

Build a data-driven tool that identifies U.S. zip codes with high rental property investment potential, optimizing for **both cash-on-cash return and medium-to-long-term appreciation**. The tool should programmatically pull data from free public APIs, score zip codes against configurable target ranges, and surface a ranked list of investment candidates.

**Target property types:** Single-family homes and small multi-family (2–4 units).
**Geographic scope:** Nationwide, filtered down through a 7-layer screening model.
**User:** Individual investor (not institutional), managing remotely from the Bay Area.

---

## 2. The 7-Layer Screening Model

Through research and iterative refinement, we arrived at a layered screening framework. The critical insight was that **sequential binary filters (the original approach) create compounding bias** — filtering first on population growth and low property tax systematically eliminates Midwest/Rust Belt cash-flow markets (Cleveland, Detroit, Indianapolis, Pittsburgh) that consistently produce the highest rent-to-price ratios nationally. The fix: a **weighted scoring model with target range bands**, where each variable scores 100 inside its ideal range and decays linearly outside.

### Layer 1: Regulatory Screen (Binary Exclusion)
**What it does:** Exclude states with rent control or hostile eviction frameworks before scoring.
**Pre-excluded states:** CA, NY, OR, NJ, MD, DC, MN, ME
**Why it's binary, not scored:** Regulatory environment is a structural constraint, not a spectrum. Texas allows 3-day eviction notice (21–30 day resolution). New York can take months. Oregon caps rent increases at 7% + CPI. These fundamentally change the investment calculus.
**Data source:** Manual classification from NCSL, Nolo, state statutes. No single structured database exists.
**Key nuance:** This should be user-configurable. Some investors are comfortable with moderate regulation if fundamentals are strong enough.

### Layer 2: Primary Screen — Rent-to-Price Ratio & Vacancy Rate
**Why these lead:** Rent-to-price ratio correlates at **0.85 with actual cash flow** (BiggerPockets analysis). It directly answers the foundational question: can rent cover the mortgage? Vacancy rate is the most directly observable supply-demand signal.

| Variable | Ideal Range | Scoring Range | Default Weight | Research Basis |
|----------|------------|---------------|----------------|----------------|
| Rent-to-Price % | 0.8–1.0% | 0.3–1.6% | 25 | 0.8–1.0% is the balanced sweet spot. Above 1.0% = pure cash-flow (typically low appreciation). Below 0.65% = appreciation play requiring negative monthly cash flow. The 1% rule (monthly rent ≥ 1% of price) is increasingly hard to achieve — BiggerPockets' top cash-flow city Peoria IL only hits 0.78%. |
| Vacancy Rate | 3–5% | 1–14% | 14 | National average ~7.1% (Q1 2025). 3–5% = tight market with pricing power and tenant quality. Below 3% can trigger regulatory backlash (rent control proposals). Above 10% signals oversupply or economic distress. |

### Layer 3: Demand Validation — Job Growth
| Variable | Ideal Range | Scoring Range | Default Weight | Research Basis |
|----------|------------|---------------|----------------|----------------|
| Job Growth (YoY %) | 2–5% | -2–6% | 18 | More predictive than population growth. Jobs create income → income pays rent → employment growth sustains demand. Invitation Homes, American Homes 4 Rent, and Pretium all cite employment growth as primary screening factor. Population follows jobs, not the other way around. |

### Layer 4: Supply Risk — Construction Permits
| Variable | Ideal Range | Scoring Range | Default Weight | Research Basis |
|----------|------------|---------------|----------------|----------------|
| Permit Growth (YoY %) | -2–4% | -5–15% | 10 | Without supply data, demand-side variables become misleading. Austin hit 10.2% vacancy after builders overresponded to migration. MarketStadium classifies high-permit markets (NYC, Dallas, Miami, Austin, Atlanta, Phoenix) as "Oversupply Risk Zone." Low-permit markets (Detroit, Baltimore, Cleveland, Memphis) are "Stable/Undersupplied." |

### Layer 5: Cost Modeling — Total Operating Costs
| Variable | Ideal Range | Scoring Range | Default Weight | Research Basis |
|----------|------------|---------------|----------------|----------------|
| Operating Cost % (of gross rent) | 20–38% | 15–60% | 12 | Computed as: (property_tax + insurance + 1% maintenance) / annual_rent × 100. This replaces isolated property-tax filtering, which introduces serious bias. Cook County IL (highest tax at 1.78%) projects 9.8% rental yield. Low-tax states often offset with higher insurance or underfunded services. Florida's insurance crisis makes otherwise attractive markets unworkable. |

### Layer 6: Upside Assessment — Population Growth & Rent Headroom
| Variable | Ideal Range | Scoring Range | Default Weight | Research Basis |
|----------|------------|---------------|----------------|----------------|
| Population Growth (%) | 0.5–3% | -2–4% | 6 | Genuinely predictive but overrated as primary screen. Census ACS data lags 1–3 years — by the time it confirms growth, prices adjusted. Some best rental markets have flat/declining populations. Demoted from primary filter to upside signal. |
| Rent-to-Income % | 18–27% | 12–40% | 7 | HUD defines "cost-burdened" at 30%+. If rents already consume 35%+ of median income, further growth is constrained. This is the tenant-side complement to rent-to-price: can rents keep growing? Below 25% = meaningful headroom. |

### Layer 7: Qualitative Overlay
| Variable | Ideal Range | Scoring Range | Default Weight | Research Basis |
|----------|------------|---------------|----------------|----------------|
| School Rating (1–10) | 5–7 | 1–10 | 5 | Brookings found housing costs 2.4x higher near high-scoring schools. But for investment value, moderate districts (5–7) offer better entry costs with appreciation upside if district improves. Top districts (8–10) are already priced in. Matters more for SFR than multifamily. |
| Disaster Risk (0–100) | 0–25 | 0–100 | 3 | CBO and NBER document massive premium increases in climate-exposed areas. Florida insurance can exceed property tax savings. FEMA NRI provides composite scores across 18 hazard types. |

---

## 3. Scoring Mechanics

### Band Scoring (Not Linear)
Each variable uses **band scoring**, not simple linear normalization:
- Value inside ideal range → score 100
- Value outside ideal range → score decays linearly toward 0 as it approaches the scoring boundary
- Values beyond the scoring boundary → score 0

```
Score = 100                           if idealMin ≤ value ≤ idealMax
Score = 100 × (1 - (idealMin - value) / (idealMin - scoreMin))   if value < idealMin
Score = 100 × (1 - (value - idealMax) / (scoreMax - idealMax))   if value > idealMax
```

### Composite Score
```
compositeScore = Σ(variableScore_i × weight_i) / Σ(weight_i)
```

This is intentionally a weighted average (not a sum) so that adding/removing variables doesn't change the score scale. Scores always range 0–100.

### Why This Is Better Than Sequential Filtering
The original hypothesis — "filter by population growth → filter by low property tax → score the rest" — creates compounding selection bias:
- Step 1 eliminates the entire Midwest/Rust Belt cash-flow universe
- Step 2 further excludes the remaining Northeast/Midwest
- Survivors are overwhelmingly Sunbelt: TX, FL, AZ, GA, TN, NC
- These are the most institutionally competitive markets (Invitation Homes owns 25% of Atlanta SFR, 21% of Jacksonville)

The weighted scoring model evaluates all variables simultaneously, letting a market with negative population growth but exceptional rent-to-price ratio (like Cleveland at 0.98%) still rank highly.

---

## 4. Variables That Were Considered and Rejected or Demoted

| Variable | Status | Reasoning |
|----------|--------|-----------|
| Property tax rate (as standalone filter) | **Demoted** → folded into Operating Cost % | Filtering on it introduces Sunbelt bias. High-tax markets can still have strong yields. |
| Rent/home price appreciation trends | **Demoted** → context only, not scored | NBER found rent growth rates are "not serially correlated beyond a yearly horizon." Origin Investments' ML models showed naive trend extrapolation was misleading. Focus on drivers, not trend lines. |
| Rental-to-owner ratio | **Retained as display metric** | Useful context (35–55% renter = healthy rental infrastructure) but not directly scored. Above 60% can signal distress. |
| Crime rate | **Demoted** → display only | FBI NIBRS data is collected by agency, not geography — mapping to zip codes requires imperfect crosswalks. Important for property-level due diligence but noisy at the zip-code screening level. |
| Economic diversity (HHI) | **Not yet implemented** | Valuable but complex to compute. Requires NAICS-level employment breakdowns from QCEW and computing a Herfindahl-Hirschman Index. Flags single-employer risk (Detroit/auto, Houston/oil). Should be a Phase 2 addition. |
| Cap rate | **Computed, not input** | Derived from rent-to-price and operating costs. Displayed in expanded zip detail but not independently scored. |
| Cost of capital / interest rates | **Not zip-level** | Mortgage rates are national/regional, not zip-specific. Matters for deal-level underwriting but not market screening. |

---

## 5. Data Sources & API Architecture

### Source-by-Source Technical Details

#### Census ACS (American Community Survey) — PRIMARY DEMOGRAPHIC SOURCE
- **API:** True REST API with JSON responses
- **Base URL:** `https://api.census.gov/data/{year}/acs/acs5`
- **Auth:** Free API key from `https://api.census.gov/data/key_signup.html`
- **Rate limits:** 500 queries/day without key; lifted with key. 50 variables per request.
- **CORS:** ✅ Sends `Access-Control-Allow-Origin: *` — works directly from browser
- **Granularity:** ZCTA (zip code tabulation area) level
- **Latency:** 5-year estimates lag ~2–3 years. 2020–2024 estimates released Jan 29, 2026.
- **Key variables:**

| Metric | ACS Variable Code |
|--------|------------------|
| Total population | B01003_001E |
| Median household income | B19013_001E |
| Owner-occupied units | B25003_002E |
| Renter-occupied units | B25003_003E |
| Total housing units | B25002_001E |
| Vacant units | B25002_003E |
| Median gross rent | B25064_001E |
| Median home value | B25077_001E |

- **Computed fields:** vacancy_rate = B25002_003E / B25002_001E; renter_pct = B25003_003E / (B25003_002E + B25003_003E); population_change requires querying two vintage years and differencing.
- **Query pattern:** `?get=NAME,{vars}&for=zip+code+tabulation+area:*&in=state:{fips}&key={key}`. Must query state by state for all ZCTAs.

#### Zillow ZORI & ZHVI — PRIMARY RENT & HOME VALUE SOURCE
- **API:** ❌ No API. Public API fully deprecated by 2024.
- **Access:** CSV download only from `files.zillowstatic.com`
- **Auth:** None required
- **CORS:** ❌ Likely blocked
- **Granularity:** Zip code level
- **Update frequency:** Monthly (16th of each month)
- **Download URLs:**
  ```
  ZHVI: https://files.zillowstatic.com/research/public_csvs/zhvi/Zip_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv
  ZORI: https://files.zillowstatic.com/research/public_csvs/zori/Zip_zori_uc_sfrcondomfr_sm_month.csv
  ```
- **Format:** Geographic columns (RegionID, RegionName/ZIP, StateName, City, Metro, CountyName) + monthly time-series columns (2015-01-31 through present) with dollar values
- **Caveat:** Zillow warns CSV paths occasionally change. URLs need periodic verification.
- **File sizes:** Several MB each at zip level
- **Key derived fields:** rent_to_price = ZORI / ZHVI; YoY appreciation from time-series columns

#### BLS QCEW (Quarterly Census of Employment and Wages) — EMPLOYMENT DATA
- **API:** REST-like URL scheme returning CSV (not JSON)
- **Base URL:** `https://data.bls.gov/cew/data/api/{year}/{quarter}/area/{FIPS}.csv`
- **Auth:** None for CSV endpoints. BLS Public Data API v2 needs free key from `https://data.bls.gov/registrationEngine/`
- **Rate limits:** Undocumented for CSV; v2 API has 500 queries/day with key, 50 requests/10 seconds
- **CORS:** ❌ Likely blocked
- **Granularity:** County (FIPS) level — needs zip-to-county crosswalk
- **Update frequency:** Quarterly, ~6 month lag
- **Key design detail:** CSV includes **pre-calculated year-over-year change fields** (`oty_month1_emplvl_pct_chg`), eliminating need to compute job growth yourself
- **Bulk download:** Annual single-file available at `https://data.bls.gov/cew/data/files/{year}/csv/{year}_annual_singlefile.zip` (large file, ~200MB)
- **Filter criteria for screening:** industry_code="10" (all industries), own_code=0 (all ownership), agglvl_code=70 (county level)

#### HUD Fair Market Rents — SECTION 8 RENT BENCHMARKS
- **API:** ✅ True REST API returning JSON
- **Base URL:** `https://www.huduser.gov/hudapi/public/fmr`
- **Auth:** Bearer token in Authorization header. Free registration at `https://www.huduser.gov/hudapi/public/register`
- **Rate limits:** 60 requests/minute
- **CORS:** ❌ Almost certainly blocked (Bearer token triggers preflight; HUD unlikely to return CORS headers)
- **Granularity:** Zip code level (when metro uses Small Area FMRs, `smallarea_status: "1"`)
- **Endpoints:** `/fmr/data/{entityid}`, `/fmr/statedata/{statecode}`, `/fmr/listMetroAreas`, `/fmr/listCounties/{stateid}`
- **Security concern:** Token must NOT be exposed in frontend code → requires backend proxy

#### FHFA House Price Index — APPRECIATION TRENDS
- **API:** ❌ No REST API
- **Access:** Direct downloads at stable URLs, no auth
- **CORS:** Unknown (likely no, but files are static)
- **Granularity:** 5-digit ZIP code, county, census tract, 3-digit ZIP
- **Download URLs:**
  ```
  Master CSV:  https://www.fhfa.gov/hpi/download/monthly/hpi_master.csv
  5-digit ZIP: https://www.fhfa.gov/hpi/download/annual/hpi_at_zip5.xlsx
  County:      https://www.fhfa.gov/hpi/download/annual/hpi_at_county.xlsx
  ```
- **Formats:** CSV, JSON, XML, even SQL

#### FEMA National Risk Index — DISASTER RISK
- **API:** ❌ No REST API
- **Access:** Bulk downloads (CSV, Geodatabase, Shapefile) from `https://hazards.fema.gov/nri/data-resources`
- **Granularity:** Census tract and county
- **Current version:** v1.20 (December 2025), covering 18 natural hazard types
- **File sizes:** 39–411 MB compressed
- **Key fields:** RISK_SCORE (composite), RISK_RATNG (text rating), EAL_SCORE (expected annual loss), SOVI_SCORE (social vulnerability)

#### Census Building Permits Survey — CONSTRUCTION SUPPLY
- **API:** ❌ No queryable API
- **Access:** Excel files from `https://www.census.gov/construction/bps/`
- **Granularity:** County and place level, monthly and annual
- **Alternative:** FRED API carries some building permit series (e.g., national `PERMIT`, metro-level) as a more programmatic route

#### FRED (Federal Reserve Economic Data) — AGGREGATOR
- **API:** ✅ True REST API returning JSON
- **Base URL:** `https://api.stlouisfed.org/fred/`
- **Auth:** Free API key from `https://fred.stlouisfed.org/docs/api/api_key.html`
- **Rate limits:** 120 requests/minute
- **CORS:** ❌ Likely blocked
- **Value:** 4,445+ real estate series including Case-Shiller indices, mortgage rates, housing starts, building permits, rental vacancy rates, FHFA HPI data. Many at metro and state level. Useful aggregator for data that's otherwise only in Excel files.

#### Redfin Data Center — MARKET ACTIVITY METRICS
- **API:** ❌ No official API
- **Access:** TSV files on AWS S3, no auth
- **Download URLs:**
  ```
  Zip: https://redfin-public-data.s3.us-west-2.amazonaws.com/redfin_market_tracker/zip_code_market_tracker.tsv000.gz
  County: https://redfin-public-data.s3.us-west-2.amazonaws.com/redfin_market_tracker/county_market_tracker.tsv000.gz
  ```
- **Size:** Zip-level file is ~6.6M+ rows, 50+ columns
- **Key fields:** Median sale price, inventory, days on market, price-per-sqft
- **Update frequency:** Weekly

#### GreatSchools — SCHOOL RATINGS
- **API:** ✅ REST API (NearbySchools API v2)
- **Base URL:** `https://gs-api.greatschools.org/`
- **Auth:** API key via `x-api-key` header
- **Rate limits:** 10 req/s sustained, 20 burst
- **Cost:** 💰 **PAID** — $52.50/month for directory only; $97.50/month for quality bands; Enterprise for 1–10 numerical ratings
- **Free alternatives:** NCES Common Core of Data (school directories, no quality ratings), SchoolDigger.com

#### Other Useful Sources
- **DataUSA.io** (`https://api.datausa.io/tesseract/`): Free, no key, likely CORS-friendly. Pre-aggregated Census ACS data at county/state/MSA levels.
- **RentCast** (`https://developers.rentcast.io/`): 50 free calls/month for property-level rent estimates by ZIP.
- **Socrata/SODA APIs:** Free, CORS-friendly. City-level datasets (permits, assessments, violations).

### Zip-to-County Crosswalk
Many data sources (BLS, FEMA) are county-level while the tool operates at zip level. The Census provides a ZCTA-to-county relationship file:
```
https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/tab20_zcta520_county20_natl.txt
```
Pipe-delimited. Use primary county (highest area overlap via `AREALAND_PART` field).

---

## 6. Recommended Architecture

### Three-Tier Approach

```
┌─────────────────────────────────────────────────┐
│                  REACT FRONTEND                  │
│  - Scoring engine (band scoring, weights)        │
│  - Target range controls                         │
│  - Results table with sort/expand/edit            │
│  - CSV upload fallback                            │
│  - Direct Census ACS calls (CORS-friendly)       │
└────────────────────┬────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────┐
│           SERVERLESS BACKEND PROXY               │
│  (Vercel/Netlify/Cloudflare functions)           │
│  - HUD FMR API (hides Bearer token)              │
│  - FRED API (hides API key)                      │
│  - BLS QCEW API (CSV→JSON transform)             │
│  - Response caching (most data updates monthly)  │
│  - GreatSchools API (if using paid tier)          │
└────────────────────┬────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────┐
│            PERIODIC ETL / DATA PIPELINE          │
│  (Python script on cron, or manual trigger)      │
│  - Zillow ZORI/ZHVI CSV downloads                │
│  - Redfin TSV downloads (large files)            │
│  - FHFA HPI Excel/CSV downloads                  │
│  - FEMA NRI bulk download                         │
│  - Census Building Permits Excel                 │
│  - Merge on zip/county → output JSON or DB       │
└─────────────────────────────────────────────────┘
```

### CORS Classification

| Tier | Source | Why |
|------|--------|-----|
| **Direct browser** | Census ACS, DataUSA.io, Socrata | CORS-friendly, JSON responses, key in query param |
| **Backend proxy** | FRED, HUD FMR, BLS QCEW, GreatSchools | CORS blocked and/or API keys must stay server-side |
| **ETL/preprocessing** | Zillow, Redfin, FHFA, FEMA, Building Permits | CSV/Excel/TSV download only; large files |

### Data Refresh Cadence

| Frequency | Sources |
|-----------|---------|
| Monthly | Zillow ZORI/ZHVI (16th), Census Building Permits |
| Quarterly | BLS QCEW (~6 month lag) |
| Annually | Census ACS (5-yr, ~2yr lag), HUD FMRs, FHFA HPI, FEMA NRI, GreatSchools |
| Weekly | Redfin market tracker |
| As needed | Insurance quotes (no public API), state regulatory changes |

---

## 7. Known Challenges & Open Questions

### Data Gaps
1. **Insurance costs:** No standardized public API or dataset at scale. State-level averages exist but variation within states is enormous (coastal FL vs. inland FL). The Python script uses rough state averages as proxies. Ideally, integrate with an insurance quoting API or allow manual override per zip.
2. **Crime data:** FBI NIBRS is collected by agency, not geography. Mapping to zip codes requires imperfect crosswalks. Consider using city-level data from Socrata portals or skipping at the screening level.
3. **School ratings at zip level:** GreatSchools is paid for numerical ratings. Free alternative: NCES data gives school locations but no quality scores. May need to aggregate school-level data to zip level spatially.
4. **Economic diversity (HHI):** Not yet implemented. Requires NAICS-level employment breakdowns from QCEW and computing Herfindahl-Hirschman Index per county.

### Methodological Tensions
1. **Cash flow vs. appreciation is an irreducible tradeoff.** Markets with best cash flow (Midwest/Rust Belt) have weakest appreciation. Markets with strongest appreciation (Sunbelt/coastal) have weakest cash flow. The tool surfaces this tension but can't resolve it — the user needs to decide where on the spectrum each investment falls.
2. **Census ACS lag.** 5-year estimates are methodologically strong but 2–3 years old by the time they're released. Fast-growing markets may have already shifted. Zillow data is more current (monthly) but covers fewer variables.
3. **Rent-to-price ratio can be misleading at extremes.** Detroit at 1.12% rent-to-price looks incredible on paper but comes with high vacancy (8.1%), crime, and tenant quality challenges. The band-scoring model partially addresses this by penalizing vacancy, but property-level due diligence remains essential.
4. **Institutional competition.** Invitation Homes, American Homes 4 Rent, and Pretium own 15–25% of SFR stock in major Sunbelt markets. Individual investors screening into these same markets face compressed yields and bidding competition. The tool doesn't currently flag institutional concentration.

### UX/Tool Issues from V1 (Resolved in V2)
1. **V1 only had weight sliders, not target range controls.** Users could say "vacancy matters a lot" but couldn't say "I want vacancy between 3–5%." V2 adds dual-slider range bands per variable.
2. **V1 required manual CSV creation and merging.** V2 includes a Python data pipeline script and documents the path to a fully programmatic solution.
3. **Seed data was too small.** V2 has 47 zip codes across Midwest cash-flow markets, Sunbelt appreciation markets, and edge cases (Austin at 10.2% vacancy, Miami with $4,200 insurance, Detroit with 1.12% rent-to-price but high risk).

### Phase 2 Candidates
- Economic diversity index (HHI from QCEW NAICS data)
- Institutional ownership concentration by market
- Property stock age distribution (from Census ACS year-built data)
- Section 8 voucher acceptance rates (from HUD)
- Walkability/transit scores (Walk Score API — paid)
- Mortgage payment calculator integrated into expanded zip view
- Portfolio-level analysis (diversification across markets)
- Map visualization of scored zip codes

---

## 8. The 1% and 2% Rules — Context

The **1% rule** (monthly rent ≥ 1% of purchase price = 12% gross annual yield) is increasingly hard to achieve in growing markets. National median home prices rose from ~$270K (2020) to $400K+ (2024) while rents grew but not proportionally. Markets still near or above 1% cluster overwhelmingly in the Rust Belt: Cleveland, Detroit, Indianapolis, Milwaukee, Pittsburgh, Memphis. Of BiggerPockets' top 25 cash-flow markets, 16 are in MI, OH, IN, and PA.

The **2% rule** is effectively obsolete. Properties achieving 2% typically involve low-income neighborhoods, high vacancy risk, and deferred maintenance.

**Modern benchmarks:** Pre-2022 consensus was 8–12% cash-on-cash return. Current rate environment: 6–8% is solid in competitive Tier 2 markets, 8–12% achievable in secondary/Midwest markets. National SFR cap rates have climbed to 7.3% (194bp increase since 2021).

---

## 9. What Institutional Investors Screen For

Invitation Homes (86,139 homes, largest public SFR REIT) and peers converge on a consistent hierarchy:

1. **Job growth and economic fundamentals** (first)
2. **Supply constraints and barriers to entry** (second)
3. **Rent growth potential and affordability dynamics** (third)
4. **Operational density** — clustering homes for management efficiency (fourth)
5. **Property-level yields and condition** (fifth)

Population growth matters but ranks below employment. Property tax is a cost input in underwriting, never a screening filter. Insurance, regulatory environment, and disaster exposure have all risen in screening priority since 2020.

American Homes 4 Rent has shifted to build-to-rent (92% of Q3 2025 acquisitions from in-house builder) — signaling that scatter-site acquisition at acceptable yields has become difficult in their target markets.

---

## 10. Files Produced

| File | Purpose |
|------|---------|
| `rental-screener.jsx` | React frontend — scoring engine, target range controls, results table, CSV upload |
| `fetch_rental_data.py` | Python data pipeline — pulls Census, Zillow, BLS, HUD, FHFA, FEMA; merges on zip; outputs CSV |
| This document | Full project context for handoff to Claude Code |

### Running the Python Pipeline
```bash
pip install pandas requests tqdm
python fetch_rental_data.py \
  --census-key YOUR_CENSUS_KEY \
  --hud-token YOUR_HUD_TOKEN \
  --output rental_screening_data.csv

# Optional flags:
#   --skip-bls    Skip BLS QCEW (large download)
#   --skip-fema   Skip FEMA NRI (large download)
```

### Free API Keys Needed
- **Census:** https://api.census.gov/data/key_signup.html
- **HUD:** https://www.huduser.gov/hudapi/public/register
- **FRED (optional):** https://fred.stlouisfed.org/docs/api/api_key.html
