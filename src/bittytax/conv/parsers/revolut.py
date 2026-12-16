# -*- coding: utf-8 -*-
# (c) Nano Nano Ltd 2025

import re
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Dict, List, Optional

from typing_extensions import Unpack

from ...bt_types import TrType
from ...config import config
from ..dataparser import DataParser, ParserArgs, ParserType
from ..exceptions import DataRowError, UnexpectedTypeError
from ..out_record import TransactionOutRecord

if TYPE_CHECKING:
    from ..datarow import DataRow

WALLET = "Revolut"


def parse_revolut(
    data_rows: List["DataRow"], parser: DataParser, **_kwargs: Unpack[ParserArgs]
) -> None:
    exchanges: Dict[datetime, List["DataRow"]] = {}
    for row in data_rows:
        fields = row.row_dict
        try:
            row.timestamp = DataParser.parse_timestamp(fields["Date"], tz=config.local_timezone)
            if (
                fields["Type"] in ("Buy", "Sell")
                and fields["Symbol"] in config.fiat_list
                and not fields["Quantity"]
                and not fields["Price"]
            ):
                exchanges.setdefault(row.timestamp, []).append(row)
            else:
                _parse_row(row, parser)
        except DataRowError as exc:
            row.failure = exc
        except (ValueError, ArithmeticError) as exc:
            if config.debug:
                raise
            row.failure = exc

    for group in exchanges.values():
        try:
            _parse_exchange(group)
        except ValueError as exc:
            for row in group:
                row.failure = exc


def _parse_exchange(group: List["DataRow"]) -> None:
    # The export has no exchange ID. Never guess between multiple trades in one second.
    sides = {row.row_dict["Type"]: row for row in group}
    if len(group) != 2 or len(sides) != 2:
        raise ValueError("Expected exactly one Revolut fiat Buy and Sell at the same time")
    buy, sell = sides["Buy"], sides["Sell"]
    if buy.row_dict["Symbol"] == sell.row_dict["Symbol"]:
        raise ValueError("Expected different currencies for a Revolut fiat exchange")
    buy.t_record = TransactionOutRecord(
        TrType.TRADE,
        buy.timestamp,
        buy_quantity=_exchange_amount(buy),
        buy_asset=buy.row_dict["Symbol"],
        sell_quantity=_exchange_amount(sell),
        sell_asset=sell.row_dict["Symbol"],
        wallet=WALLET,
    )


def _exchange_amount(row: "DataRow") -> Decimal:
    fields = row.row_dict
    # A non-zero fee could be repeated on both legs. Flag it instead of double counting.
    if fields["Fees"] and not re.fullmatch(r"[£€$]?0(?:\.0+)?", fields["Fees"]):
        raise ValueError("Check the fee on this Revolut fiat exchange")
    prefix = {"GBP": "£", "EUR": "€", "USD": "$"}.get(fields["Symbol"])
    match = re.fullmatch(r"([£€$]?)([0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(\.[0-9]+)?", fields["Value"])
    if not match or (match[1] and match[1] != prefix):
        raise ValueError("Unexpected Revolut fiat exchange value or currency")
    amount = Decimal((match[2] + (match[3] or "")).replace(",", ""))
    if amount <= 0:
        raise ValueError("Expected a positive Revolut fiat exchange amount")
    return amount


def _parse_row(data_row: "DataRow", parser: DataParser) -> None:
    row_dict = data_row.row_dict

    value = _get_fiat_value(row_dict["Value"], data_row.timestamp)
    fee_value = _get_fiat_value(row_dict["Fees"], data_row.timestamp)

    if row_dict["Type"] == "Receive":
        data_row.t_record = TransactionOutRecord(
            TrType.DEPOSIT,
            data_row.timestamp,
            buy_quantity=Decimal(row_dict["Quantity"].replace(",", "")),
            buy_asset=row_dict["Symbol"],
            buy_value=value,
            fee_quantity=fee_value,
            fee_asset=config.ccy,
            wallet=WALLET,
        )
    elif row_dict["Type"] == "Send":
        data_row.t_record = TransactionOutRecord(
            TrType.WITHDRAWAL,
            data_row.timestamp,
            sell_quantity=Decimal(row_dict["Quantity"].replace(",", "")),
            sell_asset=row_dict["Symbol"],
            sell_value=value,
            fee_quantity=fee_value,
            fee_asset=config.ccy,
            wallet=WALLET,
        )
    elif row_dict["Type"] == "Buy":
        data_row.t_record = TransactionOutRecord(
            TrType.TRADE,
            data_row.timestamp,
            buy_quantity=Decimal(row_dict["Quantity"].replace(",", "")),
            buy_asset=row_dict["Symbol"],
            sell_quantity=value,
            sell_asset=config.ccy,
            fee_quantity=fee_value,
            fee_asset=config.ccy,
            wallet=WALLET,
        )
    elif row_dict["Type"] == "Sell":
        data_row.t_record = TransactionOutRecord(
            TrType.TRADE,
            data_row.timestamp,
            buy_quantity=value,
            buy_asset=config.ccy,
            sell_quantity=Decimal(row_dict["Quantity"].replace(",", "")),
            sell_asset=row_dict["Symbol"],
            fee_quantity=fee_value,
            fee_asset=config.ccy,
            wallet=WALLET,
        )
    elif row_dict["Type"] == "Learn reward":
        data_row.t_record = TransactionOutRecord(
            TrType.INCOME,
            data_row.timestamp,
            buy_quantity=Decimal(row_dict["Quantity"].replace(",", "")),
            buy_asset=row_dict["Symbol"],
            wallet=WALLET,
        )
    elif row_dict["Type"] == "Staking reward":
        data_row.t_record = TransactionOutRecord(
            TrType.STAKING_REWARD,
            data_row.timestamp,
            buy_quantity=Decimal(row_dict["Quantity"].replace(",", "")),
            buy_asset=row_dict["Symbol"],
            wallet=WALLET,
        )
    elif row_dict["Type"] in ("Stake", "Unstake"):
        # Skip internal transfers
        return
    else:
        raise UnexpectedTypeError(parser.in_header.index("Type"), "Type", row_dict["Type"])


def _get_fiat_value(value_str: str, timestamp: datetime) -> Optional[Decimal]:
    if not value_str:
        return None

    match = re.match(r"^([£€$]?)([\d|,]+\.\d{2})$", value_str)
    if match:
        symbol = match.group(1)
        value = match.group(2).replace(",", "")

        if symbol == "£":
            return DataParser.convert_currency(value, "GBP", timestamp)
        if symbol == "€":
            return DataParser.convert_currency(value, "EUR", timestamp)
        if symbol == "$":
            return DataParser.convert_currency(value, "USD", timestamp)

    raise RuntimeError(f"Unexpected fiat value: {value_str}")


DataParser(
    ParserType.EXCHANGE,
    "Revolut",
    ["Symbol", "Type", "Quantity", "Price", "Value", "Fees", "Date"],
    worksheet_name="Revolut",
    all_handler=parse_revolut,
)
