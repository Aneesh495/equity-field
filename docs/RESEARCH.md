# Frozen experiment and model card

## Workloads

The quick profile has 2019 development, 2020 validation and four later half-year tests across 2021 and 2022. The full profile has 2016–2018 development, 2019 validation and five annual tests from 2020 through 2024. The test account starts fresh after validation. Fit windows expand chronologically at fold boundaries. A training label must mature strictly before the next test begins. An earlier tested interval may enter a later fold's training data after its labels mature. Holdout windows do not overlap.

The diagnostic generator is seeded at 51721. It deliberately includes persistent latent trends, listings, terminal losses, cash distributions, changing volatility and stress periods. Consequently, performance on it measures pipeline behavior. It establishes neither a market edge nor licensed coverage. Research requires at least four years of enough supplied sessions for the configured folds, and the release criterion requires at least eight years of independently audited real data. Use `equity_field method` to inspect the versioned spec.

## Signals and the original ranker

The six model inputs are contemporaneous sector residuals of 21-session return, 63-session return, five-session reversal and realized risk, plus absolute return and the most recent available earnings growth. Neutralization fits each decision's present frame only. Corporate-action cash, ratios and terminal consideration feed daily return construction. A successor position is marked for the return leg at separation. The learning label treats subsequent terminal proceeds as cash. An unavailable historical bar is carried as a valuation and flagged in the position journal. Source gaps should be audited before any historical ROI claim.

The supervised target is whether a security beats the market proxy over the next 21 trading sessions. Logistic SGD starts from each of seeds 143, 419 and 733. Ten fixed variants change penalty, step and epochs, for 30 trained trials. The prespecified main policy averages the three m0 probabilities before ranking. Saved training evidence contains initial and final weights, each epoch's actual update count and loss, hashes of the weights and ordered samples, and last visible label index. Each epoch ends with a ten-decimal model checkpoint for replay across platforms. Brier score counts scored predictions with outcomes matured inside their own fold.

## Portfolio and comparator fairness

The learner sizes up to 12 selected names using a diagonal variance estimate shrunk 65% toward the selected median. Shrinkage damps estimation error without estimating a high-dimensional covariance matrix. An equal-weight version isolates this allocation choice. Name, sector, gross and turnover settings cap submitted target exposure or order notional. Actual weights can drift or fall short through delays, splits, partial fills and price moves.

The prespecified passive benchmark spreads equal weights over contemporaneously eligible names. Both main and passive aim for a 0.70 trailing market beta and face the same execution model, caps, capital and simulation dates. Comparability requires an absolute realized beta gap at most 0.10 and a volatility ratio between 0.75 and 1.25. Realized risk is reported because target risk can differ from realized risk. Full-risk market and sector proxies, time-series and sector momentum, reversal, lagged scores, randomized scores, shuffled score-to-member assignment, doubled costs and delayed arrival provide separate controls. Shuffling changes score association while preserving dated eligibility.

Exposure and selection effects are compared against market, sector, passive and equal-selected paths. Friction is measured on fills and stressed with doubled assumptions. Idle settled cash, realized profit, dividend income, unrealized profit and interest reconcile to after-cost gains. Mode and window reports include beta, volatility, drawdown, turnover, costs and maximum observed participation. Participation only bounds this simulated account against volume. The preview leaves cross-account capacity and queue fairness uncalibrated.

## Decisive test

Require positive after-cost total return, comparable realized risk and a positive 95% lower bound on paired cumulative log excess versus risk-targeted passive. Resample nonoverlapping calendar quarters using 2,000 seeded draws, then report the one-sided lower bound. A centered resampling p-value is reported alongside Bonferroni correction across the 30 exploratory trials. Resampling assumes comparable exchangeable quarter groups and is sensitive to any long regime dependence. Treat a failed lower bound, unmatched risk or loss as a failed criterion. Historical acceptance also requires verified license, provenance, coverage and independent reconciliation.

Tests perturb future prices and future-only members while checking that earlier features are identical. Tests reject a future-known split, as-of revisions, and adjusted inputs where raw prices are required. Licensed ingest still needs vendor time-field validation and a sample cross-check against original economic events.
