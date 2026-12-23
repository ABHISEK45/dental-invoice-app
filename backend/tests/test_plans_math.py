from datetime import date

import pytest

from app.plans import add_months, build_schedule, plan_totals


def test_readme_example_plan():
    implant, whitening = plan_totals([(500000, "zero_rated"), (100000, "standard")], 0)
    assert (implant.vat, implant.total) == (0, 500000)
    assert (whitening.vat, whitening.total) == (5000, 105000)


def test_discount_shared_by_price_and_adds_up():
    lines = plan_totals([(500000, "zero_rated"), (100000, "standard")], 60000)
    assert [line.discount for line in lines] == [50000, 10000]
    assert lines[1].vat == 4500  # 5% of 90,000 fils
    assert sum(line.total for line in lines) == 450000 + 94500


def test_discount_rounding_never_loses_a_fil():
    for discount in range(0, 301):
        lines = plan_totals([(100, "zero_rated"), (100, "standard"), (100, "zero_rated")], discount)
        assert sum(line.discount for line in lines) == discount
        assert all(0 <= line.discount <= line.price for line in lines)


def test_full_discount_and_free_items():
    lines = plan_totals([(0, "standard"), (999, "standard")], 999)
    assert [line.net for line in lines] == [0, 0]


def test_discount_larger_than_price():
    with pytest.raises(ValueError):
        plan_totals([(1000, "zero_rated")], 1001)


def test_vat_rounds_half_up():
    (line,) = plan_totals([(10, "standard")], 0)  # 0.5 fils of VAT
    assert line.vat == 1


def test_add_months_end_of_month():
    assert add_months(date(2027, 1, 31), 1) == date(2027, 2, 28)
    assert add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)
    assert add_months(date(2026, 11, 15), 3) == date(2027, 2, 15)


def test_schedule_last_instalment_is_the_balance():
    schedule = build_schedule(605000, 200000, date(2027, 1, 5), 3, date(2027, 2, 5))
    assert schedule == [
        (date(2027, 1, 5), 200000),
        (date(2027, 2, 5), 135000),
        (date(2027, 3, 5), 135000),
        (date(2027, 4, 5), 135000),
    ]
    uneven = build_schedule(100000, 0, date(2027, 1, 1), 3, date(2027, 1, 1))
    assert [amount for _, amount in uneven] == [33333, 33333, 33334]


def test_schedule_deposit_only():
    assert build_schedule(5000, 5000, date(2027, 1, 1), 0, None) == [(date(2027, 1, 1), 5000)]


@pytest.mark.parametrize(
    "args",
    [
        (0, 0, date(2027, 1, 1), 1, date(2027, 1, 1)),  # nothing to pay
        (1000, 2000, date(2027, 1, 1), 1, date(2027, 1, 1)),  # deposit over total
        (1000, 500, date(2027, 1, 1), 0, None),  # balance left with no instalments
        (1000, 1000, date(2027, 1, 1), 2, date(2027, 2, 1)),  # nothing left to split
        (1000, 0, date(2027, 1, 1), 2, None),  # no first due date
        (1000, 0, date(2027, 2, 1), 2, date(2027, 1, 1)),  # instalment before deposit
        (3, 0, date(2027, 1, 1), 4, date(2027, 1, 1)),  # zero-fils instalments
    ],
)
def test_schedule_rejects_bad_input(args):
    with pytest.raises(ValueError):
        build_schedule(*args)
