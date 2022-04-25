# Design proof

The first product path runs offline. A submitted order crosses a future session boundary, fills against a declared observation, settles on trading sessions and survives a split, dividend and terminal event. It produces an inspectable ledger and a browser report from the same immutable input. The row format accepts licensed normalized data with explicit rights and source hashes.

A fresh ledger from event inputs beats a mutable database for the first release. It keeps verification independent of migrations and makes interrupted writes recoverable. Each run stages complete files and publishes a manifest last. Readers must match the artifact set and hashes. Publishing into an existing run fails. A data set too large for bounded local replay would justify partitioned event storage and checkpoint proofs.

Decisive checks cover dated eligibility, adverse and delayed fills, settled-cash financing, event ordering, exact share remapping and tick-level equity. The acceptance workload must reject rehashed mutations through the actual independent interpreter. A generated calendar/security panel is a diagnostic only. A licensed campaign needs its own frozen plan and consent to use the data. This design has no network execution or brokerage path.
