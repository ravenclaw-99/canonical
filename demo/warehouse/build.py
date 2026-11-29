#!/usr/bin/env python3
"""Build Lumen's demo warehouse: a small, fake, fully reproducible copy of the company's data.

    python3 demo/warehouse/build.py            (from the repo root; about 20 seconds)

It writes one SQLite file per warehouse schema into demo/warehouse/build/ (ignored by Git), so a
query can say `analytics.fct_arr_daily` exactly as it would in Snowflake. Query it with
demo/warehouse/query.py. Every row is generated from a fixed seed: the same build gives the same
numbers on every machine. Lumen and every customer in it are fictional.

What's in it
    analytics.stg_stripe__subscriptions_daily   one row per Stripe subscription per day
    analytics.fct_arr_daily                     materialized from the June version of query.fct-arr-daily
    analytics.fct_nrr_monthly_v2                the November rebuild of NRR (lumen/data-pipelines#412)
    analytics.fct_signup_funnel                 one row per trial account
    raw_stripe.customers / subscriptions / subscription_items / invoices / discounts  (customers carry the billing address)
    raw_salesforce.accounts / opportunities     sales-assisted (annual) customers only
    raw_pigment.plan_lines                      nightly export of the planning model
    raw_netsuite.vendors / vendor_bills         accounts payable
    raw_events.tracks                           product events for trial accounts

The traps the demo is built around. In each one, the fact that decides the right answer is in
Lumen's knowledge base (examples/lumen), not in the data.
    Finance  Acme Logistics signed Lumen's first "Launch Program" contract on 2026-10-14: the
             Automations add-on, $216K a year, the first 3 months free. Billing ops set it up as an
             active Stripe subscription with a 100%-off coupon, and Salesforce only points to the
             order form. Every modeled table counts it from day one, so October NRR reads 105.9%.
             Lumen's ARR definition excludes free months, which gives 102.5%. Separately, the
             planning model's "ARR" line includes one-time implementation fees (x12), so comparing
             it with actual ARR makes Lumen look behind plan when it's ahead.
    BizOps   Snowflake and Datadog are bought through AWS Marketplace, so accounts payable shows one
             "Amazon Web Services" bill and the old Snowflake and Datadog vendors look inactive.
             Contract renewal dates and notice periods live in the vendor register, not in AP.
    Product  Lumen's activation definition needs a second person: 3+ runs by 2+ users within 14 days,
             because solo trials almost never pay. fct_signup_funnel.activated_at is only the first
             workflow run, and invites aren't tracked. Read naively, the funnel leaks at paying; by
             Lumen's definition it leaks at getting a second teammate to use the product.
    Ops      Lumen starts charging sales tax in Texas and New York on 2027-01-01. Stripe only has each
             customer's billing address, and its tax_exempt flag says "none" for everyone. Lumen's tax
             memo sources tax to where the users work (from the order form), and billing ops holds
             exemption certificates; both are in register.sales-tax. By billing address, 22 customers
             are wrong: 7 exempt nonprofits taxed, 12 large accounts billed out of state but used in
             Texas or New York missed, and 3 billed there but used elsewhere taxed.
"""
from __future__ import annotations

import datetime as dt
import random
import sqlite3
import string
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "build"
SEED = 20261128

SNAP_START = dt.date(2024, 10, 1)   # first daily snapshot
SNAP_END = dt.date(2026, 11, 27)    # data is current through yesterday (the demo's "today" is 2026-11-28)
SIM_START = dt.date(2023, 1, 1)

MONTHLY_PRICE = 4000                 # cents per seat per month
MONTHLY_PRICE_2026_04 = 4125         # +3% list price from 2026-04-01
TEAMS_PRICE = 3500                   # Teams plan (from 2026-11-19), per seat per month
ANNUAL_PRICE = 40000                 # cents per seat per year (net)
AUTOMATIONS_MONTHLY = 5625           # Automations add-on, cents per seat per month ($216K a year at 320 seats)

rng = random.Random(SEED)
sqlite3.register_adapter(dt.date, lambda d: d.isoformat())
B62 = string.ascii_letters + string.digits


def sid(prefix: str, n: int = 14) -> str:
    return prefix + "".join(rng.choice(B62) for _ in range(n))


def sfid(prefix: str) -> str:
    return prefix + "".join(rng.choice(string.ascii_uppercase + string.digits) for _ in range(12)) + "AAA"


