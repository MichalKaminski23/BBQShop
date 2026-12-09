"""Process-local counters used only to visualize GRILL10 demo redemptions."""

DEMO_COUPON_CODE = "GRILL10"
_accepted_uses = 0


def get_accepted_uses(code: str = DEMO_COUPON_CODE) -> int:
    """Return successful demo redemptions observed by this API process."""
    return _accepted_uses if code == DEMO_COUPON_CODE else 0


def record_accepted_use(code: str) -> int:
    """Count a successful GRILL10 redemption and return the updated count."""
    global _accepted_uses
    if code == DEMO_COUPON_CODE:
        _accepted_uses += 1
    return get_accepted_uses(code)


def reset_accepted_uses() -> None:
    """Clear the in-memory demo counter when GRILL10 is reset."""
    global _accepted_uses
    _accepted_uses = 0
