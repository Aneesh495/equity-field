# Equity Field

Equity Field is an offline, long-only U.S. equity research terminal. Replay paper orders through dated listings, fills, settlement and corporate actions. Audit the cash and share ledger independently. Compare an original probabilistic ranker against market, sector, momentum and risk-targeted passive policies.

**Preview status.** The shared full campaign uses authored 2016–2024 data. It exercises the complete experiment pipeline and establishes no historical edge. A rights-cleared, point-in-time historical universe remains open. See [acceptance status](docs/STATUS.md) and [method](docs/RESEARCH.md).

## Run it

Use Python 3.11 or newer with an IANA timezone database and Make. A current Chrome-family browser opens the report directly, without a server.

```sh
make bootstrap
make demo
make verify
open evidence/demo/report.html
make holdout PROFILE=full
make verify BUNDLE=evidence/holdout-full
open evidence/holdout-full/report.html
```

On Linux, open the HTML files through the browser's Open File action. For repeat runs, choose unused output paths with `BUNDLE`, `RESEARCH` or `ACCEPTANCE`. Evidence includes the normalized input, plan, session ledger, event journal, hashes and report. The holdout adds the frozen method, training records, the passive comparator ledger and independently reconciled inference.

Use the session field, arrows or slider to inspect dates. The chart supports one-month, three-month, one-year and entire-run views. The journal filters by date, event type and stable instrument or order ID. Research includes baseline, regime, window and dated forecast tables.

## Workflows

| Command | Purpose |
| --- | --- |
| `make doctor` | Check the Python environment and source identity |
| `make build` / `make test` | Compile modules and run domain tests |
| `make history` / `make actions` | Inspect source metadata, sessions, corporate actions and alias history |
| `make calendar` | Export the 2016–2024 NYSE core-hours reference |
| `make audit-input INPUT=history.json` | Compare sessions and report historical intake coverage before a run |
| `make run INPUT=history.json PLAN=orders.json BUNDLE=evidence/custom` | Replay supplied orders against normalized input |
| `make holdout PROFILE=quick` | Run the shorter synthetic research profile |
| `make acceptance PROFILE=full ACCEPTANCE=evidence/full` | Generate and verify lifecycle, negative and held-out evidence |
| `make bench` | Measure the witness replay and audit with raw sample times |
| `make docs` | Check the editable and rendered design documents |
| `make release` | Stage checksummed archives from a clean source commit |

See the [domain and file contract](docs/DOMAIN.md), [architecture and diagrams](docs/ARCHITECTURE.md), [source registry](docs/SOURCES.md), [reproduction and recovery](docs/RUNBOOK.md) and [release notes](docs/RELEASE.md).
