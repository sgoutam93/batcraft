"""Pluggable voltage/OCV strategies (Strategy Pattern).

Supports:
- Constant average voltage (e.g., BatPaC 6.0 integral average OCV 10-90% SOC)
- Tabulated full-cell OCV(SOC) curve with trapezoidal integral average
- Time-series (t, I, V) cycler discharge data via coulomb counting & energy integration
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Protocol

from batcraft.domain.energy.errors import DomainValidationError


class VoltageProfile(Protocol):
    """Contract for any voltage model returning effective average discharge voltage (V)."""

    @property
    def average_voltage_v(self) -> float: ...

    @property
    def label(self) -> str: ...


@dataclass(frozen=True, slots=True)
class ConstantVoltageProfile:
    """Scalar average discharge voltage (e.g., BatPaC integral average OCV)."""

    voltage_v: float
    source_label: str = "constant_ocv"

    def __post_init__(self) -> None:
        if self.voltage_v <= 0:
            raise DomainValidationError(
                f"Average voltage must be positive, got {self.voltage_v} V."
            )

    @property
    def average_voltage_v(self) -> float:
        return self.voltage_v

    @property
    def label(self) -> str:
        return self.source_label


@dataclass(frozen=True, slots=True)
class TabulatedOCVProfile:
    """Tabulated OCV vs. SOC curve integrated across [soc_min, soc_max].

    Matches BatPaC 6.0's integral average OCV across 10%-90% SOC using the trapezoidal rule.
    """

    points: tuple[tuple[float, float], ...]  # (soc_fraction_0_to_1, ocv_v)
    soc_min: float = 0.10
    soc_max: float = 0.90
    source_label: str = "tabulated_ocv_integral"

    def __post_init__(self) -> None:
        if len(self.points) < 2:
            raise DomainValidationError("TabulatedOCVProfile requires at least 2 (SOC, V) points.")
        if not (0.0 <= self.soc_min < self.soc_max <= 1.0):
            raise DomainValidationError(
                f"SOC window must satisfy 0 <= soc_min < soc_max <= 1, "
                f"got [{self.soc_min}, {self.soc_max}]."
            )
        socs = [p[0] for p in self.points]
        if any(s2 <= s1 for s1, s2 in itertools.pairwise(socs)):
            raise DomainValidationError("SOC points must be strictly increasing.")
        if any(p[1] <= 0 for p in self.points):
            raise DomainValidationError("All OCV values must be positive.")
        if self.soc_min < socs[0] or self.soc_max > socs[-1]:
            raise DomainValidationError(
                f"SOC window [{self.soc_min}, {self.soc_max}] exceeds curve bounds "
                f"[{socs[0]}, {socs[-1]}]."
            )

    def _interp(self, soc: float) -> float:
        for (s1, v1), (s2, v2) in zip(self.points, self.points[1:], strict=False):
            if s1 <= soc <= s2:
                frac = (soc - s1) / (s2 - s1)
                return v1 + frac * (v2 - v1)
        return self.points[-1][1]

    @property
    def average_voltage_v(self) -> float:
        # Collect interior knots plus interpolated window endpoints for exact piecewise trapezoid.
        knots: list[tuple[float, float]] = [(self.soc_min, self._interp(self.soc_min))]
        for soc, voltage in self.points:
            if self.soc_min < soc < self.soc_max:
                knots.append((soc, voltage))
        knots.append((self.soc_max, self._interp(self.soc_max)))

        integral = sum(
            0.5 * (v1 + v2) * (s2 - s1)
            for (s1, v1), (s2, v2) in itertools.pairwise(knots)
        )
        return integral / (self.soc_max - self.soc_min)

    @property
    def label(self) -> str:
        return self.source_label


@dataclass(frozen=True, slots=True)
class TimeSeriesVoltageProfile:
    """Cycler time-series (time_s, current_a, voltage_v) profile.

    Computes discharge capacity via coulomb counting:
        Q = integral(|I(t)| dt) / 3600  [Ah]
    Computes discharge energy directly:
        E = integral(V(t) * |I(t)| dt) / 3600  [Wh]
    And effective average voltage:
        U_avg = E / Q  [V]
    """

    time_s: tuple[float, ...]
    current_a: tuple[float, ...]
    voltage_v: tuple[float, ...]
    source_label: str = "time_series_discharge"

    def __post_init__(self) -> None:
        n = len(self.time_s)
        if n < 2 or len(self.current_a) != n or len(self.voltage_v) != n:
            raise DomainValidationError(
                "time_s, current_a, and voltage_v must have equal length >= 2."
            )
        if any(t2 <= t1 for t1, t2 in zip(self.time_s, self.time_s[1:], strict=False)):
            raise DomainValidationError("time_s must be strictly increasing.")
        if any(v <= 0 for v in self.voltage_v):
            raise DomainValidationError("All voltage_v values must be positive.")
        if self.capacity_ah <= 0:
            raise DomainValidationError("Integrated capacity must be positive.")

    @property
    def capacity_ah(self) -> float:
        q_coulombs = sum(
            0.5 * (abs(i1) + abs(i2)) * (t2 - t1)
            for t1, t2, i1, i2 in zip(
                self.time_s,
                self.time_s[1:],
                self.current_a,
                self.current_a[1:],
                strict=False,
            )
        )
        return q_coulombs / 3600.0

    @property
    def energy_wh(self) -> float:
        e_joules = sum(
            0.5 * (v1 * abs(i1) + v2 * abs(i2)) * (t2 - t1)
            for t1, t2, i1, i2, v1, v2 in zip(
                self.time_s,
                self.time_s[1:],
                self.current_a,
                self.current_a[1:],
                self.voltage_v,
                self.voltage_v[1:],
                strict=False,
            )
        )
        return e_joules / 3600.0

    @property
    def average_voltage_v(self) -> float:
        return self.energy_wh / self.capacity_ah

    @property
    def label(self) -> str:
        return self.source_label
