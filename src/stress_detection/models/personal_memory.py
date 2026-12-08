"""Guarded two-timescale personal baseline memory with commit and rollback."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np


MODALITY_TOKEN_KEYS = ("hr_mean", "gsr_mean", "temp_mean")


@dataclass
class MemoryState:
    center: np.ndarray
    scale: np.ndarray
    count: int = 1

    def to_dict(self) -> dict:
        return {
            "center": self.center.astype(float).tolist(),
            "scale": self.scale.astype(float).tolist(),
            "count": int(self.count),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MemoryState":
        return cls(
            center=np.asarray(data["center"], dtype=float),
            scale=np.asarray(data["scale"], dtype=float),
            count=int(data.get("count", 1)),
        )


@dataclass
class CandidateState:
    observations: list[np.ndarray] = field(default_factory=list)
    age: int = 0


@dataclass(frozen=True)
class GuardResult:
    probability: float
    personal_probability: float | None
    decision: Literal["baseline", "stress", "uncertain"]
    abstained: bool
    disagreement: float
    adaptation_state: str


class GuardedPersonalMemory:
    """State machine that quarantines every proposed baseline update."""

    def __init__(
        self,
        default_scale: np.ndarray,
        *,
        quality_min: float = 0.6,
        uncertainty_max: float = 0.72,
        disagreement_max: float = 0.35,
        baseline_probability_max: float = 0.3,
        candidate_horizon: int = 3,
        fast_alpha: float = 0.15,
        slow_alpha: float = 0.03,
        slow_commit_interval: int = 4,
    ):
        scale = np.asarray(default_scale, dtype=float)
        if scale.shape != (3,) or np.any(scale <= 0):
            raise ValueError("default_scale must contain three positive values")
        self.default_scale = scale
        self.quality_min = float(quality_min)
        self.uncertainty_max = float(uncertainty_max)
        self.disagreement_max = float(disagreement_max)
        self.baseline_probability_max = float(baseline_probability_max)
        self.candidate_horizon = int(candidate_horizon)
        self.fast_alpha = float(fast_alpha)
        self.slow_alpha = float(slow_alpha)
        self.slow_commit_interval = int(slow_commit_interval)
        self.fast: MemoryState | None = None
        self.slow: MemoryState | None = None
        self.candidate: CandidateState | None = None
        self.commits = 0
        self.rollbacks = 0

    @property
    def initialized(self) -> bool:
        return self.fast is not None

    def seed(self, hr: float, gsr: float, temp: float) -> None:
        center = np.asarray([hr, gsr, temp], dtype=float)
        if not np.all(np.isfinite(center)):
            raise ValueError("Personal baseline seed must be finite")
        self.fast = MemoryState(center.copy(), self.default_scale.copy())
        self.slow = MemoryState(center.copy(), self.default_scale.copy())
        self.candidate = None

    def reset_candidate(self) -> None:
        if self.candidate is not None:
            self.rollbacks += 1
        self.candidate = None

    def blended_center(self) -> np.ndarray | None:
        if self.fast is None:
            return None
        if self.slow is None:
            return self.fast.center.copy()
        return 0.7 * self.fast.center + 0.3 * self.slow.center

    def blended_scale(self) -> np.ndarray:
        if self.fast is None:
            return self.default_scale.copy()
        if self.slow is None:
            return np.maximum(self.fast.scale, self.default_scale * 0.25)
        scale = 0.7 * self.fast.scale + 0.3 * self.slow.scale
        return np.maximum(scale, self.default_scale * 0.25)

    def _commit(self, observations: list[np.ndarray]) -> None:
        proposal = np.median(np.vstack(observations), axis=0)
        dispersion = np.median(np.abs(np.vstack(observations) - proposal), axis=0)
        dispersion = np.maximum(1.4826 * dispersion, self.default_scale * 0.1)
        if self.fast is None:
            self.fast = MemoryState(proposal, np.maximum(dispersion, self.default_scale * 0.25))
            self.slow = MemoryState(proposal.copy(), self.fast.scale.copy())
        else:
            self.fast.center = (
                (1.0 - self.fast_alpha) * self.fast.center + self.fast_alpha * proposal
            )
            self.fast.scale = (
                (1.0 - self.fast_alpha) * self.fast.scale + self.fast_alpha * dispersion
            )
            self.fast.count += 1
            if self.slow is None:
                self.slow = MemoryState(self.fast.center.copy(), self.fast.scale.copy())
            elif (self.commits + 1) % self.slow_commit_interval == 0:
                self.slow.center = (
                    (1.0 - self.slow_alpha) * self.slow.center
                    + self.slow_alpha * self.fast.center
                )
                self.slow.scale = (
                    (1.0 - self.slow_alpha) * self.slow.scale
                    + self.slow_alpha * self.fast.scale
                )
                self.slow.count += 1
        self.commits += 1
        self.candidate = None

    def evaluate(
        self,
        values: np.ndarray,
        *,
        global_probability: float,
        personal_probability: float | None,
        uncertainty: float,
        quality: float,
    ) -> GuardResult:
        values = np.asarray(values, dtype=float)
        disagreement = (
            abs(float(global_probability) - float(personal_probability))
            if personal_probability is not None
            else 0.0
        )
        unsafe = (
            quality < self.quality_min
            or uncertainty > self.uncertainty_max
            or disagreement > self.disagreement_max
            or not np.all(np.isfinite(values))
        )
        if personal_probability is None:
            probability = float(global_probability)
        else:
            # The frozen global anchor always keeps majority influence.
            probability = 0.7 * float(global_probability) + 0.3 * float(personal_probability)

        if unsafe:
            self.reset_candidate()
            return GuardResult(
                probability, personal_probability, "uncertain", True,
                disagreement, "frozen_unsafe",
            )

        decision: Literal["baseline", "stress", "uncertain"] = (
            "stress" if probability >= 0.5 else "baseline"
        )
        eligible = probability <= self.baseline_probability_max
        state = "idle"
        if eligible:
            if self.candidate is None:
                self.candidate = CandidateState([values.copy()], age=1)
                state = "candidate_started"
            else:
                self.candidate.observations.append(values.copy())
                self.candidate.age += 1
                state = "candidate_validating"
                if self.candidate.age >= self.candidate_horizon:
                    proposal = np.median(np.vstack(self.candidate.observations), axis=0)
                    center = self.blended_center()
                    if center is None:
                        consistent = True
                    else:
                        z = np.abs(proposal - center) / np.maximum(
                            self.blended_scale(), self.default_scale * 0.25
                        )
                        consistent = bool(np.all(z <= 6.0))
                    if consistent:
                        self._commit(self.candidate.observations)
                        state = "candidate_committed"
                    else:
                        self.reset_candidate()
                        state = "candidate_rolled_back"
        elif self.candidate is not None:
            self.reset_candidate()
            state = "candidate_rolled_back"

        return GuardResult(
            probability, personal_probability, decision, False, disagreement, state
        )

    def export_state(self) -> dict:
        return {
            "fast": self.fast.to_dict() if self.fast else None,
            "slow": self.slow.to_dict() if self.slow else None,
            "commits": self.commits,
            "rollbacks": self.rollbacks,
        }

    def load_state(self, state: dict | None) -> None:
        if not state:
            return
        self.fast = MemoryState.from_dict(state["fast"]) if state.get("fast") else None
        self.slow = MemoryState.from_dict(state["slow"]) if state.get("slow") else None
        self.commits = int(state.get("commits", 0))
        self.rollbacks = int(state.get("rollbacks", 0))
        self.candidate = None
