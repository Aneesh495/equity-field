"""Second interpreter for source-to-ledger verification.

The interpreter shares the validated market representation. It never imports the
execution engine and builds its own amounts and event ordering.
"""

from collections import defaultdict
from datetime import timedelta
from fractions import Fraction

from .market import token
from .storage import require


def nearest(rational):
    value = Fraction(rational)
    magnitude, remainder = divmod(abs(value.numerator), value.denominator)
    return (-1 if value < 0 else 1) * (magnitude + (remainder * 2 >= value.denominator))


def ceiling(numerator, denominator):
    return -(-numerator // denominator)


class BookAudit:
    def __init__(self, market, plan, report):
        require(market.hash == plan["market_hash"] and plan["schema"] == report["schema"] == 1,
                "portfolio universe or schema mismatch")
        self.market = market
        self.rules = plan["rules"]
        limits = {"participation_bps": (1, 2000), "half_spread_bps": (0, 400),
                  "max_impact_bps": (0, 600), "commission_ticks": (0, 10000),
                  "arrival_seconds": (1, 86400), "max_quote_age": (0, 86400), "carry_bps": (0, 1500)}
        require(set(self.rules) == set(limits), "audit policy schema mismatch")
        for key, (lower, upper) in limits.items():
            value = self.rules[key]
            require(type(value) is int and lower <= value <= upper, f"invalid audit policy {key}")
        self.plan = plan
        self.timeline = iter(report["events"])
        self.ledger = iter(report["ledger"])
        self.account = plan["initial_cash"]
        require(type(self.account) is int and 0 < self.account <= 10**14, "invalid audit opening cash")
        self.positions = {}
        self.bases = {}
        self.valuations = {}
        self.waiting = {}
        self.unique = set()
        self.settlements = []
        self.distributions = []
        self.cost = self.income = self.realized = self.interest = 0
        self.key = ""

    def consume(self, kind, **fields):
        reported = next(self.timeline, None)
        require(reported == {"kind": kind, "date": self.key, **fields},
                f"{self.key} {kind} {fields.get('id', fields.get('ref', ''))}: "
                f"{'fill terms or timestamp mismatch' if kind == 'fill' else 'event mismatch'}")

    def remove(self, oid, why):
        require(oid in self.waiting, "audit cancellation without active order")
        request, residual = self.waiting.pop(oid)
        self.consume("cancel", id=oid, sid=request["sid"], remaining=residual, reason=why)

    def corporate(self, event, index):
        sid, label, reference = event["sid"], event["kind"], event["id"]
        before = self.positions.get(sid, Fraction())
        credited, moved = 0, Fraction()
        successor = event.get("child")
        if label in {"split", "merger", "delist"}:
            for oid, (request, _) in list(self.waiting.items()):
                if request["sid"] == sid:
                    self.remove(oid, "corporate_action")
        if before:
            if label == "split":
                multiple = Fraction(event["num"], event["den"])
                self.positions[sid] = before * multiple
                previous, observed = self.valuations[sid]
                self.valuations[sid] = (max(1, nearest(previous / multiple)), observed)
            if label == "dividend":
                credited = nearest(event["cash"] * before)
                self.income += credited
                due = self.market.session_on_or_after(event["pay"])
                self.distributions.append((due, reference, credited, "dividend_payment"))
            if successor:
                moved = before * Fraction(event["num"], event["den"])
                self.positions[successor] = self.positions.get(successor, 0) + moved
                self.valuations[successor] = (event["child_mark"], self.key)
            if label == "spinoff":
                allocated = nearest(Fraction(self.bases[sid] * event["basis_bps"], 10000))
                self.bases[successor] = self.bases.get(successor, 0) + allocated
                self.bases[sid] -= allocated
                prior, observed = self.valuations[sid]
                reduction = nearest(Fraction(event["child_mark"] * event["num"], event["den"]))
                self.valuations[sid] = max(1, prior - reduction), observed
            if label in {"merger", "delist"}:
                credited = nearest(event["cash"] * before)
                due = self.market.session_on_or_after(event.get("pay", self.key))
                if due == index:
                    self.account += credited
                elif credited:
                    self.distributions.append((due, reference, credited, "terminal_payment"))
                base = self.bases.pop(sid)
                if successor:
                    total = nearest(moved * event["child_mark"]) + credited
                    cash_basis = nearest(Fraction(base * credited, total)) if total else 0
                    self.bases[successor] = self.bases.get(successor, 0) + base - cash_basis
                    base = cash_basis
                self.realized += credited - base
                del self.positions[sid], self.valuations[sid]
        self.consume("action", id=reference, sid=sid, action=label, before=str(before),
                     after=str(self.positions.get(sid, 0)), child=successor, converted=str(moved),
                     cash=credited)

    def reconcile(self, index):
        for entries in (self.settlements, self.distributions):
            for payment in tuple(entries):
                due, ref, cash, kind = payment
                if index >= due:
                    self.account += cash
                    self.consume(kind, ref=ref, due_index=due, cash=cash)
                    entries.remove(payment)

    def execute(self, phase, index):
        timestamp = self.market.sessions[self.key][0 if phase == "auction" else 1]
        taken = defaultdict(int)
        keys = sorted(self.waiting, key=lambda oid: (self.waiting[oid][0]["side"] == "buy", oid))
        for oid in keys:
            order, outstanding = self.waiting[oid]
            sid = order["sid"]
            bar = self.market.bars[self.key].get(sid)
            if order["phase"] != phase or bar is None or not self.market.active(sid, self.key):
                continue
            earliest = self.market.sessions[order["date"]][1] + timedelta(seconds=self.rules["arrival_seconds"])
            if earliest >= timestamp or bar[7] or bar[8] > self.rules["max_quote_age"]:
                continue
            reference = bar[5] if phase == "auction" else bar[3]
            volume = bar[6] if phase == "auction" else bar[4] - bar[6]
            if reference is None:
                continue
            cap = volume * self.rules["participation_bps"] // 10000
            possible = min(outstanding, cap - taken[sid])
            if possible <= 0:
                continue
            sign = 1 if order["side"] == "buy" else -1
            old_pos = self.positions.get(sid, Fraction())
            if sign < 0:
                possible = min(possible, int(old_pos))
            if not possible:
                continue

            def quote(size):
                rate = self.rules["half_spread_bps"] + ceiling(size * self.rules["max_impact_bps"], cap)
                adverse = ceiling(reference * rate, 10000)
                return max(1, reference + sign * adverse), size * self.rules["commission_ticks"]

            if sign > 0:
                size = possible
                minimum = self.rules["commission_ticks"] + reference
                if size * minimum > self.account:
                    size = self.account // minimum
                # Jump to the current tier's affordable quantity. Each jump only
                # lowers economic cost, and the first fitting tier is maximal.
                rejected = None
                while size:
                    price, fee = quote(size)
                    if size * price + fee <= self.account:
                        break
                    rejected, size = size, self.account // (price + self.rules["commission_ticks"])
                if rejected is not None:
                    lo, hi = size, rejected
                    while lo + 1 < hi:
                        trial = (lo + hi) // 2
                        p, f = quote(trial)
                        if trial * p + f <= self.account:
                            lo = trial
                        else:
                            hi = trial
                    size = lo
            else:
                size = possible
            if not size:
                continue
            price, fee = quote(size)
            signed_cash = -sign * size * price - fee
            if sign < 0 and self.account + signed_cash < 0:
                continue
            taken[sid] += size
            lag = 3 if self.key < "2017-09-05" else 2 if self.key < "2024-05-28" else 1
            due = index + lag
            receipt = f"{oid}@{self.key}"
            if sign > 0:
                self.account += signed_cash
                self.bases[sid] = self.bases.get(sid, 0) - signed_cash
            else:
                sold_basis = nearest(Fraction(self.bases[sid] * size, 1) / old_pos)
                self.bases[sid] -= sold_basis
                self.realized += signed_cash - sold_basis
                self.account += min(0, signed_cash)
            self.settlements.append((due, receipt, max(0, signed_cash), "settlement"))
            self.cost += abs(reference - price) * size + fee
            self.positions[sid] = old_pos + sign * size
            if not self.positions[sid]:
                del self.positions[sid], self.bases[sid], self.valuations[sid]
            outstanding -= size
            self.consume("fill", id=oid, sid=sid, side=order["side"], phase=phase,
                         time=timestamp.isoformat(), ref=receipt, qty=size, reference=reference,
                         price=price, fee=fee, volume=volume, due_index=due, remaining=outstanding)
            if outstanding:
                self.waiting[oid] = order, outstanding
            else:
                del self.waiting[oid]

    def check_close(self):
        points = []
        for sid in sorted(self.positions):
            bar = self.market.bars[self.key].get(sid)
            if bar is not None and not bar[7] and bar[8] <= self.rules["max_quote_age"]:
                self.valuations[sid] = bar[3], self.key
            price, date_key = self.valuations[sid]
            held = self.positions[sid]
            points.append({"sid": sid, "symbol": self.market.ticker(sid, self.key), "shares": str(held),
                           "mark": price, "mark_date": date_key, "basis": self.bases[sid],
                           "value": nearest(held * price)})
        market_value = sum(point["value"] for point in points)
        incoming = sum(row[2] for row in self.distributions)
        in_transit = sum(row[2] for row in self.settlements)
        expected = {"date": self.key, "cash": self.account, "unsettled": in_transit,
                    "receivable": incoming, "exposure": market_value, "positions": points,
                    "equity": self.account + in_transit + incoming + market_value,
                    "cost": self.cost, "income": self.income, "realized": self.realized,
                    "carry": self.interest}
        require(self.account >= 0 and next(self.ledger, None) == expected,
                f"{self.key} ledger cash, mark, equity, cost or remapping mismatch")

    def run(self):
        start, end = (self.market.index[self.plan[key]] for key in ("start", "end"))
        require(start <= end, "audit reversed playback")
        orders, cancels = defaultdict(list), defaultdict(list)
        for row in self.plan["orders"]:
            require(set(row) == {"id", "date", "sid", "side", "phase", "qty", "ttl"}, "audit order schema")
            require(start <= self.market.index[row["date"]] <= end, "audit order outside run window")
            orders[row["date"]].append(row)
        for key, oid in self.plan.get("cancels", []):
            require(start <= self.market.index[key] <= end, "audit cancel outside run window")
            cancels[key].append(oid)
        previous = None
        for index in range(start, end + 1):
            self.key = self.market.dates[index]
            for event in self.market.actions[self.key]:
                self.corporate(event, index)
            self.reconcile(index)
            if previous and self.rules["carry_bps"]:
                days = (self.market.sessions[self.key][0].date() - previous).days
                interest = nearest(Fraction(self.account * self.rules["carry_bps"] * days, 3650000))
                if interest:
                    self.account += interest
                    self.interest += interest
                    self.consume("carry", cash=interest, days=days)
            previous = self.market.sessions[self.key][0].date()
            for phase in ("auction", "regular"):
                self.execute(phase, index)
            for oid, (order, _) in list(self.waiting.items()):
                if index >= self.market.index[order["date"]] + order["ttl"]:
                    self.remove(oid, "expired")
            self.check_close()
            for oid in cancels[self.key]:
                self.remove(oid, "requested")
            for order in orders[self.key]:
                oid, sid = token(order["id"], "audit order ID"), order["sid"]
                require(oid not in self.unique and self.market.active(sid, self.key), "audit order identity")
                require(order["side"] in {"buy", "sell"} and order["phase"] in {"auction", "regular"}
                        and type(order["qty"]) is int and 0 < order["qty"] <= 10**9
                        and type(order["ttl"]) is int and 0 < order["ttl"] <= 20, "audit order terms")
                self.unique.add(oid)
                self.waiting[oid] = order, order["qty"]
                self.consume("submit", **{key: value for key, value in order.items() if key != "date"})
        sentinel = object()
        require(next(self.ledger, sentinel) is sentinel and next(self.timeline, sentinel) is sentinel,
                "unexpected trailing ledger or events")
        return {"sessions": end - start + 1, "orders": len(self.unique), "after_cost_cash": self.account}


def verify_book(market, plan, report):
    return BookAudit(market, plan, report).run()
