from .allocate import allocate
from .capacity_check import capacity_check
from .close import close
from .collect_payment import collect_payment
from .dispatch import dispatch
from .intake import intake
from .payout import payout
from .qc import qc
from .quote import quote
from .recover import recover
from .track import track

NODES = {
    "intake": intake,
    "quote": quote,
    "capacity_check": capacity_check,
    "allocate": allocate,
    "track": track,
    "recover": recover,
    "qc": qc,
    "dispatch": dispatch,
    "collect_payment": collect_payment,
    "payout": payout,
    "close": close,
}

# Where each node may hand over to (section 10 "Goes to").
EDGES = {
    "intake": ["quote"],
    "quote": ["capacity_check"],
    "capacity_check": ["allocate"],
    "allocate": ["track", "recover"],
    "track": ["recover", "qc", "dispatch"],
    "recover": ["track"],
    "qc": ["track"],
    "dispatch": ["collect_payment"],
    "collect_payment": ["payout"],
    "payout": ["close"],
    "close": [],
}
