# Race Conditions

This module demonstrates a TOCTOU race while redeeming the one-use `GRILL10`
coupon. The coupon grants a 10% discount and starts with one available use. The
demo page is available at `/promocje`.

## Promotion page

The demo cart uses a base price of PLN 100. Every accepted redemption adds a
demonstration discount of PLN 10, and the final price is capped at PLN 0. This
visualizes the race condition; it does not create an order.

The **Wykorzystaj kupon** button sends one request. In `secure`, one request is
accepted and the price becomes PLN 90. In `vulnerable`, concurrent redemptions
can be accepted more than once, and ten or more accepted requests reduce the
demo price to PLN 0. The number of vulnerable successes depends on concurrency
and system load, so use the detector below to run repeatable batches.

The **Resetuj kupon** button restores the coupon in the database and clears the
counter shown on the page. It does not create or delete orders. The page polls
the API once per second, so it also reflects requests sent through Burp Repeater.
The accepted-redemption counter lives in the API process memory and assumes a
single API process.

## Select a variant

Set one value in `.env`:

```dotenv
BBQ_MODULE_RACE=vulnerable
```

Restart the API after changing the variant so it loads the new configuration.
Set the value to `secure` to enable the atomic implementation:

```dotenv
BBQ_MODULE_RACE=secure
```

The active variant is shown on `/promocje` and by `GET /api/modules`.

## Run the detector

From the project root, run:

```sh
uv run python scripts/race_detector.py
```

Before each of its five series, the detector resets `GRILL10` through the API.
This restores one available use and clears the demo counter shown on the page.
Each series sends 20 concurrent requests and checks how many were accepted.
After the run, the page displays the result of the last series.

Expected results:

- `vulnerable`: `VULNERABLE`, because more than one request can redeem the
  single-use coupon.
- `secure`: `NO_RACE_OBSERVED`, with one `200` and nineteen `409` responses per
  series.
- `INCONCLUSIVE`: the detector could not verify a series because of a reset,
  connection, timeout, or server error. This is not evidence that the module is
  secure.

Example output for the vulnerable variant:

```text
Result: VULNERABLE
Series 1: accepted=15, HTTP statuses={'200': 15, '409': 5}, valid=True
```

Example output for the secure variant:

```text
Result: NO_RACE_OBSERVED
Series 1: accepted=1, HTTP statuses={'409': 19, '200': 1}, valid=True
```

The order of status codes can vary. The `accepted` count and HTTP status counts
show the result that matters.

## Vulnerability location

### Vulnerable implementation

In [`vulnerable/repository.py`](src/bbq_race/vulnerable/repository.py), the
coupon is read and checked before it is updated:

```python
coupon = await self._session.scalar(select(Coupon).where(Coupon.code == code))
if coupon is None or coupon.uses_left <= 0:
    return None

await asyncio.sleep(0.15)
coupon.uses_left -= 1
await self._session.commit()
```

Concurrent requests can both read `uses_left == 1` and pass the check before
either one writes the update. The 150 ms delay makes the race easier to observe;
the vulnerability comes from separating the check and update.

### Secure implementation

In [`secure/repository.py`](src/bbq_race/secure/repository.py), the availability
check and decrement are one conditional SQL statement:

```python
result = await self._session.execute(
    update(Coupon)
    .where(Coupon.code == code, Coupon.uses_left > 0)
    .values(uses_left=Coupon.uses_left - 1)
    .returning(Coupon.discount_percent, Coupon.uses_left)
)
redeemed = result.one_or_none()
if redeemed is None:
    await self._session.rollback()
    return None

await self._session.commit()
```

PostgreSQL atomically updates the row only while a use remains available. The
other concurrent requests receive no row from `RETURNING`, so the API responds
with HTTP `409`. The transaction commits after a successful update.

The router selects the implementation in
[`router.py`](src/bbq_race/router.py). The detector lives in
[`scripts/race_detector.py`](../../scripts/race_detector.py), resets only
`GRILL10` through the API, then sends concurrent HTTP requests.
