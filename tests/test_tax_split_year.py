from decimal import Decimal

import pytest

from bittytax.bt_types import TaxRules, Year
from bittytax.tax import CalculateCapitalGains


@pytest.mark.parametrize(
    "gain_before, gain_after, taxable_before, taxable_after",
    [
        (50000, 20000, 50000, 17000),
        (50000, -30000, 17000, 0),
        (-30000, 50000, 0, 17000),
        (20000, -20000, 0, 0),
        (-5000, -5000, 0, 0),
        (10000, 1000, 8000, 0),
    ],
)
def test_split_year_offsets_losses(
    gain_before: int, gain_after: int, taxable_before: int, taxable_after: int
) -> None:
    cgains = CalculateCapitalGains(Year(2025), TaxRules.UK_INDIVIDUAL)
    cgains.split_totals["gain_before"] = Decimal(gain_before)
    cgains.split_totals["gain_after"] = Decimal(gain_after)

    cgains.tax_estimate_cgt()

    assert cgains.cgt_estimate["taxable_gain"] == taxable_before
    assert cgains.cgt_estimate_split["taxable_gain"] == taxable_after
