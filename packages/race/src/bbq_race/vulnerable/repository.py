"""Intentionally vulnerable TOCTOU implementation (check-then-act)."""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bbq_db.models import Coupon
from bbq_race.demo_state import get_accepted_uses, record_accepted_use
from bbq_race.schemas import CouponOut, RedemptionOut


class VulnerableCouponRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, code: str) -> CouponOut | None:
        coupon = await self._session.scalar(select(Coupon).where(Coupon.code == code))
        if coupon is None:
            return None
        return CouponOut.model_validate(coupon).model_copy(
            update={"accepted_uses": get_accepted_uses(code)}
        )

    async def redeem(self, code: str) -> RedemptionOut | None:
        coupon = await self._session.scalar(select(Coupon).where(Coupon.code == code))
        if coupon is None or coupon.uses_left <= 0:
            return None

        # This intentional delay makes the race easier to reproduce.
        # The vulnerability exists without the delay; it only widens the race window.
        await asyncio.sleep(0.15)
        coupon.uses_left -= 1
        await self._session.commit()
        accepted_uses = record_accepted_use(code)
        return RedemptionOut(
            code=coupon.code,
            discount_percent=coupon.discount_percent,
            uses_left=coupon.uses_left,
            accepted_uses=accepted_uses,
        )
