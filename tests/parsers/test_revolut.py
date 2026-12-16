import pytest

from bittytax.conv.dataparser import DataParser
from bittytax.conv.datarow import DataRow
from bittytax.conv.parsers.revolut import parse_revolut

HEADER = ["Symbol", "Type", "Quantity", "Price", "Value", "Fees", "Date"]


@pytest.mark.parametrize("symbol,side,value", [("GBP", "Buy", "£10.00"), ("USD", "Sell", "$13")])
def test_fiat_exchange(symbol: str, side: str, value: str) -> None:
    parser = DataParser.match_header(HEADER, 0)
    fields = [symbol, side, "", "", value, "£0.00", "Oct 29, 2026, 3:24:11PM"]
    row = DataRow(1, fields, HEADER, "Revolut")
    parse_revolut(row, parser)
    assert row.t_record is None


def test_crypto_buy() -> None:
    parser = DataParser.match_header(HEADER, 0)
    fields = ["BTC", "Buy", "0.1", "£100.00", "£10.00", "£0.00", "Oct 29, 2026, 3:25:11PM"]
    row = DataRow(1, fields, HEADER, "Revolut")
    parse_revolut(row, parser)
    assert row.t_record is not None
    assert row.t_record.buy_asset == "BTC"