def add_months(d: dt.date, n: int) -> dt.date:
    y, m = divmod(d.month - 1 + n, 12)
    y += d.year
    m += 1
    last = [31, 29 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    return dt.date(y, m, min(d.day, last))


def month_starts(a: dt.date, b: dt.date):
    d = dt.date(a.year, a.month, 1)
    while d <= b:
        yield d
        d = add_months(d, 1)


# ---------- names (fictional) ----------
A = ["North", "Blue", "Granite", "Cedar", "Harbor", "Summit", "Copper", "Prairie", "Silver", "Iron", "Maple",
     "Lake", "Red", "Pine", "Bright", "Clear", "River", "Stone", "Oak", "Golden", "Coastal", "Highland", "Ember",
     "Juniper", "Falcon", "Willow", "Orchard", "Meridian", "Quarry", "Lantern", "Tamarack", "Basalt", "Heron"]
B = ["field", "wind", "ridge", "brook", "gate", "line", "point", "crest", "vale", "port", "wood", "mark", "stead",
     "haven", "bridge", "works", "path", "light", "stone", "fold", "mere", "spring"]
C = ["Logistics", "Foods", "Health", "Labs", "Supply", "Freight", "Clinics", "Builders", "Energy", "Retail",
     "Analytics", "Partners", "Studios", "Systems", "Dental", "Manufacturing", "Hospitality", "Insurance",
     "Property", "Learning", "Robotics", "Outfitters", "Pharmacy", "Transit"]
_used: set[str] = {"Acme Logistics", "Kestrel Dental Partners"}


def company() -> str:
    while True:
        n = f"{rng.choice(A)}{rng.choice(B)} {rng.choice(C)}"
        if n not in _used:
            _used.add(n)
            return n


# ---------- simulate customers month by month ----------
class Sub:
    def __init__(self, sub_id, cust, created, interval, tier, product="lumen", paid=True):
        self.id, self.cust, self.created, self.interval, self.tier = sub_id, cust, created, interval, tier
        self.product, self.paid = product, paid
        self.changes: list[tuple[dt.date, dict]] = []  # (effective date, state)
        self.canceled_at: dt.date | None = None
        self.trial_start = self.trial_end = None

    def set(self, d: dt.date, **state):
        prev = dict(self.changes[-1][1]) if self.changes else {}
        prev.update(state)
        if self.changes and self.changes[-1][0] == d:
            self.changes[-1] = (d, prev)
        else:
            self.changes.append((d, prev))

    def state_on(self, d: dt.date) -> dict | None:
        cur = None
        for when, s in self.changes:
            if when <= d:
                cur = s
        return cur


customers: dict[str, dict] = {}
subs: list[Sub] = []
invoices: list[tuple] = []
opps: list[dict] = []


def new_customer(start: dt.date, interval: str, seats: int, name: str | None = None, cid: str | None = None,
                 tier: str | None = None, segment: str | None = None) -> dict:
    cid = cid or sid("cus_")
    c = {"id": cid, "name": name or company(), "created": start, "interval": interval, "seats": seats,
         "status": "active", "anniv": start, "segment": segment, "impl_fee": 0, "sf_account": None}
    tier = tier or ("business" if interval == "year" else "pro")
    s = Sub(sid("sub_"), cid, start, interval, tier)
    price = ANNUAL_PRICE if interval == "year" else (TEAMS_PRICE if tier == "teams" else
                                                      (MONTHLY_PRICE_2026_04 if start >= dt.date(2026, 4, 1) else MONTHLY_PRICE))
    s.set(start, status="active", qty=seats, unit=price)
    c["sub"] = s
    customers[cid] = c
    subs.append(s)
    if interval == "year":
        c["segment"] = segment or ("Enterprise" if seats >= 60 else "Mid-Market" if seats >= 20 else "SMB")
        c["impl_fee"] = int(min(15000, max(2500, seats * 250)) // 500 * 500)
        c["sf_account"] = sfid("001")
        opps.append(dict(account=c, type="New Business", close=start - dt.timedelta(days=rng.randint(3, 20)),
                         amount=seats * ANNUAL_PRICE / 100, start=start, term=12, ctype="Standard Annual",
                         terms=f"Implementation fee ${c['impl_fee']:,} invoiced at signature."))
        invoices.append((cid, s.id, start, start, add_months(start, 12), seats * ANNUAL_PRICE, "subscription"))
        invoices.append((cid, s.id, start, start, start, c["impl_fee"] * 100, "implementation"))
    return c


# Named accounts in the demo
ACME = new_customer(dt.date(2023, 3, 15), "year", 300, name="Acme Logistics", segment="Enterprise")
KESTREL = new_customer(dt.date(2024, 6, 3), "year", 140, name="Kestrel Dental Partners", segment="Enterprise")
FIXED = {ACME["id"], KESTREL["id"]}

# Starting book on 2023-01-01: customers who signed up over the previous two years
for _ in range(780):
    new_customer(SIM_START - dt.timedelta(days=rng.randint(30, 720)), "month", max(1, int(rng.lognormvariate(1.8, 0.55))))
for _ in range(120):
    st = SIM_START - dt.timedelta(days=rng.randint(30, 720))
    new_customer(st, "year", max(3, int(rng.lognormvariate(2.45, 0.6))))

# Test-mode customers that leaked into production in March 2025 (see source.stripe)
TEST = [new_customer(dt.date(2025, 3, 4), "month", 40, name="Test Account (do not use)", cid="cus_TEST4kQ2nV8p"),
        new_customer(dt.date(2025, 3, 4), "year", 60, name="Test Account 2 (do not use)", cid="cus_TESTm81ZqLw3")]
for t in TEST:
    opps[:] = [o for o in opps if o["account"] is not t]
    invoices[:] = [i for i in invoices if i[0] != t["id"]]
    t["sf_account"] = None
FIXED |= {t["id"] for t in TEST}


def monthly_unit(d: dt.date, tier: str) -> int:
    if tier == "teams":
        return TEAMS_PRICE
    return MONTHLY_PRICE_2026_04 if d >= dt.date(2026, 4, 1) else MONTHLY_PRICE


for m in month_starts(SIM_START, SNAP_END):
    # monthly price change: every monthly subscription moves to the new list price on 2026-04-01
    if m == dt.date(2026, 4, 1):
        for c in customers.values():
            if c["interval"] == "month" and c["status"] in ("active", "paused") and c["sub"].tier == "pro":
                c["sub"].set(m, unit=MONTHLY_PRICE_2026_04)

    for c in list(customers.values()):
        if c["id"] in FIXED or c["status"] == "canceled" or c["created"] >= m:
            continue
        s = c["sub"]
        if c["interval"] == "month":
            if c["status"] == "paused":
                if rng.random() < 0.55:
                    c["status"] = "active"
                    s.set(m, status="active")
                continue
            r = rng.random()
            if r < 0.0112:
                day = m + dt.timedelta(days=rng.randint(0, 27))
                c["status"] = "canceled"
                s.set(day, status="canceled")
                s.canceled_at = day
                continue
            if r < 0.0138:
                c["status"] = "paused"
                s.set(m, status="paused")
                continue
            r = rng.random()
            if r < 0.074:
                c["seats"] += rng.choice([1, 1, 1, 2, 2, 3, 4])
                s.set(m, qty=c["seats"])
            elif r < 0.098 and c["seats"] > 1:
                c["seats"] -= rng.choice([1, 1, 2])
                c["seats"] = max(1, c["seats"])
                s.set(m, qty=c["seats"])
            # invoice for the month
            st = s.state_on(m)
            if st and st["status"] == "active" and m >= SNAP_START:
                invoices.append((c["id"], s.id, m, m, add_months(m, 1), st["qty"] * st["unit"], "subscription"))
        else:
            a = c["anniv"]
            if a.month != m.month or a.year >= m.year:
                continue
            day = dt.date(m.year, m.month, min(a.day, 28))
            prior = c["seats"] * ANNUAL_PRICE / 100
            if rng.random() < 0.06:
                c["status"] = "canceled"
                s.set(day, status="canceled")
                s.canceled_at = day
                opps.append(dict(account=c, type="Renewal", close=day - dt.timedelta(days=rng.randint(0, 10)),
                                 amount=prior, start=day, term=12, ctype="Standard Annual", terms="", lost=True))
                continue
            r = rng.random()
            delta = 0
            if r < 0.55:
                delta = max(1, int(c["seats"] * rng.uniform(0.06, 0.25)))
            elif r < 0.63:
                delta = -max(1, int(c["seats"] * rng.uniform(0.03, 0.15)))
            if delta:
                c["seats"] = max(3, c["seats"] + delta)
                s.set(day, qty=c["seats"])
            opps.append(dict(account=c, type="Renewal", close=day - dt.timedelta(days=rng.randint(0, 14)),
                             amount=min(prior, c["seats"] * ANNUAL_PRICE / 100), start=day, term=12,
                             ctype="Standard Annual", terms=""))
            if delta > 0:
                opps.append(dict(account=c, type="Expansion", close=day - dt.timedelta(days=rng.randint(0, 14)),
                                 amount=delta * ANNUAL_PRICE / 100, start=day, term=12, ctype="Standard Annual",
                                 terms="Co-termed with renewal."))
            if day >= SNAP_START:
                invoices.append((c["id"], s.id, day, day, add_months(day, 12), c["seats"] * ANNUAL_PRICE, "subscription"))

    # new customers this month
    n_month = rng.randint(12, 17)
    n_year = rng.randint(8, 12) if m >= dt.date(2025, 1, 1) else rng.randint(6, 10)
    for _ in range(n_month):
        d = m + dt.timedelta(days=rng.randint(0, 27))
        if d > SNAP_END:
            continue
        tier = "teams" if d >= dt.date(2026, 11, 19) and rng.random() < 0.25 else "pro"
        seats = max(3 if tier == "teams" else 1, int(rng.lognormvariate(1.75, 0.55)))
        new_customer(d, "month", seats, tier=tier)
    for _ in range(n_year):
        d = m + dt.timedelta(days=rng.randint(0, 27))
        if d > SNAP_END:
            continue
        new_customer(d, "year", max(3, int(rng.lognormvariate(2.5, 0.6))))

# Acme: renewed with +20 seats in 2025 and 2026, then the first Ramp - Free Start contract
for y in (2024, 2025, 2026):
    day = dt.date(y, 3, 15)
    if y == 2025:
        ACME["seats"] = 320
        ACME["sub"].set(day, qty=320)
    opps.append(dict(account=ACME, type="Renewal", close=day - dt.timedelta(days=9), amount=ACME["seats"] * 400.0,
                     start=day, term=12, ctype="Standard Annual", terms=""))
    if y == 2025:
        opps.append(dict(account=ACME, type="Expansion", close=day - dt.timedelta(days=9), amount=20 * 400.0,
                         start=day, term=12, ctype="Standard Annual", terms="Co-termed with renewal."))
    if day >= SNAP_START:
        invoices.append((ACME["id"], ACME["sub"].id, day, day, add_months(day, 12), ACME["seats"] * ANNUAL_PRICE, "subscription"))
for y in (2025, 2026):
    day = dt.date(y, 6, 3)
    opps.append(dict(account=KESTREL, type="Renewal", close=day - dt.timedelta(days=6), amount=140 * 400.0,
                     start=day, term=12, ctype="Standard Annual", terms=""))
    invoices.append((KESTREL["id"], KESTREL["sub"].id, day, day, add_months(day, 12), 140 * ANNUAL_PRICE, "subscription"))


DISCOUNTS: list[tuple] = []  # (subscription, coupon, percent_off, duration, months, start, end)


def launch_program_deal(c: dict, signed: dt.date, start: dt.date, free_months: int, order_form: str) -> Sub:
    """Lumen's "Launch Program": an add-on whose first months are free. Billing ops set it up in Stripe as
    an active subscription with a 100%-off coupon for those months, and Salesforce only points to the
    order form. Nothing in the modeled warehouse says the first months are free."""
    s = Sub(sid("sub_"), c["id"], signed, "month", "automations", product="automations")
    s.set(start, status="active", qty=c["seats"], unit=AUTOMATIONS_MONTHLY)
    subs.append(s)
    free_until = add_months(start, free_months)
    DISCOUNTS.append((s.id, "LAUNCH100", 100, "repeating", free_months, start, free_until))
    m = start
    while m <= SNAP_END:
        amount = 0 if m < free_until else c["seats"] * AUTOMATIONS_MONTHLY
        invoices.append((c["id"], s.id, m, m, add_months(m, 1), amount, "subscription"))
        m = add_months(m, 1)
    opps.append(dict(account=c, type="Expansion", close=signed, amount=c["seats"] * AUTOMATIONS_MONTHLY * 12 / 100,
                     start=start, term=12, ctype="Launch Program",
                     terms=f"Automations add-on, {c['seats']} seats. Launch Program terms per Order Form {order_form}, section 4.",
                     name=f"{c['name']} - Automations (Launch Program)"))
    return s


ACME_ADDON = launch_program_deal(ACME, dt.date(2026, 10, 14), dt.date(2026, 10, 15), 3, "LP-0007")

# Ordinary coupons, so the discounts table looks like a real one: negotiated annual discounts (already
# netted in unit_amount_net) and a 3-month 20% promo on some monthly sign-ups.
for c in customers.values():
    if c["id"] in FIXED:
        continue
    if c["interval"] == "year" and rng.random() < 0.22:
        DISCOUNTS.append((c["sub"].id, "ANNUAL10", 10, "forever", None, c["created"], None))
    elif c["interval"] == "month" and c["created"] >= dt.date(2026, 3, 1) and rng.random() < 0.18:
        DISCOUNTS.append((c["sub"].id, "PROMO20_3M", 20, "repeating", 3, c["created"], add_months(c["created"], 3)))

# A few open opportunities, so the pipeline isn't empty
annual_active = [c for c in customers.values() if c["interval"] == "year" and c["status"] == "active" and c["sf_account"]]
for c in rng.sample(annual_active, 40):
    opps.append(dict(account=c, type="Expansion", close=SNAP_END + dt.timedelta(days=rng.randint(10, 90)),
                     amount=float(rng.randint(2, 12) * 400), start=None, term=12, ctype="Standard Annual",
                     terms="", stage=rng.choice(["Proposal", "Negotiation", "Discovery"])))


# ---------- operations: accounts payable (NetSuite) ----------
# The facts that decide the ops answer live in the vendor register (register.vendors), not here:
# Snowflake and Datadog moved to AWS Marketplace private offers, so they're billed inside the AWS
# invoice, and NetSuite still lists the old direct vendors as inactive. Contract renewals and notice
# periods aren't in AP at all.
R2 = random.Random(SEED + 7)
SNOWFLAKE_MP, DATADOG_MP = 22000, 7500           # monthly, on the AWS invoice
SNOWFLAKE_MP_FROM, DATADOG_MP_FROM = dt.date(2025, 2, 1), dt.date(2025, 5, 1)
HOSTING_PINNED = {dt.date(2026, 9, 1): 45920, dt.date(2026, 10, 1): 50140}  # matches framework.lmdi

# (name, gl account, status, kind, params)
VENDORS = [
    ("Amazon Web Services", "5100 COGS: hosting", "active", "aws", {}),
    ("Snowflake Inc.", "5200 COGS: data platform", "inactive", "none", {}),
    ("Datadog, Inc.", "7300 R&D: monitoring", "inactive", "monthly", {"amount": 6100, "until": DATADOG_MP_FROM}),
    ("Google Ads", "6300 S&M: paid acquisition", "active", "monthly", {"amount": 30000, "jitter": 0.12}),
    ("LinkedIn Ads", "6300 S&M: paid acquisition", "active", "monthly", {"amount": 12500, "jitter": 0.15}),
    ("WeWork", "8300 G&A: facilities", "active", "monthly", {"amount": 18000}),
    ("Salesforce", "6200 S&M: CRM", "active", "annual", {"day": (2, 15), "amounts": {2025: 88000, 2026: 96000}}),
    ("Gong", "6250 S&M: sales tools", "active", "annual", {"day": (2, 1), "amounts": {2025: 54000, 2026: 60000}}),
    ("Slack", "8500 G&A: software", "active", "annual", {"day": (1, 10), "amounts": {2025: 33600, 2026: 38400}}),
    ("Zendesk", "5350 COGS: support tools", "active", "annual", {"day": (3, 5), "amounts": {2025: 39000, 2026: 42000}}),
    ("Okta", "8500 G&A: software", "active", "annual", {"day": (4, 20), "amounts": {2025: 21600, 2026: 24000}}),
    ("Figma", "7400 R&D: design tools", "active", "annual", {"day": (6, 12), "amounts": {2025: 13200, 2026: 15600}}),
    ("Carta", "8600 G&A: legal & equity", "active", "annual", {"day": (5, 15), "amounts": {2025: 11000, 2026: 12500}}),
    ("Notion", "8500 G&A: software", "active", "annual", {"day": (9, 1), "amounts": {2025: 9600, 2026: 12000}}),
    ("Fivetran", "8200 G&A: data tooling", "active", "monthly", {"amount": 4000, "jitter": 0.1}),
    ("Gusto", "8400 G&A: payroll", "active", "monthly", {"amount": 2500, "jitter": 0.05}),
    ("Google Workspace", "8500 G&A: software", "active", "monthly", {"amount": 2300, "jitter": 0.04}),
    ("Harbor & Pine LLP", "8600 G&A: legal & equity", "active", "irregular", {"low": 3000, "high": 14000, "p": 0.85}),
    ("Meridian Audit Partners", "8700 G&A: audit & tax", "active", "audit", {}),
    ("Zoom", "8500 G&A: software", "active", "monthly", {"amount": 900}),
    ("1Password", "8500 G&A: software", "active", "annual", {"day": (7, 8), "amounts": {2025: 3200, 2026: 3600}}),
    ("Expensify", "8500 G&A: software", "active", "monthly", {"amount": 650, "jitter": 0.1}),
    ("Loom", "8500 G&A: software", "active", "annual", {"day": (8, 22), "amounts": {2025: 2400, 2026: 2400}}),
    ("Calendly", "6250 S&M: sales tools", "active", "annual", {"day": (10, 3), "amounts": {2025: 1800, 2026: 2100}}),
    ("Uber for Business", "8800 G&A: travel", "active", "irregular", {"low": 300, "high": 2500, "p": 0.9}),
    ("Delta Air Lines", "8800 G&A: travel", "active", "irregular", {"low": 800, "high": 6000, "p": 0.7}),
    ("Sweetgreen Catering", "8900 G&A: office", "active", "irregular", {"low": 400, "high": 1800, "p": 0.8}),
]
AP_START, AP_END = dt.date(2024, 12, 1), SNAP_END


def hosting(m: dt.date) -> int:
    if m in HOSTING_PINNED:
        return HOSTING_PINNED[m]
    months = (m.year - 2024) * 12 + m.month - 12
    return int(round(30500 * 1.021 ** months * R2.uniform(0.97, 1.03), -1))


def build_ap() -> tuple[list, list, dict]:
    vendors, bills = [], []
    for i, (name, gl, status, kind, prm) in enumerate(VENDORS):
        vid = f"V{1001 + i}"
        vendors.append((vid, name, status, gl, "card" if kind in ("aws", "monthly") else "net 30",
                        dt.date(2021, 1, 4) + dt.timedelta(days=R2.randint(0, 900))))

        def bill(d, amt, memo):
            if AP_START <= d <= AP_END:
                bills.append((f"VB{len(bills) + 50001}", vid, d, d + dt.timedelta(days=30), round(amt, 2), gl, memo,
                               "paid" if d < AP_END - dt.timedelta(days=20) else "open"))

        for m in month_starts(dt.date(2024, 11, 1), AP_END):
            if kind == "aws":
                usage = m
                amt = hosting(usage) + (SNOWFLAKE_MP if usage >= SNOWFLAKE_MP_FROM else 0) + (DATADOG_MP if usage >= DATADOG_MP_FROM else 0)
                bill(add_months(usage, 1) + dt.timedelta(days=2), amt, f"AWS invoice, {usage:%B %Y} (consolidated bill)")
            elif kind == "monthly":
                if prm.get("until") and m >= prm["until"]:
                    continue
                amt = prm["amount"] * (1 + R2.uniform(-prm.get("jitter", 0), prm.get("jitter", 0)))
                bill(m + dt.timedelta(days=R2.randint(0, 4)), amt, f"{name}, {m:%B %Y}")
            elif kind == "annual":
                mo, dy = prm["day"]
                if m.month == mo and m.year in prm["amounts"]:
                    bill(dt.date(m.year, mo, dy), prm["amounts"][m.year], f"{name} annual subscription, {m.year}-{m.year + 1}")
            elif kind == "irregular":
                if R2.random() < prm["p"]:
                    bill(m + dt.timedelta(days=R2.randint(3, 25)), R2.uniform(prm["low"], prm["high"]), f"{name}, services {m:%B %Y}")
            elif kind == "audit":
                if m.month in (3, 4):
                    bill(m + dt.timedelta(days=20), 35000 if m.month == 3 else 30000, f"FY{m.year - 1} audit and tax, progress bill")
    # Truth for the answer key: trailing-12-month spend by real vendor (Dec 2025 - Nov 2026 bills).
    t0 = dt.date(2025, 12, 1)
    spend: dict[str, float] = {}
    names = {v[0]: v[1] for v in vendors}
    for b in bills:
        if b[2] >= t0:
            spend[names[b[1]]] = spend.get(names[b[1]], 0) + b[4]
    aws_months = [add_months(t0, -1 + i) for i in range(12)]  # bills from Dec to Nov cover Nov..Oct usage
    sf = sum(SNOWFLAKE_MP for u in aws_months if u >= SNOWFLAKE_MP_FROM)
    ddg = sum(DATADOG_MP for u in aws_months if u >= DATADOG_MP_FROM)
    true_spend = dict(spend)
    true_spend["Amazon Web Services"] = spend["Amazon Web Services"] - sf - ddg
    true_spend["Snowflake (via AWS Marketplace)"] = sf
    true_spend["Datadog (via AWS Marketplace)"] = ddg
    top = lambda d: [(k, round(v)) for k, v in sorted(d.items(), key=lambda kv: -kv[1])[:10]]  # noqa: E731
    return vendors, bills, {"ap_top10": top(spend), "true_top10": top(true_spend)}


# ---------- product: trial accounts and their events ----------
# Lumen's activation definition (entity.engagement-event) needs a second person: 3+ workflow runs by
# 2+ users within 14 days. A December 2025 analysis found solo trials almost never pay, however much
# they use the product. Nothing in the warehouse says so: fct_signup_funnel.activated_at is just the
# first workflow run, and invites aren't tracked in product events.
R3 = random.Random(SEED + 11)
TRIALS_FROM = dt.date(2026, 6, 1)
TEMPLATES = [None, None, "tpl_crm_sync", "tpl_invoice_chase", "tpl_slack_digest", "tpl_ticket_triage"]


def build_product() -> tuple[list, list, dict]:
    accounts, events = [], []
    n = 0

    def ev(event, user, acct, ts, wf=None, tpl=None, trigger=None):
        nonlocal n
        n += 1
        if ts.date() <= SNAP_END:
            events.append((f"evt_{n:07d}", event, user, acct, ts.isoformat(timespec="seconds"), wf, tpl, trigger))

    d = TRIALS_FROM
    while d <= SNAP_END:
        for _ in range(int(R3.gauss(17 if d.weekday() < 5 else 9, 3))):
            acct = f"acct_{len(accounts) + 1:05d}"
            owner = f"usr_{acct[5:]}a"
            t = dt.datetime.combine(d, dt.time(R3.randint(7, 21), R3.randint(0, 59)))
            ev("account_created", owner, acct, t)
            runs: list[tuple[dt.datetime, str]] = []
            builder = R3.random() < 0.62
            team = False
            if builder:
                tc = t + dt.timedelta(hours=min(240, R3.expovariate(1 / 20)))
                tpl = R3.choice(TEMPLATES)
                ev("workflow_created", owner, acct, tc, f"wf_{acct}_1", tpl, "user")
                for _ in range(R3.choice([1, 2, 3, 4, 6, 8, 12, 15, 20])):
                    runs.append((tc + dt.timedelta(hours=R3.uniform(0.05, 13 * 24)), owner))
                team = R3.random() < 0.25
                if team:
                    joined = tc + dt.timedelta(hours=R3.uniform(2, 8 * 24))
                    for k in range(R3.choice([1, 2, 3, 5, 8])):
                        mate = f"usr_{acct[5:]}{'bcd'[min(k // 3, 2)]}"
                        runs.append((joined + dt.timedelta(hours=R3.uniform(0.2, 5 * 24)), mate))
                for tr, user in sorted(runs):
                    ev("workflow_run", user, acct, tr, f"wf_{acct}_1", tpl, R3.choice(["manual", "manual", "api"]))
            window = [r for r in runs if r[0] <= t + dt.timedelta(days=14)]
            activated = len(window) >= 3 and len({r[1] for r in window}) >= 2
            p_paid = 0.55 if activated else 0.02 if builder else 0.002
            converted = None
            if R3.random() < p_paid:
                converted = t + dt.timedelta(days=R3.uniform(6, 28) if R3.random() < 0.85 else R3.uniform(31, 45))
                ev("subscription_started", owner, acct, converted)
            first_run = min(r[0] for r in runs) if runs else None
            accounts.append(dict(id=acct, start=t, first_run=first_run if first_run and first_run.date() <= SNAP_END else None,
                                 converted=converted if converted and converted.date() <= SNAP_END else None,
                                 built=builder, team=team, activated=activated))
        d += dt.timedelta(days=1)
    # Truth for the answer key: the October 2026 signup cohort.
    octo = [a for a in accounts if a["start"].date().month == 10 and a["start"].year == 2026]
    paid30 = lambda a: a["converted"] is not None and a["converted"] <= a["start"] + dt.timedelta(days=30)  # noqa: E731
    act = [a for a in octo if a["activated"]]
    solo = [a for a in octo if a["first_run"] and not a["activated"]]
    facts = {
        "october_signups": len(octo),
        "ran_a_workflow": sum(1 for a in octo if a["first_run"]),
        "activated_per_definition": len(act),
        "paid_within_30_days": sum(1 for a in octo if paid30(a)),
        "paid_from_activated": sum(1 for a in act if paid30(a)),
        "paid_from_solo_runners": sum(1 for a in solo if paid30(a)),
    }
    return accounts, events, facts


# ---------- sales tax: Texas and New York from 2027-01-01 (the operations demo) ----------
# Every customer gets a Stripe billing address. What decides who pays tax isn't in the warehouse: Lumen's
# tax memo sources tax to where a customer's users work (from the order form), and exemption certificates
# are kept by billing ops. Both live in register.sales-tax. Stripe's tax_exempt flag was never maintained.
R4 = random.Random(SEED + 13)
STATES = [("CA", 14), ("TX", 9), ("NY", 8), ("FL", 6), ("IL", 5), ("WA", 4), ("MA", 4), ("PA", 3.5), ("GA", 3.5),
          ("CO", 3), ("NC", 3), ("NJ", 3), ("OH", 3), ("VA", 3), ("AZ", 2.5), ("MN", 2.5), ("OR", 2), ("MI", 2),
          ("TN", 2), ("UT", 1.5), ("MO", 1.5), ("WI", 1.5), ("MD", 1.5), ("CT", 1), ("DE", 1), ("OK", 1), ("LA", 1)]
TAX_STATES = ("TX", "NY")
TAX_RATE = {"TX": 0.0825 * 0.8, "NY": 0.08875}  # planning rates from the tax memo: Texas taxes 80% of the price
EXEMPT_KIND = {"Health": "Nonprofit hospital, 501(c)(3)", "Clinics": "Nonprofit clinic network, 501(c)(3)",
               "Learning": "Public university", "Transit": "Public transit authority"}


def build_tax() -> dict:
    def arr_now(c: dict) -> float:
        st = c["sub"].state_on(SNAP_END)
        if not st or st.get("status") != "active":
            return 0.0
        return st["unit"] * st["qty"] / 100 * (12 if c["interval"] == "month" else 1)

    for c in customers.values():
        if c["id"].startswith("cus_TEST"):
            c["country"], c["state"] = "US", None
        elif R4.random() < 0.07:
            c["country"], c["state"] = R4.choice(["CA", "GB", "DE", "AU", "IE"]), None
        else:
            c["country"], c["state"] = "US", R4.choices([s for s, _ in STATES], [w for _, w in STATES])[0]
        c["use_state"] = c["state"]
    ACME["state"] = ACME["use_state"] = "IL"
    KESTREL["state"] = KESTREL["use_state"] = "CO"

    big = sorted((c for c in customers.values() if c["interval"] == "year" and c["status"] == "active"
                  and c["id"] not in FIXED and arr_now(c) > 0), key=arr_now, reverse=True)
    taken: set[str] = set()

    def pick(suffixes: tuple, n: int) -> list[dict]:
        out = [c for c in big if c["name"].split()[-1] in suffixes and c["id"] not in taken][:n]
        taken.update(c["id"] for c in out)
        return out

    # Exempt: nonprofits and public bodies in Texas and New York, among the largest accounts there.
    exempt = []
    for i, c in enumerate(pick(tuple(EXEMPT_KIND), 7)):
        c["state"] = c["use_state"] = TAX_STATES[i % 2]
        exempt.append(c)
    # Billed to a headquarters or AP office outside Texas and New York, but the users are in them. These are
    # some of Lumen's largest annual accounts, so missing them means tax Lumen owes but never collected.
    moved_in = []
    for i, c in enumerate(pick(tuple(set(C) - set(EXEMPT_KIND)), 12)):
        c["use_state"] = TAX_STATES[i % 2]
        c["state"] = R4.choice(["DE", "NJ", "CA", "IL", "CT"] if c["use_state"] == "NY" else ["DE", "CA", "IL", "CO"])
        moved_in.append(c)
    # Billed to a Texas or New York headquarters, but the users work elsewhere.
    moved_out = []
    for i, c in enumerate(pick(("Systems", "Analytics", "Studios", "Retail", "Property", "Builders"), 3)):
        c["state"] = TAX_STATES[i % 2]
        c["use_state"] = R4.choice(["NJ", "CT", "PA"] if c["state"] == "NY" else ["OK", "LA", "CO"])
        moved_out.append(c)

    def row(c: dict) -> dict:
        return {"id": c["id"], "name": c["name"], "billed_to": c["state"], "users_in": c["use_state"]}

    return {"exempt": [dict(row(c), kind=EXEMPT_KIND[c["name"].split()[-1]],
                            expires=f"{2027 + R4.randint(0, 3)}-{R4.randint(1, 12):02d}-{R4.randint(1, 28):02d}") for c in exempt],
            "moved_in": [row(c) for c in moved_in], "moved_out": [row(c) for c in moved_out]}


def tax_facts(db: sqlite3.Connection, reg: dict) -> dict:
    """The answer key: annual tax at the memo's planning rates on current certified ARR (2026-11-27)."""
    arr = dict(db.execute("""
        select s.stripe_customer_id,
               sum(s.unit_amount_net / 100.0 * s.quantity * case s.billing_interval when 'year' then 1.0 / 12 else 1 end) * 12
        from stg_stripe__subscriptions_daily s
        left join raw_stripe.discounts d on d.subscription = s.subscription_id and d.percent_off = 100
             and s.snapshot_date >= d.start_date and (d.end_date is null or s.snapshot_date < d.end_date)
        where s.snapshot_date = ? and s.status = 'active' and s.is_paid_plan
          and s.stripe_customer_id not like 'cus_TEST%' and d.id is null
        group by 1""", (SNAP_END,)).fetchall())
    exempt = {r["id"] for r in reg["exempt"]}

    def summary(where: dict) -> dict:
        out = {"customers": 0, "arr": 0.0, "annual_tax": 0.0, "by_state": {}}
        for cid, st in where.items():
            if st in TAX_STATES and arr.get(cid):
                b = out["by_state"].setdefault(st, {"customers": 0, "arr": 0.0, "annual_tax": 0.0})
                for o in (out, b):
                    o["customers"] += 1
                    o["arr"] += arr[cid]
                    o["annual_tax"] += arr[cid] * TAX_RATE[st]
        for o in (out, *out["by_state"].values()):
            o["arr"], o["annual_tax"] = round(o["arr"]), round(o["annual_tax"])
        return out

    billed = {c["id"]: c["state"] for c in customers.values()}
    right = {c["id"]: c["use_state"] for c in customers.values() if c["id"] not in exempt}
    return {"rates": TAX_RATE, "by_billing_address": summary(billed), "per_tax_memo": summary(right),
            "exempt_arr": round(sum(arr.get(r["id"], 0) for r in reg["exempt"])),
            "moved_in_arr": round(sum(arr.get(r["id"], 0) for r in reg["moved_in"])),
            "moved_out_arr": round(sum(arr.get(r["id"], 0) for r in reg["moved_out"])),
            "register": reg}


# ---------- write the warehouse ----------
def main() -> None:
    OUT.mkdir(exist_ok=True)
    for p in [*OUT.glob("*.db"), OUT / "facts.json"]:
        p.unlink(missing_ok=True)
    db = sqlite3.connect(OUT / "analytics.db")
    for s in ("raw_stripe", "raw_salesforce", "raw_pigment", "raw_netsuite", "raw_events"):
        db.execute(f"attach database '{OUT / (s + '.db')}' as {s}")
    tax_register = build_tax()  # its own random stream: adding it changes none of the other numbers

    # raw_stripe ------------------------------------------------------------------------------
    db.executescript("""
    create table raw_stripe.customers (id text primary key, name text, created date, email_domain text,
        salesforce_account_id text, livemode integer, address_state text, address_country text, tax_exempt text);
    create table raw_stripe.subscriptions (id text primary key, customer text, status text, created date,
        billing_interval text, trial_start date, trial_end date, canceled_at date);
    create table raw_stripe.subscription_items (id text primary key, subscription text, price_id text,
        product text, unit_amount integer, quantity integer);
    create table raw_stripe.invoices (id text primary key, customer text, subscription text, created date,
        period_start date, period_end date, amount_due integer, amount_paid integer, status text, line_type text);
    create table raw_stripe.discounts (id text primary key, subscription text, coupon_id text, percent_off real,
        duration text, duration_in_months integer, start_date date, end_date date);
    """)
    for sub_id, coupon, pct, duration, months, start, end in DISCOUNTS:
        db.execute("insert into raw_stripe.discounts values (?,?,?,?,?,?,?,?)",
                   (sid("di_"), sub_id, coupon, pct, duration, months, start, end))
    promo = {d[0]: (d[5], d[6]) for d in DISCOUNTS if d[1] == "PROMO20_3M"}
    for c in customers.values():
        dom = c["name"].split()[0].lower() + ".example"
        db.execute("insert into raw_stripe.customers values (?,?,?,?,?,?,?,?,?)",
                   (c["id"], c["name"], c["created"], dom, c["sf_account"], 0 if c["id"].startswith("cus_TEST") else 1,
                    c["state"], c["country"], "none"))
    for s in subs:
        last = s.changes[-1][1]
        status_now = s.state_on(SNAP_END)["status"] if s.state_on(SNAP_END) else "incomplete"
        db.execute("insert into raw_stripe.subscriptions values (?,?,?,?,?,?,?,?)",
                   (s.id, s.cust, status_now, s.created, s.interval, s.trial_start, s.trial_end, s.canceled_at))
        price = {"pro": "price_pro_m", "business": "price_business_y", "teams": "price_teams_m",
                 "automations": "price_automations_m"}[s.tier]
        db.execute("insert into raw_stripe.subscription_items values (?,?,?,?,?,?)",
                   (sid("si_"), s.id, price, s.product, last["unit"], last["qty"]))
    for cust, sub, created, ps, pe, amt, kind in invoices:
        if created > SNAP_END:
            continue
        if sub in promo and promo[sub][0] <= created < promo[sub][1]:
            amt = round(amt * 0.8)
        db.execute("insert into raw_stripe.invoices values (?,?,?,?,?,?,?,?,?,?)",
                   (sid("in_"), cust, sub, created, ps, pe, amt, amt, "paid", kind))

    # analytics.stg_stripe__subscriptions_daily -------------------------------------------------
    db.executescript("""
    create table periods (subscription_id text, stripe_customer_id text, valid_from date, valid_to date,
        status text, is_paid_plan integer, unit_amount_net integer, quantity integer, billing_interval text, plan_tier text);
    """)
    rows = []
    for s in subs:
        ch = s.changes
        for i, (d, st) in enumerate(ch):
            end = ch[i + 1][0] - dt.timedelta(days=1) if i + 1 < len(ch) else SNAP_END
            if st["status"] == "canceled":
                end = d  # one last row on the day it was canceled
            if end < SNAP_START or d > SNAP_END:
                continue
            rows.append((s.id, s.cust, max(d, SNAP_START), min(end, SNAP_END), st["status"], 1 if s.paid else 0,
                         st["unit"], st["qty"], s.interval, s.tier))
            if st["status"] == "canceled":
                break
    db.executemany("insert into periods values (?,?,?,?,?,?,?,?,?,?)", rows)
    db.executescript(f"""
    create table days (d date primary key);
    with recursive r(d) as (select date('{SNAP_START}') union all select date(d, '+1 day') from r where d < '{SNAP_END}')
    insert into days select d from r;

    create table stg_stripe__subscriptions_daily (
        snapshot_date date, subscription_id text, stripe_customer_id text, status text, is_paid_plan integer,
        unit_amount_net integer, quantity integer, billing_interval text, plan_tier text);
    insert into stg_stripe__subscriptions_daily
    select d.d, p.subscription_id, p.stripe_customer_id, p.status, p.is_paid_plan, p.unit_amount_net,
           p.quantity, p.billing_interval, p.plan_tier
    from periods p join days d on d.d between p.valid_from and p.valid_to
    order by d.d, p.stripe_customer_id;
    create index stg_subs_day on stg_stripe__subscriptions_daily (snapshot_date);

    -- analytics.fct_arr_daily: materialized from query.fct-arr-daily as certified on 2026-06-10.
    -- The 2026-10-19 re-certification (free months excluded) hasn't reached this model yet (lumen/data-pipelines#418).
    create table fct_arr_daily (snapshot_date date, stripe_customer_id text, arr_usd real, plan_tier text);
    insert into fct_arr_daily
    select s.snapshot_date, s.stripe_customer_id,
           sum(s.unit_amount_net / 100.0 * s.quantity
               * case s.billing_interval when 'year' then 1.0 / 12 else 1 end) * 12 as arr_usd,
           max(case when s.plan_tier <> 'automations' then s.plan_tier end) as plan_tier
    from stg_stripe__subscriptions_daily s
    where s.status = 'active' and s.is_paid_plan and s.stripe_customer_id not like 'cus_TEST%'
    group by 1, 2;
    create index fct_arr_day on fct_arr_daily (snapshot_date);

    -- analytics.fct_nrr_monthly_v2: lumen/data-pipelines#412, merged 2026-11-17.
    -- Rebuilt directly on stg_stripe__subscriptions_daily with the June ARR logic.
    create table fct_nrr_monthly_v2 (month date, nrr real);
    with me as (
      select snapshot_date as month_end, stripe_customer_id,
             sum(unit_amount_net / 100.0 * quantity * case billing_interval when 'year' then 1.0 / 12 else 1 end) * 12 as arr
      from stg_stripe__subscriptions_daily
      where status = 'active' and is_paid_plan and stripe_customer_id not like 'cus_TEST%'
        and snapshot_date = date(snapshot_date, 'start of month', '+1 month', '-1 day')
      group by 1, 2
    ),
    cohort as (
      select m.month_end, b.stripe_customer_id, b.arr as arr_start
      from (select distinct month_end from me) m
      join me b on b.month_end = date(m.month_end, 'start of month', '-12 months', '+1 month', '-1 day')
      where b.arr > 0
    )
    insert into fct_nrr_monthly_v2
    select c.month_end, round(sum(coalesce(t.arr, 0)) / sum(c.arr_start), 4)
    from cohort c left join me t on t.stripe_customer_id = c.stripe_customer_id and t.month_end = c.month_end
    group by 1 order by 1;
    drop table periods; drop table days;
    """)

    # raw_salesforce ------------------------------------------------------------------------
    db.executescript("""
    create table raw_salesforce.accounts (id text primary key, name text, stripe_customer_id__c text,
        segment__c text, industry text, created_date date);
    create table raw_salesforce.opportunities (id text primary key, account_id text, name text, type text,
        stage_name text, close_date date, amount real, contract_type__c text, contract_start_date__c date,
        contract_term_months__c integer, special_terms__c text, created_date date);
    """)
    for c in customers.values():
        if c["sf_account"]:
            ind = c["name"].split()[-1]
            db.execute("insert into raw_salesforce.accounts values (?,?,?,?,?,?)",
                       (c["sf_account"], c["name"], c["id"], c["segment"], ind, c["created"] - dt.timedelta(days=40)))
    for o in sorted(opps, key=lambda o: o["close"]):
        c = o["account"]
        if not c["sf_account"] or o["close"] > SNAP_END + dt.timedelta(days=120):
            continue
        stage = o.get("stage") or ("Closed Lost" if o.get("lost") else "Closed Won")
        if o["close"] > SNAP_END and stage.startswith("Closed"):
            stage = "Negotiation"
        name = o.get("name") or f"{c['name']} - {o['type']} {o['close']:%Y}"
        db.execute("insert into raw_salesforce.opportunities values (?,?,?,?,?,?,?,?,?,?,?,?)",
                   (sfid("006"), c["sf_account"], name, o["type"], stage, o["close"], round(o["amount"], 2),
                    o["ctype"], o["start"], o["term"], o["terms"] or None,
                    o["close"] - dt.timedelta(days=rng.randint(20, 90))))

    # raw_pigment.plan_lines ------------------------------------------------------------------
    # Plan subscription ARR tracks actuals closely (Lumen's forecasting is decent); the "ARR" line adds
    # implementation fees x 12, as tooling.planning-mcp warns.
    # Finance plans against certified ARR, which leaves out free months (100%-off coupons).
    actual = {dt.date.fromisoformat(k): v for k, v in db.execute("""
        select s.snapshot_date,
               sum(s.unit_amount_net / 100.0 * s.quantity * case s.billing_interval when 'year' then 1.0 / 12 else 1 end) * 12
        from stg_stripe__subscriptions_daily s
        left join raw_stripe.discounts d on d.subscription = s.subscription_id and d.percent_off = 100
             and s.snapshot_date >= d.start_date and (d.end_date is null or s.snapshot_date < d.end_date)
        where s.status = 'active' and s.is_paid_plan and s.stripe_customer_id not like 'cus_TEST%' and d.id is null
          and s.snapshot_date = date(s.snapshot_date, 'start of month', '+1 month', '-1 day')
        group by 1""").fetchall()}
    impl = {}
    for cust, sub, created, ps, pe, amt, kind in invoices:
        if kind == "implementation":
            k = dt.date(created.year, created.month, 1)
            impl[k] = impl.get(k, 0) + amt / 100
    db.execute("""create table raw_pigment.plan_lines (version_id text, version_name text, scenario text,
                  month date, line text, amount_usd real, exported_at text)""")
    versions = [("ver_7c3d1e", "Budget FY26", dt.date(2025, 12, 10), 0.985),
                ("ver_8f21a0", "Board", dt.date(2026, 9, 12), 0.991),
                ("ver_9a07c4", "Latest", dt.date(2026, 11, 3), 0.993)]
    last_actual = max(actual)
    growth = (actual[last_actual] / actual[dt.date(2025, 10, 31)]) ** (1 / 12)
    for vid, vname, created, bias in versions:
        for m in month_starts(dt.date(2026, 1, 1), dt.date(2026, 12, 1)):
            me = add_months(m, 1) - dt.timedelta(days=1)
            a = actual.get(me) or actual[last_actual] * growth ** ((me - last_actual).days / 30.4)
            sub_arr = round(a * bias * (1 + rng.uniform(-0.002, 0.002)), -2)
            fees = round(max(impl.get(m, 0), 9000) * rng.uniform(0.97, 1.05), -2)
            lines = {
                "ARR": sub_arr + fees * 12,
                "Implementation fees": fees,
                "New ARR": round(sub_arr * 0.031, -2),
                "Expansion ARR": round(sub_arr * 0.012, -2),
                "Churned ARR": round(-sub_arr * 0.019, -2),
                "Customers": round(a / 5300),
            }
            for line, v in lines.items():
                db.execute("insert into raw_pigment.plan_lines values (?,?,?,?,?,?,?)",
                           (vid, vname, "Base", m, line, v, "2026-11-27T05:00:00Z"))

    # raw_netsuite: accounts payable ---------------------------------------------------------------
    vendors, bills, ops_facts = build_ap()
    db.executescript("""
    create table raw_netsuite.vendors (id text primary key, name text, status text, default_gl_account text,
        payment_terms text, created_date date);
    create table raw_netsuite.vendor_bills (id text primary key, vendor_id text, bill_date date, due_date date,
        amount real, gl_account text, memo text, status text);
    """)
    db.executemany("insert into raw_netsuite.vendors values (?,?,?,?,?,?)", vendors)
    db.executemany("insert into raw_netsuite.vendor_bills values (?,?,?,?,?,?,?,?)", bills)

    # raw_events.tracks and analytics.fct_signup_funnel ---------------------------------------------
    accounts, events, product_facts = build_product()
    db.executescript("""
    create table raw_events.tracks (event_id text primary key, event text, user_id text, account_id text,
        ts text, workflow_id text, template_id text, trigger text);
    create table fct_signup_funnel (account_id text primary key, trial_start_ts text, activated_at text, converted_at text);
    """)
    db.executemany("insert into raw_events.tracks values (?,?,?,?,?,?,?,?)", events)
    iso = lambda x: x.isoformat(timespec="seconds") if x else None  # noqa: E731
    db.executemany("insert into fct_signup_funnel values (?,?,?,?)",
                   [(a["id"], iso(a["start"]), iso(a["first_run"]), iso(a["converted"])) for a in accounts])
    db.commit()
    import json
    tax = tax_facts(db, tax_register)
    (OUT / "facts.json").write_text(json.dumps({"ops": ops_facts, "product": product_facts, "tax": tax}, indent=2) + "\n")

    # summary
    def one(sql):
        return db.execute(sql).fetchone()
    print("customers (paying, 2026-10-31):", one("select count(*) from fct_arr_daily where snapshot_date='2026-10-31'")[0])
    for d in ("2025-09-30", "2026-09-30", "2026-10-31", "2026-11-27"):
        r = one(f"""select round(sum(arr_usd)), count(*) from fct_arr_daily where snapshot_date='{d}'""")
        print(f"ARR {d}: ${r[0]:,.0f} over {r[1]} customers")
    for seg in ("month", "year"):
        r = one(f"""select count(distinct stripe_customer_id), sum(quantity) from stg_stripe__subscriptions_daily
                    where snapshot_date='2026-09-30' and status='active' and billing_interval='{seg}'
                    and plan_tier <> 'automations' and stripe_customer_id not like 'cus_TEST%'""")
        print(f"  {seg}: {r[0]} customers, {r[1] / r[0]:.1f} seats each")
    print("v2 NRR:", db.execute("select month, nrr from fct_nrr_monthly_v2 where month >= '2026-07-01'").fetchall())
    print("rows:", one("select count(*) from stg_stripe__subscriptions_daily")[0])
    print("ops:", ops_facts)
    print("product:", product_facts)
    print("tax:", {k: v for k, v in tax.items() if k != "register"})
    db.close()


if __name__ == "__main__":
    main()
