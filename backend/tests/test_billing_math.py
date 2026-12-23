from app.billing import Split, split_credit, split_payment

# README example plan: implant AED 5,000 (0%) + whitening AED 1,000 (5%) = AED 6,050.00
PLAN = dict(plan_total=605000, plan_zero_total=500000, plan_vat=5000)


def test_readme_deposit_example():
    split = split_payment(200000, **PLAN, zero_so_far=0, vat_so_far=0, is_last=False)
    assert split.zero_rated == 165289  # AED 1,652.89
    assert split.standard + split.vat == 34711  # AED 347.11
    assert split.vat == 1653  # AED 16.53
    assert split.total == 200000


def test_payments_add_up_to_the_plan_exactly():
    zero = vat = paid = 0
    for amount in [200000, 33333, 33333, 33333, 77777, 1]:
        split = split_payment(amount, **PLAN, zero_so_far=zero, vat_so_far=vat, is_last=False)
        assert split.total == amount
        zero, vat, paid = zero + split.zero_rated, vat + split.vat, paid + amount
    last = split_payment(605000 - paid, **PLAN, zero_so_far=zero, vat_so_far=vat, is_last=True)
    assert zero + last.zero_rated == 500000
    assert vat + last.vat == 5000
    assert paid + last.total == 605000


def test_all_zero_rated_or_all_standard():
    only_zero = split_payment(1000, 5000, 5000, 0, 0, 0, False)
    assert (only_zero.zero_rated, only_zero.vat) == (1000, 0)
    only_standard = split_payment(1050, 10500, 0, 500, 0, 0, False)
    assert (only_standard.zero_rated, only_standard.standard, only_standard.vat) == (0, 1000, 50)


def test_partial_then_full_credit_reverses_the_invoice_exactly():
    invoice = Split(zero_rated=165289, standard=33058, vat=1653)
    first = split_credit(50000, invoice, Split(0, 0, 0))
    assert first.total == 50000
    rest = split_credit(150000, invoice, first)
    assert rest.total == 150000
    assert first.zero_rated + rest.zero_rated == invoice.zero_rated
    assert first.vat + rest.vat == invoice.vat
    assert first.standard + rest.standard == invoice.standard
