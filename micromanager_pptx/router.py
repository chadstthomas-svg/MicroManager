"""Only data crosses the Hub boundary. Never execute downloaded code."""

import hashlib
import json
import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .hub import artifact
from .model import predict

DIGEST = "2e8be38f91a816a24401377fe1a172da2cb24d7c7f62195ebfed6976e2564b07"


def verify(raw):
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError(
            "Router.json checksum mismatch. Use the pinned model from Tablinum."
        )
    return json.loads(raw)


def load_model():
    if os.getenv("MICROMANAGER_SUITE_SLIDES") == "1":
        return verify(artifact("Office", "slides.json"))
    if not os.getenv("MICROMANAGER_HOME"):
        override = os.getenv("MICROMANAGER_MODEL")
        cache = Path.home() / ".cache" / "micromanager-pptx" / DIGEST / "Router.json"
        if override:
            return verify(Path(override).expanduser().read_bytes())
        if cache.is_file():
            return verify(cache.read_bytes())
    return verify(artifact("PPTX", "Router.json"))


class Signal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    label: Literal["idle", "review_region", "review_page", "inspect_overlay", "wait"]
    score: float = Field(ge=0, le=1)
    advice: Literal[
        "idle",
        "review_region",
        "review_page",
        "inspect_overlay",
        "wait",
        "verify_state",
    ]


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    kind: Literal["picture", "chart", "table", "text"]
    has_source: bool
    moving: bool
    changed_pixels: int = Field(ge=0, le=960 * 540)
    region: list[float] = Field(min_length=4, max_length=4)
    ncs1: Signal
    ncs2: Signal

    @model_validator(mode="after")
    def valid_bounds(self):
        left, top, right, bottom = self.region
        if not (0 <= left <= right <= 1 and 0 <= top <= bottom <= 1):
            raise ValueError("Expected normalized left, top, right, bottom coordinates")
        return self


def score(obs):
    if not obs.has_source:
        return {
            "vote": "defer",
            "next_step": "obtain_approved_source",
            "tree_used": False,
        }
    if obs.moving:
        return {
            "vote": "abstain",
            "next_step": "wait_for_stable_render",
            "tree_used": False,
        }
    model = load_model()
    vote, support = predict(model, obs.model_dump())
    uncertain = (
        support < model["threshold"]
        or not obs.changed_pixels
        or any(
            s.advice in ("wait", "verify_state") or s.label == "wait"
            for s in (obs.ncs1, obs.ncs2)
        )
    )
    return {
        "vote": vote,
        "leaf_support": support,
        "threshold": model["threshold"],
        "tree_used": True,
        "next_step": "review" if uncertain else "verify_" + vote,
        "edit_authorized": False,
    }


def example():
    return score(
        Observation.model_validate_json(
            Path(__file__).with_name("example.json").read_bytes()
        )
    )
