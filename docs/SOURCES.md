# Source and dependency registry

## Historical evidence and rights

| Source | Observed scope | Use in this preview |
| --- | --- | --- |
| [CRSP U.S. Stock database](https://www.crsp.org/research__trashed/crsp-us-stock-databases/?activetab=docs) | Dated identifiers, delistings and distributions suitable for a licensed universe | Candidate. No subscription, local files or redistribution rights established |
| [NYSE Historical](https://www.nyse.com/market-data/historical), [Daily TAQ 4.3](https://www.nyse.com/publicdocs/nyse/data/Daily_TAQ_Client_Spec_v4.3.pdf) | Proprietary trades and quotes with event fields beyond daily bars | Specification reference. No market data copied |
| [NYSE hours and calendars](https://www.nyse.com/trade/hours-calendars) | Core sessions and exchange holidays | Normalization reference. The synthetic calendar is separately authored |
| [Apple Q3 2020 release](https://www.apple.com/newsroom/2020/07/apple-reports-third-quarter-results/) | $0.82 dividend payable August 13 to August 10 record holders. The 4:1 split traded adjusted on August 31 | Public corroboration of distinct record, pay and effective trade dates. No AAPL bars |
| [Twitter ending market access](https://www.sec.gov/Archives/edgar/data/876661/000087666122000890/ruleprovisionnotice.htm), [8-K timing](https://www.sec.gov/Archives/edgar/data/1418091/000119312522272772/0001193125-22-272772-index.html) | Common shares entitled to $54.20 cash after the October 27, 2022 merger and suspended before the next regular open. Later filing acceptance is distinct from those events | Isolated historical facts. No TWTR bar or earlier announcement timing inferred |
| [September 2017 T+2 rule](https://www.sec.gov/files/rules/final/2017/34-80295.pdf), [May 2024 T+1 rule](https://www.sec.gov/newsroom/press-releases/2023-29) | Regular-way settlement transition dates | Model applies dated session offsets |
| [SEC EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) | Submissions and selected XBRL facts, with publication lag | Provider reference. Join filings and facts on accession and timestamp before normalization |
| [The Probability of Backtest Overfitting](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2326253) | Multiple-model selection and backtest overfitting | Method motivation. This product implements a grouped bootstrap and multiplicity adjustment |

Only locally authored fixtures and code are included. Each delivered run stores the canonical market data and its SHA-256. For licensed imports, record the vendor, extraction date, provider version, scope, license limitations and original source byte hash in the source receipts. Retain restricted raw data and licenses outside the release. Compare provider hashes independently before accepting a licensed campaign. Dates and facts cited above are documentary checks, separate from engine fixtures.

## Original work and dependencies

| Component | Version or policy | Role and license |
| --- | --- | --- |
| Equity Field core and terminal | 0.1.0 source | Original market contract, engine, oracle, generator, model, accounting, campaign, bundle tools and frontend. MIT |
| CPython | 3.11+, package demonstrated on 3.14 | Runtime, fractions, timezone loader and JSON. PSF license |
| IANA tz database | Operating system version | New York wall time and UTC conversion. Public-domain database content |
| GNU/BSD Make, Bash, zip/unzip, SHA tools | Host distribution | Developer, package and checking commands. Packaging uses system utilities |
| Graphviz | 12+ compatible DOT renderer | Optional dev dependency for refreshing already rendered diagrams. EPL |
| Playwright Core | 1.58.2 | Browser tests only, Apache-2.0. Installed outside runtime source harness |
| Chrome | Host installed stable | Offline report viewing and packaged browser demonstration |
| GitHub Actions | checkout v4 and setup-python v5 | Hosted source checkout, runtime setup, tests, package and release staging |

Runtime includes no network service or externally fetched assets. The use of Graphviz, Actions and browser tooling is limited to authoring, verification and packaging.
