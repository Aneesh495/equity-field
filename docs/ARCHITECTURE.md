# Architecture

The command line parses a bounded market, executes a portfolio or frozen research policy, and writes a self-contained directory. The browser reads the generated report. It has no execution privileges. The second interpreter consumes orders, market observations and the recorded outcomes to reconstruct holdings, costs, cash and settlement. For research evidence, the interpreter reconstructs both the strategy and passive books. Another check recomputes paired inference from quarter-boundary equity. Research verification also trains and reruns the frozen policy.

| View | Editable source | Rendered view |
| --- | --- | --- |
| End-to-end system | [DOT](diagrams/01-system.dot) | [SVG](diagrams/01-system.svg) |
| Market ingest | [DOT](diagrams/02-ingest.dot) | [SVG](diagrams/02-ingest.svg) |
| Ticker reuse | [DOT](diagrams/03-identity.dot) | [SVG](diagrams/03-identity.svg) |
| Session processing | [DOT](diagrams/04-session.dot) | [SVG](diagrams/04-session.svg) |
| Fill sizing | [DOT](diagrams/05-execution.dot) | [SVG](diagrams/05-execution.svg) |
| Settlement | [DOT](diagrams/06-settlement.dot) | [SVG](diagrams/06-settlement.svg) |
| Corporate actions | [DOT](diagrams/07-actions.dot) | [SVG](diagrams/07-actions.svg) |
| Forecast | [DOT](diagrams/08-forecast.dot) | [SVG](diagrams/08-forecast.svg) |
| Holdout fold | [DOT](diagrams/09-fold.dot) | [SVG](diagrams/09-fold.svg) |
| Grouped inference | [DOT](diagrams/10-inference.dot) | [SVG](diagrams/10-inference.svg) |
| Evidence verification | [DOT](diagrams/11-evidence.dot) | [SVG](diagrams/11-evidence.svg) |
| Release packaging | [DOT](diagrams/12-release.dot) | [SVG](diagrams/12-release.svg) |

## Architecture decision records

### ADR 01 · Local replay, no execution connection

The requested operator needs inspectable hypothetical trades. A local Python command writes a static account terminal because a backend would add availability, auth and deployment state without advancing accounting verification. The tradeoff is that edits require a new artifact. Revisit if a collaborative review requires signed multi-user actions.

### ADR 02 · Entire normalized scope pinned by hash

Use bounded canonical JSON and an accompanying declared receipt for vendor bytes. A database could ingest larger datasets, but adds independent export and transaction consistency obligations. Clients can reproduce this version from the normalized data groups and a single canonical hash. Preflight compares the received bytes with receipt hashes and the supplied calendar with a dated reference. A verified partitioned schema is the next path for real large universes.

### ADR 03 · Stable ID and dated aliases

Keep orders and positions on stable issue IDs. A ticker can change at a session or be reused later with no portfolio transfer. Validate same-venue collisions at import, accepting distinct issues documented across venues. This requires caretaking of lifecycle metadata. A simultaneous same-venue alias outside the supported semantics fails import.

### ADR 04 · Two market execution phases

Use a future regular close as an OHLC-compatible reference and a separate explicit auction observation. Entering at a same-session low introduces look-ahead. Filling a close order from an aggregate volume is approximate, so accept only policy-limited order size and explicitly label the clock and source. Quote-level execution needs a different frozen test.

### ADR 05 · Self-financing account

Reserve purchase cash immediately and never fund with positive sale proceeds before their dated settlement. This avoids accidental margin during a rebalance. Sequential sell-before-buy execution is conservative, and it makes a sell signal with slow proceeds take time to fund new positions. Broker netting would require a separate policy.

### ADR 06 · Exact shares and integer monetary units

Use rational positions for share conversions, but integral order sizes. Money uses four decimal places. This reproduces a reverse split and share merger without silent fractional disposal. Fractional cash-in-lieu at a vendor-specific price would require a new event type.

### ADR 07 · Time-scoped feature transformation

Compute features from raw bars and action adjustments known by the session. Normalize within the contemporaneously visible sector frame. Historical rewrites, current index membership and global normalization could inject later information. Closing snapshots and boundary tests make the current feature scope observable.

### ADR 08 · Original logistic ranker

Use explicit logistic SGD instead of a larger model stack. The intended output is a probability rank, and the trial grid can reproduce updates and training hashes with bounded work. The linear function limits what the forecast can represent and the report includes simpler competing signals.

### ADR 09 · Frozen adaptive holdout

Use expanding labelled history at nonoverlapping boundaries, retaining one untouched validation phase and fixing champion configuration before test. A single static model is simpler but answers a different question from periodic retraining. Training excludes labels that cross the next evaluation boundary.

### ADR 10 · Shared risk and grouped comparison

Compare equal-weight passive names on the same dated opportunity set and use the same ex ante beta target, trading assumptions and cash constraints. Accept baseline comparability using observed beta and volatility thresholds. Calendar-quarter grouping preserves intra-quarter dependence while leaving longer regime dependency a limitation.

### ADR 11 · Independent event and report verification

An internally consistent hash could still bind a fabricated fill. A second interpreter checks the entire expected trace, including invisible missing fills, then matches each marked account. Immutable directory replacement is a separate integrity layer. The interpreters share the data contract, which leaves source semantics and data licensing to independent audit. Economic returns in the published comparator have the same verification path as the strategy.

### ADR 12 · Exact-source preview release

Publish the package only after it runs from its unpacked source archive in a clean hosted checkout. Include hashes, original reproducible inputs, witness evidence and browser captures. A private preview holds when financial and implementation floors are open. Stable promotion needs the real data gates and remaining completeness evidence.
