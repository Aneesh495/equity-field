# Acceptance status

| Requirement | Outcome | Implementation and evidence |
| --- | --- | --- |
| Licensed point-in-time universe covering 100+ eligible securities and eight years, with real corporate actions and delistings | Blocked | No authorized licensed broad history supplied. [Source registry](SOURCES.md). Synthetic coverage in holdout/research.json |
| Independent execution and accounting | Passed for declared preview | [Independent interpreter](../equity_field/audit.py), [domain tests](../tests/test_equity_field.py), verified/demo/book.json, acceptance.log |
| Three seeds, 30 informative frozen trials, nonoverlapping held-out windows, controls and stress | Passed on authored panel | [Campaign](../equity_field/campaign.py), verified/holdout/method.json, verified/holdout/research.json |
| Positive after-cost historical edge over prespecified same-risk baseline | Blocked | Needs rights-cleared true historical campaign. Numeric diagnostic criteria are preserved in research.json |
| Engine-linked interactive report | Passed for preview Chrome profiles | [Browser tests](../tools/browser.mjs), verified/browser/browser.json and actual PNG captures |
| Reject fraudulent fills, future information, incorrect identity and currency | Passed on preview controls | [Controls](../equity_field/acceptance.py), verified/controls.json and domain tests |
| Runtime and fairness studies | Passed for declared workload | [Method](RESEARCH.md), verified/bench-demo.json and verified/bench-holdout.json with raw samples and exact outputs |
| Complete historical calibration and independent data audit | Blocked | Needs source rights and data. Separate market microstructure claims require separate observations |
| Documentation, diagrams and reproductions | Passed for preview scope | [Architecture](ARCHITECTURE.md), [Runbook](RUNBOOK.md), [Domain](DOMAIN.md), [Source registry](SOURCES.md) |
| Production-size and meaningful history acceptance floors | Open | Preview scope is substantially smaller |
| Stable release | Open | Target delivery is a prerelease with a separate checksum, runnable source and redistributable preview evidence |
