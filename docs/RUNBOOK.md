# Reproduction and recovery

Use a clean source archive or Git checkout with the expected source commit. Run `make doctor` and `make test`. Every generated bundle stores source, Python, platform, elapsed time, mode, input hash, plan hash and run identity. Verify the release asset checksum in the download directory with `shasum -a 256 -c SHA256SUMS.txt` before unpacking.

## Walkthrough 1 · Opening auction and corporate actions

Run `make demo BUNDLE=evidence/lifecycle`, then `make verify BUNDLE=evidence/lifecycle`. Open evidence/lifecycle/report.html. At November 26, 2024 the auction fills 20 of 30 shares against a 2,000-share auction at the 1% cap. November 27 cancels the remainder and splits 20 into 40 shares. The dividend on November 29 is earned by 40 shares despite five additional shares bought that close. December 6 removes the parent and adds an exact 15/2 successor shares. The terminal account ends at 80,807,348 ticks. Trace [orders and accounting](../equity_field/engine.py) and [the second interpreter](../equity_field/audit.py).

## Walkthrough 2 · Timestamp and universe boundaries

Run `make history` and `make actions`. Read the alias rows for EF-101 and EF-303. Compare RIV before and after the original instrument changes its ticker. In the journal, search stale-entry. It expires with no fill across a stale observation and a halted session. The holiday has no session and the next close occurs at 13:00 ET. See [market validation](../equity_field/market.py) and [the witness inputs](../equity_field/fixtures.py).

## Walkthrough 3 · Research and source reproduction

Run `make holdout PROFILE=full` and `make verify BUNDLE=evidence/holdout-full`. Compare the benchmark and learned curves, then inspect fold and regime tables. Check risk comparability, grouped bounds, trial completion, exact data and model weights in research.json. Verification independently reconstructs the portfolio and deterministically retrains the research pipeline. The accounting interpreter has separate state and arithmetic, while retraining reuses the production model method. See [signal formation](../equity_field/signals.py) and [the campaign](../equity_field/campaign.py).

## Walkthrough 4 · Verification failure and recovery

Preserve a suspect bundle for diagnosis. Run `python3 -m equity_field controls evidence/lifecycle`. It constructs and removes separate mutant copies. The actual verifier rejects rehashed event, account and artifact mutations. For a bad or interrupted run, first check whether its process is still active, then choose a new output path. An interrupted writer may leave a dot-prefixed stage and lock next to its target. Remove only an abandoned stage and lock after confirming no process owns them. Never edit a published bundle in place. Reproduce from verified input and plan. See [bundle publishing and verification](../equity_field/evidence.py) and [negative controls](../equity_field/acceptance.py).

## Licensed runs

Freeze original source timestamps, local hashes, normalized market input and method as separate files. Use `make history INPUT=history.json` to validate the normalized market. Copy the output of `python3 -m equity_field method --profile full`, set the benchmark ID and dated development, validation and test windows, then freeze the method before viewing test outcomes. Run `make holdout INPUT=history.json METHOD=method.json RESEARCH=evidence/licensed`. Run `make verify BUNDLE=evidence/licensed INPUT=history.json METHOD=method.json` using the trusted files. The method remains constrained to the shipped modeling and comparison contract.

## Resource bounds

The pilot uses bounded JSON, fixed-size model features, up to 12 folds, 30 fixed configurations and bounded order lifetime. Full synthetic runs need no credentials, brokerage, network or paid data. Verify decisive evidence with the tagged source. The model persists ten-decimal epoch checkpoints. The evidence still identifies the original Python version and platform for reproduction. The release replay checks in a freshly unpacked source directory outside the checkout.
