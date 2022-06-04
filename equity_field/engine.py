"""Deterministic close-proxy and opening-auction paper execution."""

from collections import defaultdict
from datetime import timedelta
from fractions import Fraction

from .market import quantity, round_money, shares_string, token
from .storage import require

BASE = 10_000
RULES = {"participation_bps": 100, "half_spread_bps": 4, "max_impact_bps": 12,
         "commission_ticks": 15, "arrival_seconds": 900, "max_quote_age": 120, "carry_bps": 0}


def validate_rules(rules):
    require(set(rules) == set(RULES), "unexpected execution policy fields")
    for key, limit in {"participation_bps": 2_000, "half_spread_bps": 400,
                       "max_impact_bps": 600, "commission_ticks": 10_000,
                       "arrival_seconds": 86_400, "max_quote_age": 86_400,
                       "carry_bps": 1_500}.items():
        quantity(rules[key], int(key in {"participation_bps", "arrival_seconds"}), limit, key)


def order_cost(reference, size, volume, side, rules):
    cap = max(1, volume * rules["participation_bps"] // BASE)
    impact = (size * rules["max_impact_bps"] + cap - 1) // cap
    spread = rules["half_spread_bps"] + impact
    delta = (reference * spread + BASE - 1) // BASE
    price = reference + delta if side == "buy" else max(1, reference - delta)
    fee = rules["commission_ticks"] * size
    return price, fee


class Engine:
    def __init__(self, market, cash, rules):
        self.market = market
        validate_rules(rules)
        self.rules = rules
        self.seed_cash = quantity(cash, 1, 10**14, "initial cash")
        self.cash = self.seed_cash
        self.positions = {}
        self.basis = {}
        self.marks = {}
        self.pending_cash = []
        self.payables = []
        self.terminal_receipts = set()
        self.orders = {}
        self.seen = set()
        self.income = self.carry = self.realized = self.cost = 0
        self.rows = []
        self.events = []
        self.current = None

    def log(self, kind, **fields):
        self.events.append({"date": self.current, "kind": kind, **fields})

    def submit(self, order):
        require(set(order) == {"id", "sid", "side", "phase", "date", "qty", "ttl"}, "unexpected order fields")
        sid, oid, side, phase = (order[field] for field in ("sid", "id", "side", "phase"))
        require(order["date"] == self.current, "order must be submitted at current close")
        require(oid not in self.seen and self.market.active(sid, self.current), "duplicate order or inactive security")
        require(side in {"buy", "sell"} and phase in {"auction", "regular"}, "unknown side or execution phase")
        token(oid, "order ID")
        quantity(order["qty"], 1, 1_000_000_000, "order shares")
        quantity(order["ttl"], 1, 20, "order lifetime")
        require(len(self.orders) < 10_000 and len(self.seen) < 120_000, "order capacity exceeded")
        self.seen.add(oid)
        self.orders[oid] = {**order, "remaining": order["qty"]}
        self.log("submit", **{key: value for key, value in order.items() if key != "date"})

    def cancel(self, oid, reason):
        require(oid in self.orders, "cancel references inactive order")
        order = self.orders.pop(oid)
        self.log("cancel", id=oid, sid=order["sid"], remaining=order["remaining"], reason=reason)

    def cash_event(self, item, kind):
        due, ref, value = item
        self.cash += value
        self.log(kind, ref=ref, cash=value, due_index=due)

    def apply(self, action):
        sid, kind = action["sid"], action["kind"]
        position = self.positions.get(sid, Fraction())
        cash = 0
        converted = Fraction()
        if kind in {"split", "merger", "delist"}:
            for oid, order in list(self.orders.items()):
                if order["sid"] == sid:
                    self.cancel(oid, "corporate_action")
        if kind == "split" and position:
            ratio = Fraction(action["num"], action["den"])
            self.positions[sid] *= ratio
            self.marks[sid] = (max(1, round_money(self.marks[sid][0] / ratio)), self.marks[sid][1])
        if kind == "dividend" and position:
            cash = round_money(position * action["cash"])
            self.income += cash
            self.payables.append((self.market.session_on_or_after(action["pay"]), action["id"], cash))
        if kind in {"spinoff", "merger", "delist"} and position:
            child = action.get("child")
            prior_basis = self.basis[sid]
            if child:
                converted = position * Fraction(action["num"], action["den"])
                self.positions[child] = self.positions.get(child, Fraction()) + converted
                self.marks[child] = (action["child_mark"], self.current)
            if kind == "spinoff":
                allocation = round_money(Fraction(prior_basis * action["basis_bps"], BASE))
                self.basis[sid] -= allocation
                self.basis[child] = self.basis.get(child, 0) + allocation
                parent = self.marks[sid][0] - round_money(Fraction(action["child_mark"] * action["num"], action["den"]))
                self.marks[sid] = (max(1, parent), self.marks[sid][1])
            else:
                cash = round_money(position * action["cash"])
                if cash:
                    due = self.market.session_on_or_after(action.get("pay", self.current))
                    if due == self.market.index[self.current]:
                        self.cash += cash
                    else:
                        self.payables.append((due, action["id"], cash))
                        self.terminal_receipts.add(action["id"])
                recovered = prior_basis
                if child:
                    value = round_money(converted * action["child_mark"])
                    recovered = round_money(Fraction(prior_basis * cash, cash + value)) if cash + value else 0
                    self.basis[child] = self.basis.get(child, 0) + prior_basis - recovered
                self.realized += cash - recovered
                del self.positions[sid], self.basis[sid], self.marks[sid]
        self.log("action", id=action["id"], sid=sid, action=kind, before=shares_string(position),
                 after=shares_string(self.positions.get(sid, 0)), child=action.get("child"),
                 converted=shares_string(converted), cash=cash)

    def _fill(self, order, bar, phase, used):
        opening, high, low, close, volume, auction, auction_volume, halted, age = bar
        if halted or age > self.rules["max_quote_age"]:
            return
        if phase == "auction":
            if auction is None:
                return
            reference, volume = auction, auction_volume
        else:
            reference, volume = close, volume - auction_volume
        sid, side = order["sid"], order["side"]
        capacity = volume * self.rules["participation_bps"] // BASE - used[sid]
        size = min(order["remaining"], max(0, capacity))
        if side == "sell":
            size = min(size, int(self.positions.get(sid, 0)))
        else:
            left, right = 0, size
            while left < right:
                midpoint = (left + right + 1) // 2
                price, fee = order_cost(reference, midpoint, volume, side, self.rules)
                if price * midpoint + fee <= self.cash:
                    left = midpoint
                else:
                    right = midpoint - 1
            size = left
        if not size:
            return
        price, fee = order_cost(reference, size, volume, side, self.rules)
        used[sid] += size
        self.cost += fee + abs(price - reference) * size
        settled = self.market.settlement_index(self.current)
        ref = f"{order['id']}@{self.current}"
        position = self.positions.get(sid, Fraction())
        if side == "buy":
            amount = price * size + fee
            self.cash -= amount
            self.basis[sid] = self.basis.get(sid, 0) + amount
            self.positions[sid] = position + size
            self.pending_cash.append((settled, ref, 0))
        else:
            amount = price * size - fee
            if amount < 0 and self.cash < -amount:
                used[sid] -= size
                self.cost -= fee + abs(price - reference) * size
                return
            released = round_money(self.basis[sid] * size / position)
            self.basis[sid] -= released
            self.realized += amount - released
            self.positions[sid] -= size
            self.pending_cash.append((settled, ref, max(0, amount)))
            self.cash += min(0, amount)
            if not self.positions[sid]:
                del self.positions[sid], self.basis[sid], self.marks[sid]
        order["remaining"] -= size
        stamp = self.market.sessions[self.current][phase == "regular"].isoformat()
        self.log("fill", id=order["id"], sid=sid, side=side, phase=phase, time=stamp, ref=ref,
                 qty=size, reference=reference, price=price, fee=fee, volume=volume,
                 due_index=settled, remaining=order["remaining"])
        if not order["remaining"]:
            del self.orders[order["id"]]

    def _trade_phase(self, phase):
        used = defaultdict(int)
        fill_time = self.market.sessions[self.current][phase == "regular"]
        for order in sorted(self.orders.values(), key=lambda row: (row["side"] != "sell", row["id"])):
            sid = order["sid"]
            if order["phase"] != phase or sid not in self.market.bars[self.current]:
                continue
            arrival = self.market.sessions[order["date"]][1] + timedelta(seconds=self.rules["arrival_seconds"])
            if arrival >= fill_time or not self.market.active(sid, self.current):
                continue
            self._fill(order, self.market.bars[self.current][sid], phase, used)

    def step(self, date_key):
        index = self.market.index[date_key]
        require(self.current is None or self.market.index[self.current] + 1 == index, "noncontiguous playback")
        self.current = date_key
        for action in self.market.actions[date_key]:
            self.apply(action)
        for collection, kind in ((self.pending_cash, "settlement"), (self.payables, "dividend_payment")):
            ready = [item for item in collection if item[0] <= index]
            collection[:] = [item for item in collection if item[0] > index]
            for item in ready:
                label = "terminal_payment" if kind == "dividend_payment" and item[1] in self.terminal_receipts else kind
                self.cash_event(item, label)
        if self.rows and self.rules["carry_bps"]:
            difference = (self.market.sessions[date_key][0].date() -
                          self.market.sessions[self.rows[-1]["date"]][0].date()).days
            earned = round_money(Fraction(self.cash * self.rules["carry_bps"] * difference, BASE * 365))
            if earned:
                self.cash += earned
                self.carry += earned
                self.log("carry", cash=earned, days=difference)
        for phase in ("auction", "regular"):
            self._trade_phase(phase)
        for oid, order in list(self.orders.items()):
            if index - self.market.index[order["date"]] >= order["ttl"]:
                self.cancel(oid, "expired")
        for sid in sorted(self.positions):
            bar = self.market.bars[date_key].get(sid)
            if bar and not bar[7] and bar[8] <= self.rules["max_quote_age"]:
                self.marks[sid] = (bar[3], date_key)
            require(sid in self.marks, "position missing mark")
        self.rows.append(self.snapshot())

    def snapshot(self):
        positions = []
        for sid, amount in sorted(self.positions.items()):
            mark, mark_date = self.marks[sid]
            positions.append({"sid": sid, "symbol": self.market.ticker(sid, self.current),
                              "shares": shares_string(amount), "mark": mark, "mark_date": mark_date,
                              "value": round_money(amount * mark), "basis": self.basis[sid]})
        exposure = sum(item["value"] for item in positions)
        unsettled = sum(value for _, _, value in self.pending_cash)
        receivable = sum(value for _, _, value in self.payables)
        equity = self.cash + unsettled + receivable + exposure
        return {"date": self.current, "cash": self.cash, "unsettled": unsettled,
                "receivable": receivable, "exposure": exposure, "equity": equity,
                "realized": self.realized, "income": self.income, "carry": self.carry,
                "cost": self.cost, "positions": positions}


def playback(market, plan):
    require(plan["schema"] == 1 and plan["market_hash"] == market.hash, "wrong portfolio universe")
    first, finish = (market.index[plan[field]] for field in ("start", "end"))
    require(first <= finish, "reversed run window")
    engine = Engine(market, plan["initial_cash"], plan["rules"])
    orders, cancels = defaultdict(list), defaultdict(list)
    for order in plan["orders"]:
        require(first <= market.index[order["date"]] <= finish, "order outside run window")
        orders[order["date"]].append(order)
    for current, oid in plan.get("cancels", []):
        require(first <= market.index[current] <= finish, "cancel outside run window")
        cancels[current].append(oid)
    for current in market.dates[first:finish + 1]:
        engine.step(current)
        for oid in cancels[current]:
            engine.cancel(oid, "requested")
        for order in orders[current]:
            engine.submit(order)
    return {"schema": 1, "events": engine.events, "ledger": engine.rows}
