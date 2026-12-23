"""Treatment plan money maths. Everything is whole fils (integers).

Rounding follows the README: round one part, get the other by subtraction,
so parts always add up exactly.
"""

import calendar
from dataclasses import dataclass
from datetime import date

VAT_PERCENT = {"zero_rated": 0, "standard": 5}


def round_div(numerator: int, denominator: int) -> int:
    """Integer division rounded half up (amounts here are never negative)."""
    return (2 * numerator + denominator) // (2 * denominator)


@dataclass
class LineTotal:
    price: int  # before discount and VAT
    discount: int  # this line's share of the plan discount
    net: int  # price - discount
    vat: int
    total: int  # net + vat (what the patient pays for this line)


def plan_totals(items: list[tuple[int, str]], discount: int) -> list[LineTotal]:
    """Work out each line of a plan from (price, vat_category) pairs.

    The discount is taken off before VAT, shared between lines in proportion to
    their price. Shares are rounded down and the leftover fils go to the lines
    with the largest remainders, so the shares add up to the discount exactly
    and no line's share is more than its price.
    """
    subtotal = sum(price for price, _ in items)
    if discount > subtotal:
        raise ValueError("Discount is larger than the plan's price")

    shares = [0] * len(items)
    if discount:
        exact = [(discount * price, i) for i, (price, _) in enumerate(items)]
        shares = [numerator // subtotal for numerator, _ in exact]
        leftover = discount - sum(shares)
        by_remainder = sorted(exact, key=lambda e: (-(e[0] % subtotal), e[1]))
        for _, i in by_remainder[:leftover]:
            shares[i] += 1

    lines = []
    for (price, category), share in zip(items, shares):
        net = price - share
        vat = round_div(net * VAT_PERCENT[category], 100)
        lines.append(LineTotal(price=price, discount=share, net=net, vat=vat, total=net + vat))
    return lines


def add_months(start: date, months: int) -> date:
    """Same day N months later, or the month's last day if it is shorter (31 Jan -> 28 Feb)."""
    month_index = start.month - 1 + months
    year, month = start.year + month_index // 12, month_index % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def build_schedule(
    total: int,
    deposit: int,
    deposit_date: date,
    instalments: int,
    first_due_date: date | None,
    interval_months: int = 1,
) -> list[tuple[date, int]]:
    """Deposit plus equal instalments; the last instalment is the remaining balance.

    Returns (due_date, amount) pairs that add up to `total` exactly.
    """
    if total <= 0:
        raise ValueError("The plan's total must be above zero")
    if not 0 <= deposit <= total:
        raise ValueError("Deposit must be between zero and the plan's total")
    remaining = total - deposit
    if remaining and instalments < 1:
        raise ValueError("Add at least one instalment, or make the deposit the full total")
    if not remaining and instalments:
        raise ValueError("The deposit already covers the full total")
    if instalments and first_due_date is None:
        raise ValueError("first_due_date is needed for instalments")
    if instalments and first_due_date < deposit_date:
        raise ValueError("Instalments can't be due before the deposit")
    if instalments > remaining:
        raise ValueError("Too many instalments for the remaining amount")

    schedule = [(deposit_date, deposit)] if deposit else []
    each = remaining // instalments if instalments else 0
    for i in range(instalments):
        amount = remaining - each * (instalments - 1) if i == instalments - 1 else each
        schedule.append((add_months(first_due_date, i * interval_months), amount))
    return schedule
