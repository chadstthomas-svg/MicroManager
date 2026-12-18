"""Minimal host-side decision log. The host retains the trusted head separately."""

import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import Field

from .file_intake import Hash, Strict
from .governance import Signature, canonical, check, message, sign
from .lifecycle import digest

GENESIS = "0" * 64


class Event(Strict):
    previous: Hash
    at: int
    purge_after: int
    approval: Hash
    receipt: Hash
    refused: bool
    disclosed: int = Field(ge=0, le=8)
    reviewed: int = Field(ge=0, le=8)


class Record(Strict):
    event: Event
    signature: Signature

    @property
    def head(self):
        return digest(canonical(self.model_dump()))


def record(gate, raw, selection, disclosed, previous, purge_after, signer):
    """After verification, return only counts and commitments to the host's storage layer."""
    verified = gate.verify(raw, selection)
    now = int(time.time())
    check(purge_after > now)
    event = Event(
        previous=previous,
        at=now,
        purge_after=purge_after,
        approval=digest(gate.ticket.signature.encode()),
        receipt=digest(canonical(verified)),
        refused=verified["status"] == "denied",
        disclosed=disclosed,
        reviewed=sum(row["status"] == "review" for row in verified.get("records", [])),
    )
    return Record(event=event, signature=sign(event, signer))


def verify_log(records, public_key, expected_head, anchor=GENESIS):
    last = anchor
    key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key))
    for row in records:
        try:
            key.verify(bytes.fromhex(row.signature), message(row.event))
        except InvalidSignature:
            raise ValueError("Invalid event signature") from None
        if row.event.previous != last or row.event.purge_after <= row.event.at:
            raise ValueError("Invalid audit chain")
        last = row.head
    if last != expected_head:
        raise ValueError("Missing audit records")
    return last
