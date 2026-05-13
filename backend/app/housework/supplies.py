from __future__ import annotations

from sqlmodel import Session, select

from ..models import HouseworkSupply


def list_low_stock_supplies(session: Session) -> list[HouseworkSupply]:
    supplies = list(
        session.exec(
            select(HouseworkSupply)
            .where(HouseworkSupply.active == True, HouseworkSupply.staple == True)  # noqa: E712
            .order_by(HouseworkSupply.category, HouseworkSupply.name)
        ).all()
    )
    return [
        supply
        for supply in supplies
        if supply.low_stock_threshold is not None and (supply.quantity or 0) <= supply.low_stock_threshold
    ]

