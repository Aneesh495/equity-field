# Domain and file contract

## Run scope

The engine accepts regular-hours U.S. cash equities in USD with a close-based regular-session model and separately declared opening auction observations. Each session explicitly declares New York wall time. Its opening is 09:30 and its close is 13:00 or 16:00. Holidays are absent from the calendar. Supply the intended venue calendar and all required dates when normalizing real data. The authored generator is separate from the 2016–2024 NYSE cash-equity core-hours reference. Intake can compare their session lists and flag discrepancies. The reference covers full-day closures and early closes. It does not model intraday pauses or overnight sessions.

A regular order placed at close is eligible for a later session's close proxy if it arrives strictly before that close. Auctions use a separate price and matched-volume observation. The daily volume available to the regular model excludes reported opening auction volume. Both are aggregate participation limits across this account's pending orders in the same phase. Sells precede buys within a phase. Order ID breaks ties. A stale or halted observation cannot execute.

The default cap is 1% of phase volume, the half-spread is 4 basis points, the impact surcharge grows linearly through 12 basis points at the participation limit, and commission is USD 0.0015 per share. Costs are adverse to the observed reference. The modeled effective price may be beyond the raw range by the charged friction. A daily aggregate reveals no queue, intrabar spread, trade sequence or routing choice. Fill timestamps denote modeled execution points, with volume available as a simulation capacity observation at that point. Taxes, rebates, margin, borrow and netted cross-account buying power are absent.

## Input schema 1

A canonical JSON object has `schema`, `kind` (synthetic or licensed), `currency` (USD), `price_basis` (raw), `timezone` (America/New_York), `sources`, `sessions`, `instruments`, `bars`, `actions` and optional `fundamentals`. Keys and numbers are validated. A file is bounded to 96 MB and 500,000 bars. Large vendor data must be normalized into reproducible smaller scopes.

- A source includes `origin`, `rights`, `scope` and, for licensed inputs, a lowercase SHA-256 of the source bytes. This receipt is declarative. The normalized input itself is hashed and can be matched to an externally supplied trusted copy.
- A session is `[date, open_ET, close_ET]`. Dates use ISO format. Trading times and observations have an explicit relationship to the session.
- An instrument includes stable `id`, `venue`, `currency`, `listed`, nullable `delisted`, timezone-aware `known`, `sector`, `role` and `aliases`. Listing intervals and aliases are half-open. Roles are equity, market or sector. An alias is `[ticker, first_date, exclusive_end_or_null]`. Same-venue reused tickers need disjoint intervals. A cross-venue trade uses the stable ID. This version treats the supplied sector as a time-invariant historical classification and expects the user to document that choice.
- A bar is `[date, id, open_ticks, high_ticks, low_ticks, close_ticks, volume_shares, auction_ticks_or_null, auction_shares, halted, quote_age_seconds]`. Whole-session halts carry zero volume. The daily close is observable at the regular close. A missing bar produces no fill and retains any existing mark.
- A fundamental record is `[id, field, period_end, publicly_available_at, scaled_integer]`. Availability must use an offset. Use the public dissemination time, including delay when appropriate. Later releases replace the period's earlier value only after their timestamps.
- An action includes `id`, `sid`, `date`, `kind`, `known` and event fields. The supported normalized form requires action metadata available by the effective session opening. Facts first sourced afterward require a better timestamp source or exclusion from this profile. Historical source metadata in the registry keeps those cases visible.

## Action treatment

| Kind | Fields | Accounting |
| --- | --- | --- |
| Split or reverse split | num, den | Scale exact shares and inverse-scale last price. Cancel unresolved pre-event orders. |
| Dividend | cash, record, pay | Accrue entitlement on ex-date using prior holdings. Credit cash on first supplied session at or after pay date. |
| Symbol | symbol | Keep positions keyed by ID. Use the new alias only from the dated boundary. |
| Spin-off | child, num, den, child_mark, basis_bps | Allocate exact child shares and the specified proportion of basis. Calculate a residual parent mark until refreshed. |
| Merger | cash, optional pay, optional child with num, den, child_mark | Remove old holdings, post cash or receivable, and transfer residual basis to exact child shares. |
| Delist | cash, optional pay | Remove the instrument and record explicit terminal consideration including zero. |

Prices and cash use 1/10,000 USD ticks. Arithmetic uses integer money and rational corporate-action quantities. Round monetary fractions to the nearest tick, ties away from zero. Orders contain whole shares. Fractional remainders stay marked until a later conversion or terminal treatment. Cash basis is weighted average for paper attribution. When a merger includes shares and cash, recover the fraction of basis proportional to the cash leg's share of consideration. End equity is settled cash plus unsettled sales, receivables and open positions. Buying cash is reserved immediately. Positive sale proceeds wait for the ordinary settlement lag. The supplied calendar determines business sessions. Dated lags are T+3 before September 5, 2017, T+2 until May 28, 2024, and T+1 thereafter. Links to the SEC rules are in the [source registry](SOURCES.md).

## Order plan schema 1

Use the normalized `market_hash` printed by history. Include `schema`, `start`, `end`, `initial_cash`, `rules`, `orders` and optional `cancels`. Get a complete sample and rule keys from the demo's plan.json. An order has `id`, `sid`, `side`, `phase`, `date`, `qty` and `ttl`. Lifetime counts following trading sessions. Requests that remain unfilled at the end remain open in the event history. A requested cancellation pairs a session and existing order ID, effective at that session's close after fills. Activity occurs in this sequence: corporate actions, settlements and payable cash, accrued interest, opening auction, close proxy, expiry, closing marks and new decisions.

## Durability and precision

The JSON codec rejects duplicate keys, non-finite constants and oversized files. Evidence files are staged beside their destination, then renamed as a unit. Same-path writers are excluded. The verifier pins input, plan, artifacts and optional release commit. Browser money is formatted to cents for display. Exact source quantities and money stay in the ledger.
