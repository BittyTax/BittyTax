from decimal import Decimal
from typing import List

import pytest

from bittytax.bt_types import TrType
from bittytax.conv.datafile import DataFile
from bittytax.conv.dataparser import DataParser
from bittytax.conv.parsers.revolut import WALLET

HEADER = ["Symbol", "Type", "Quantity", "Price", "Value", "Fees", "Date"]


def fiat(
    symbol: str, side: str, value: str, fee: str = "£0.00", date: str = "Oct 29, 2026, 3:24:11PM"
) -> List[str]:
    return [symbol, side, "", "", value, fee, date]


@pytest.mark.parametrize("reverse", [False, True])
def test_fiat_exchange(reverse: bool) -> None:
    rows = [fiat("GBP", "Buy", "£10"), fiat("USD", "Sell", "$13")]
    if reverse:
        rows.reverse()
    data = DataFile(DataParser.match_header(HEADER, 0), iter(rows))
    data.parse()
    assert all(row.failure is None for row in data.data_rows)
    (trade,) = [row.t_record for row in data.data_rows if row.t_record]
    assert trade.wallet == WALLET
    assert trade.t_type == TrType.TRADE
    assert (trade.buy_asset, trade.buy_quantity) == ("GBP", Decimal("10"))
    assert (trade.sell_asset, trade.sell_quantity) == ("USD", Decimal("13"))


@pytest.mark.parametrize(
    "other_rows",
    [
        [],
        [fiat("USD", "Sell", "$13"), fiat("EUR", "Buy", "€12")],
        [fiat("USD", "Sell", "$13", date="Oct 29, 2026, 3:24:12PM")],
        [fiat("USD", "Buy", "$13")],
        [fiat("GBP", "Sell", "£13")],
        [fiat("USD", "Sell", "$13", "£0.20")],
        [fiat("USD", "Sell", "£13")],
        [fiat("USD", "Sell", "$1,3")],
        [fiat("USD", "Sell", "$0")],
    ],
    ids=[
        "missing",
        "ambiguous",
        "different_time",
        "side",
        "currency",
        "fee",
        "value",
        "grouping",
        "zero",
    ],
)
def test_uncertain_exchange_is_reported(other_rows: List[List[str]]) -> None:
    rows = [fiat("GBP", "Buy", "£10")] + other_rows
    data = DataFile(DataParser.match_header(HEADER, 0), iter(rows))
    data.parse()
    assert len(data.failures) == len(rows)
    assert all(row.t_record is None for row in data.data_rows)


def test_crypto_buy() -> None:
    parser = DataParser.match_header(HEADER, 0)
    fields = ["BTC", "Buy", "0.1", "£100.00", "£10.00", "£0.00", "Oct 29, 2026, 3:25:11PM"]
    data = DataFile(parser, iter([fields]))
    data.parse()
    row = data.data_rows[0]
    assert row.t_record is not None
    assert row.t_record.buy_asset == "BTC"
