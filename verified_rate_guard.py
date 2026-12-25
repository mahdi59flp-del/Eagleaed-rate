"""Candidate policy only. No network, Telegram calls, scheduler, or storefront mutation."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import median

OFFSET_TOMAN = 500
MIN_MOVE = 200
MAX_DISAGREEMENT = 200
MAX_AGE = timedelta(minutes=15)
MAX_FUTURE = timedelta(minutes=1)
MIN_INTERVAL = timedelta(minutes=5)

@dataclass(frozen=True)
class Quote:
    source: str
    origin: str
    market: str
    instrument: str
    side: str
    unit: str
    timestamp: datetime
    value: int
    direct: bool
    permitted: bool

@dataclass(frozen=True)
class State:
    last_published: int
    last_time: datetime
    last_market_timestamp: datetime
    manual_until: datetime | None = None
    pending: bool = False

@dataclass(frozen=True)
class Decision:
    reason: str
    market: int | None = None
    channel: int | None = None
    timestamp: datetime | None = None

def evaluate(quotes: list[Quote], state: State, now: datetime,
             *, target_market: str, target_instrument: str) -> Decision:
    """Source adapters must verify permission and independently sourced direct quote.
    No cross-rate conversion except exact 10:1 normalization from old IRR to IRT.
    No fallback to USD-derived, stale or differently sided/instrumented data.
    State pending denotes an ambiguous Telegram attempt; reconcile before any retry.
    """
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("UTC-aware clock required")
    if state.pending:
        return Decision("reconcile-pending")
    if state.manual_until is not None and now < state.manual_until:
        return Decision("owner-manual-hold")
    approved = {}
    for q in quotes:
        if (not q.source or not q.origin or not q.permitted or not q.direct
                or q.market != target_market or q.instrument != target_instrument
                or q.side != "sell" or q.timestamp.tzinfo is None
                or q.timestamp.utcoffset() is None
                or not now - MAX_AGE <= q.timestamp <= now + MAX_FUTURE
                or type(q.value) is not int):
            continue
        if q.unit == "IRT":
            value = q.value
        elif q.unit == "IRR" and q.value % 10 == 0:
            value = q.value // 10
        else:
            continue
        if not 1_000 <= value <= 1_000_000:
            continue
        old = approved.get(q.origin)
        if old is not None and old != (value, q.timestamp):
            return Decision("ambiguous-origin")
        approved[q.origin] = (value, q.timestamp)
    if len(approved) < 2:
        return Decision("insufficient-independent-quotes")
    prices = [v[0] for v in approved.values()]
    if max(prices) - min(prices) > MAX_DISAGREEMENT:
        return Decision("sources-disagree")
    # Integer median; conservative ceil for half a Toman.
    middle = int(median(prices) + 0.5)
    timestamp = min(v[1] for v in approved.values())
    channel = middle + OFFSET_TOMAN
    if timestamp <= state.last_market_timestamp:
        return Decision("no-new-verified-market", middle, channel, timestamp)
    if abs(channel - state.last_published) < MIN_MOVE:
        return Decision("below-threshold", middle, channel, timestamp)
    if now - state.last_time < MIN_INTERVAL:
        return Decision("cooldown", middle, channel, timestamp)
    return Decision("eligible", middle, channel, timestamp)
