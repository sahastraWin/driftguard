"""Fake CRM + ERP exports with realistic mistakes. Same day number always gives the same files."""
import csv
import io
import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path

START = date(2026, 10, 1)
CITIES = ["Bhopal", "Indore", "Pune", "Bengaluru", "Hyderabad", "Delhi", "Mumbai"]
SEGMENTS = ["retail"] * 6 + ["smb"] * 3 + ["enterprise"]
FIRST = ["Aarav", "Diya", "Kabir", "Isha", "Rohan", "Meera", "Arjun", "Sara", "Vivaan", "Anaya"]
LAST = ["Sharma", "Verma", "Iyer", "Khan", "Patel", "Gupta", "Nair", "Singh", "Jain", "Das"]
FIRST_DAY_CUSTOMERS, DAILY_CUSTOMERS = 200, 8


def customer_count(day: int) -> int:
    return FIRST_DAY_CUSTOMERS + DAILY_CUSTOMERS * (day - 1)


def _stamp(day: int, hour: int) -> str:
    return datetime.combine(START + timedelta(days=day - 1), datetime.min.time()).replace(hour=hour).isoformat(sep=" ")


def _customer(number: int, day: int) -> dict:
    rng = random.Random(f"customer-{number}")
    name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
    return {
        "customer_id": f"C{number:05d}", "name": name,
        "email": f"{name.split()[0].lower()}.{number}@example.com",
        "city": rng.choice(CITIES), "segment": rng.choice(SEGMENTS), "updated_at": _stamp(day, 8),
    }


def customers(day: int) -> list:
    rng = random.Random(f"customers-{day}")
    if day == 1:
        rows = [_customer(n, day) for n in range(1, FIRST_DAY_CUSTOMERS)]
    else:
        # The last customer of each day arrives one day late, after their first order.
        rows = [_customer(n, day) for n in range(customer_count(day - 1), customer_count(day))]
        for number in rng.sample(range(1, customer_count(day - 1)), 6):  # existing customers move city
            rows.append({**_customer(number, day), "city": rng.choice(CITIES)})
    rows.append(dict(rng.choice(rows)))                                            # duplicate
    rows.append({**_customer(90000 + day, day), "email": "not-an-email"})          # bad format
    rows.append({**_customer(91000 + day, day), "city": ""})                       # missing value
    return rows


def _base_orders(day: int) -> list:
    rng = random.Random(f"orders-{day}")
    weekend = (START + timedelta(days=day - 1)).weekday() >= 5
    count = 60 + day // 2 + (25 if weekend else 0) + rng.randint(-8, 8)
    rows = []
    for i in range(count):
        number = customer_count(day) if i == 0 else rng.randint(1, customer_count(day) - 1)
        rows.append({
            "order_id": f"O{day:03d}{i:04d}", "customer_id": f"C{number:05d}",
            "order_date": (START + timedelta(days=day - 1)).isoformat(),
            "amount": round(rng.lognormvariate(7.2, 0.8), 2),
            "status": "placed", "updated_at": _stamp(day, 10),
        })
    return rows


def orders(day: int, drift: bool = False) -> list:
    rng = random.Random(f"order-noise-{day}")
    rows = _base_orders(day)
    if day > 1:  # yesterday's orders move forward: the pipeline must keep only the latest version
        for old in rng.sample(_base_orders(day - 1), 15):
            rows.append({**old, "status": rng.choice(["shipped", "delivered", "cancelled"]),
                         "updated_at": _stamp(day, 9)})
    template = _base_orders(day)[1]
    rows += [
        {**template, "order_id": f"O{day:03d}9001", "amount": -50},                 # negative
        {**template, "order_id": f"O{day:03d}9002", "amount": "abc"},               # wrong type
        {**template, "order_id": f"O{day:03d}9003", "customer_id": ""},             # missing key
        {**template, "order_id": f"O{day:03d}9004", "order_date": "2099-01-01"},    # future date
        {**template, "order_id": f"O{day:03d}9005", "customer_id": "C99999"},       # unknown customer
        dict(template),                                                             # duplicate
    ]
    if drift:  # the source team renames a column without telling anyone
        rows = [{("order_total" if k == "amount" else k): v for k, v in r.items()} | {"channel": "web"}
                for r in rows]
    return rows


def payments(day: int) -> list:
    rng = random.Random(f"payments-{day}")
    orders_today = _base_orders(day)
    rows = []
    for i, order in enumerate(rng.sample(orders_today, int(len(orders_today) * 0.75))):
        rows.append({
            "payment_id": f"P{day:03d}{i:04d}", "order_id": order["order_id"], "paid_amount": order["amount"],
            "payment_date": order["order_date"], "method": rng.choice(["upi", "upi", "card", "netbanking", "cash"]),
            "updated_at": _stamp(day, 18),
        })
    rows.append(dict(rows[0]))                                                      # duplicate
    rows.append({**rows[1], "payment_id": f"P{day:03d}9001", "order_id": "O000000"})  # unknown order
    return rows


def _csv(rows: list) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def write_day(landing: str, day: int, drift: bool = False) -> None:
    folder = Path(landing)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = (START + timedelta(days=day - 1)).isoformat()
    lines = [json.dumps(r) for r in orders(day, drift)]
    lines.append('{"order_id": "broken", ')                                         # corrupt line
    files = {
        f"customers_{stamp}.csv": _csv(customers(day)),
        f"orders_{stamp}.jsonl": "\n".join(lines) + "\n",
        f"payments_{stamp}.csv": _csv(payments(day)),
    }
    for name, content in files.items():
        (folder / name).write_text(content, encoding="utf-8", newline="\n")
