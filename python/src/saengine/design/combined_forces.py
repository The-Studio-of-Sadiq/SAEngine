"""Factored on-demand combination forces for large structural models.

Instead of materialising a separate ``(stations, 6)`` (or shell) ``float64`` array for every
``(element, combination)`` pair across ``forces``, ``sway``, ``sustained``, ``live`` and
``roof``, :class:`CombinedForces` keeps one shared read-only :class:`CaseTable` of the static
load cases (plus an optional :class:`RsTable` of response-spectrum modal envelopes) together with
compact :class:`WeightPlan` matrices ``(n_combinations, n_cases)``.

Each :class:`CombinedForces` behaves as an immutable ``Sequence[np.ndarray]`` of read-only
``float64`` arrays: indexing ``cf[c]`` evaluates combination ``c`` on demand, and ``cf.stacked()``
computes all combinations for one element at once via a single matrix multiplication and frees the
temporary array as soon as the caller drops it.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any, overload

import numpy as np


def _readonly(array: np.ndarray) -> np.ndarray:
    if array.flags.writeable:
        array.setflags(write=False)
    return array


class CaseTable:
    """Shared read-only static load-case array ``(n_elements, n_cases, *element_shape)``."""

    __slots__ = ("_flat", "_zero", "cases", "data")

    def __init__(self, data: np.ndarray, cases: tuple[str, ...]) -> None:
        arr = np.ascontiguousarray(data)
        _readonly(arr)
        self.data = arr
        self.cases = tuple(cases)
        self._init_derived()

    def _init_derived(self) -> None:
        n_el, n_cases = self.data.shape[:2]
        self._flat = self.data.reshape(n_el, n_cases, -1)
        zero = np.zeros(self.data.shape[2:], dtype=self.data.dtype)
        _readonly(zero)
        self._zero = zero

    def __getstate__(self) -> tuple[np.ndarray, tuple[str, ...]]:
        return (self.data, self.cases)

    def __setstate__(self, state: tuple[np.ndarray, tuple[str, ...]]) -> None:
        data, cases = state
        _readonly(data)
        self.data = data
        self.cases = cases
        self._init_derived()


class RsTable:
    """Shared read-only response-spectrum part envelopes ``(n_elements, n_parts, *element_shape)``."""

    __slots__ = ("_flat", "data", "parts")

    def __init__(self, data: np.ndarray, parts: tuple[str, ...]) -> None:
        arr = np.ascontiguousarray(data)
        _readonly(arr)
        self.data = arr
        self.parts = tuple(parts)
        self._init_derived()

    def _init_derived(self) -> None:
        n_el, n_parts = self.data.shape[:2]
        self._flat = self.data.reshape(n_el, n_parts, -1)

    def __getstate__(self) -> tuple[np.ndarray, tuple[str, ...]]:
        return (self.data, self.parts)

    def __setstate__(self, state: tuple[np.ndarray, tuple[str, ...]]) -> None:
        data, parts = state
        _readonly(data)
        self.data = data
        self.parts = parts
        self._init_derived()


class WeightPlan:
    """Linear combination weights over static cases and optional response-spectrum parts."""

    __slots__ = ("_nonzero", "_rs_nonzero", "has_rs", "rs_signs", "rs_weights", "weights")

    def __init__(
        self,
        weights: np.ndarray,
        rs_weights: np.ndarray | None = None,
        rs_signs: np.ndarray | None = None,
    ) -> None:
        w = np.ascontiguousarray(weights, dtype=np.float64)
        _readonly(w)
        self.weights = w
        if rs_weights is not None and rs_signs is not None:
            rw = np.ascontiguousarray(rs_weights, dtype=np.float64)
            rs = np.ascontiguousarray(rs_signs, dtype=np.float64)
            _readonly(rw)
            _readonly(rs)
            self.rs_weights = rw
            self.rs_signs = rs
        else:
            self.rs_weights = None
            self.rs_signs = None
        self._init_derived()

    def _init_derived(self) -> None:
        self.has_rs = (
            self.rs_weights is not None
            and self.rs_signs is not None
            and self.rs_weights.shape[1] > 0
        )
        nz: list[tuple[np.ndarray, np.ndarray]] = []
        for r in range(self.weights.shape[0]):
            row = self.weights[r]
            idx = np.flatnonzero(row)
            nz.append((idx, row[idx]))
        self._nonzero = tuple(nz)
        if self.has_rs and self.rs_weights is not None:
            r_nz: list[tuple[np.ndarray, np.ndarray]] = []
            for r in range(self.rs_weights.shape[0]):
                row = self.rs_weights[r]
                idx = np.flatnonzero(row)
                r_nz.append((idx, row[idx]))
            self._rs_nonzero: tuple[tuple[np.ndarray, np.ndarray], ...] | None = tuple(r_nz)
        else:
            self._rs_nonzero = None

    def __getstate__(self) -> tuple[np.ndarray, np.ndarray | None, np.ndarray | None]:
        return (self.weights, self.rs_weights, self.rs_signs)

    def __setstate__(self, state: tuple[np.ndarray, np.ndarray | None, np.ndarray | None]) -> None:
        w, rw, rs = state
        _readonly(w)
        if rw is not None:
            _readonly(rw)
        if rs is not None:
            _readonly(rs)
        self.weights = w
        self.rs_weights = rw
        self.rs_signs = rs
        self._init_derived()

    @classmethod
    def from_factors(cls, cases: tuple[str, ...], factors_of: list[dict[str, float]]) -> WeightPlan:
        """Builds a static-only :class:`WeightPlan` from combination factor dicts."""
        case_index = {c: j for j, c in enumerate(cases)}
        w = np.zeros((len(factors_of), len(cases)), dtype=np.float64)
        for r, factors in enumerate(factors_of):
            for case, f in factors.items():
                j = case_index.get(case)
                if j is not None:
                    w[r, j] += float(f)
        return cls(w)

    @classmethod
    def expand_rs(
        cls,
        base_plan: WeightPlan | None,
        plan_entries: list[tuple[int, Any, int]],
        rs_parts: tuple[str, ...],
        patterns: list[tuple[str, np.ndarray]],
        include_rs: bool,
        n_cases: int,
        comp_dim: int,
    ) -> WeightPlan:
        """Expands ``base_plan`` along ``plan_entries`` with response-spectrum sign patterns."""
        n_out = len(plan_entries)
        if base_plan is not None:
            cols = base_plan.weights.shape[1]
            if n_out:
                w = base_plan.weights[[entry[0] for entry in plan_entries]].copy()
            else:
                w = np.zeros((0, cols), dtype=np.float64)
        else:
            w = np.zeros((n_out, n_cases), dtype=np.float64)
        if not include_rs:
            return cls(w)
        part_index = {p: j for j, p in enumerate(rs_parts)}
        rs_w = np.zeros((n_out, len(rs_parts)), dtype=np.float64)
        rs_s = np.zeros((n_out, comp_dim), dtype=np.float64)
        for out_c, (_idx, combination, pattern) in enumerate(plan_entries):
            if combination is None:
                continue
            for p, f in combination.envelope.items():
                j = part_index.get(p)
                if j is not None:
                    rs_w[out_c, j] += abs(float(f))
            rs_s[out_c] = np.asarray(patterns[pattern][1], dtype=np.float64)
        return cls(w, rs_w, rs_s)


@dataclass(frozen=True, slots=True)
class _GradeScale:
    """Seismic-grade scaling applied to masked earthquake combinations."""

    mask: np.ndarray
    scale: np.ndarray
    sway_add: tuple[CombinedForces, np.ndarray] | None = None


class CombinedForces(Sequence[np.ndarray]):
    """Read-only sequence of ``float64`` force arrays evaluated per combination on demand."""

    __slots__ = ("cases", "grade", "plan", "row", "rs", "rs_row", "subtractions", "zeroed")

    def __init__(
        self,
        cases: CaseTable,
        row: int,
        plan: WeightPlan,
        rs: RsTable | None = None,
        rs_row: int | None = None,
        zeroed: frozenset[int] = frozenset(),
        subtractions: tuple[tuple[CombinedForces, float], ...] = (),
        grade: _GradeScale | None = None,
    ) -> None:
        self.cases = cases
        self.row = row
        self.plan = plan
        self.rs = rs
        self.rs_row = rs_row
        self.zeroed = zeroed
        self.subtractions = subtractions
        self.grade = grade

    @property
    def element_shape(self) -> tuple[int, ...]:
        return self.cases.data.shape[2:]

    @property
    def dtype(self) -> np.dtype[Any]:
        return self.cases.data.dtype

    def __len__(self) -> int:
        return int(self.plan.weights.shape[0])

    @overload
    def __getitem__(self, index: int) -> np.ndarray: ...

    @overload
    def __getitem__(self, index: slice) -> list[np.ndarray]: ...

    def __getitem__(self, index: int | slice) -> np.ndarray | list[np.ndarray]:
        if isinstance(index, slice):
            return [self[i] for i in range(*index.indices(len(self)))]
        n = len(self)
        c = index + n if index < 0 else index
        if c < 0 or c >= n:
            raise IndexError(index)
        return self._eval_one(c)

    def __iter__(self) -> Iterator[np.ndarray]:
        for c in range(len(self)):
            yield self._eval_one(c)

    def _eval_one(self, c: int) -> np.ndarray:
        shape = self.cases.data.shape[2:]
        if c in self.zeroed:
            val: np.ndarray = self.cases._zero
        else:
            idx, fac = self.plan._nonzero[c]
            base: np.ndarray | None
            if len(idx) == 0:
                base = None
            elif len(idx) == 1:
                base = float(fac[0]) * self.cases.data[self.row, int(idx[0])]
            else:
                base = (fac @ self.cases._flat[self.row, idx]).reshape(shape)
            if (
                self.rs is not None
                and self.rs_row is not None
                and self.plan.has_rs
                and self.plan._rs_nonzero is not None
                and self.plan.rs_signs is not None
            ):
                r_idx, r_fac = self.plan._rs_nonzero[c]
                if len(r_idx) > 0:
                    if len(r_idx) == 1:
                        env = float(r_fac[0]) * self.rs.data[self.rs_row, int(r_idx[0])]
                    else:
                        env = (r_fac @ self.rs._flat[self.rs_row, r_idx]).reshape(shape)
                    e = env * self.plan.rs_signs[c]
                    base = e if base is None else base + e
            val = self.cases._zero if base is None else base

        if self.grade is not None and c < len(self.grade.mask) and self.grade.mask[c]:
            if val is not self.cases._zero:
                val = val * self.grade.scale
            if self.grade.sway_add is not None:
                sway_cf, sway_mult = self.grade.sway_add
                if c < len(sway_cf):
                    s = sway_cf._eval_one(c)
                    if s is not sway_cf.cases._zero:
                        term = s * sway_mult
                        val = term if val is self.cases._zero else val + term

        for other, scale in self.subtractions:
            if c < len(other):
                o = other._eval_one(c)
                if o is not other.cases._zero or val is self.cases._zero:
                    val = val - scale * o

        return _readonly(val)

    def stacked(self, indices: Sequence[int] | None = None) -> np.ndarray:
        """Evaluates all (or ``indices``) combinations as one contiguous ``(n, *shape)`` array."""
        shape = self.cases.data.shape[2:]
        dtype = self.cases.data.dtype
        n_total = len(self)
        if indices is None:
            n = n_total
            idx_arr: np.ndarray | None = None
        else:
            idx_arr = np.asarray(indices, dtype=np.intp)
            n = len(idx_arr)
        if n == 0:
            return np.empty((0, *shape), dtype=dtype)

        w = self.plan.weights if idx_arr is None else self.plan.weights[idx_arr]
        out = (w @ self.cases._flat[self.row]).reshape((n, *shape))
        if not out.flags.writeable or not out.flags.c_contiguous:
            out = np.ascontiguousarray(out)

        if (
            self.rs is not None
            and self.rs_row is not None
            and self.plan.has_rs
            and self.plan.rs_weights is not None
            and self.plan.rs_signs is not None
        ):
            rw = self.plan.rs_weights if idx_arr is None else self.plan.rs_weights[idx_arr]
            signs = self.plan.rs_signs if idx_arr is None else self.plan.rs_signs[idx_arr]
            env = (rw @ self.rs._flat[self.rs_row]).reshape((n, *shape))
            sign_shape = (n,) + (1,) * (len(shape) - 1) + (signs.shape[1],)
            out += env * signs.reshape(sign_shape)

        if self.zeroed:
            if idx_arr is None:
                z_rows = [c for c in self.zeroed if 0 <= c < n_total]
                if z_rows:
                    out[z_rows] = 0.0
            else:
                z_rows = [pos for pos, c in enumerate(idx_arr.tolist()) if c in self.zeroed]
                if z_rows:
                    out[z_rows] = 0.0

        if self.grade is not None:
            gmask = self.grade.mask
            if idx_arr is None:
                limit = min(n, len(gmask))
                if limit:
                    local_mask = gmask[:limit]
                    if np.any(local_mask):
                        out[:limit][local_mask] *= self.grade.scale
                        if self.grade.sway_add is not None:
                            sway_cf, sway_mult = self.grade.sway_add
                            s_limit = min(limit, len(sway_cf))
                            if s_limit:
                                sub_idx = np.flatnonzero(local_mask[:s_limit])
                                if len(sub_idx):
                                    out[sub_idx] += sway_cf.stacked(sub_idx) * sway_mult
            else:
                valid = idx_arr < len(gmask)
                local_mask = np.zeros(n, dtype=bool)
                local_mask[valid] = gmask[idx_arr[valid]]
                if np.any(local_mask):
                    out[local_mask] *= self.grade.scale
                    if self.grade.sway_add is not None:
                        sway_cf, sway_mult = self.grade.sway_add
                        s_valid = local_mask & (idx_arr < len(sway_cf))
                        if np.any(s_valid):
                            out[s_valid] += sway_cf.stacked(idx_arr[s_valid]) * sway_mult

        for other, scale in self.subtractions:
            n_other = len(other)
            if idx_arr is None:
                limit = min(n, n_other)
                if limit:
                    out[:limit] -= scale * other.stacked(range(limit) if limit < n_other else None)
            else:
                valid = idx_arr < n_other
                if np.any(valid):
                    out[valid] -= scale * other.stacked(idx_arr[valid])

        return out

    def with_zeroed(self, indices: Iterable[int]) -> CombinedForces:
        """Returns a copy with combination ``indices`` zeroed out."""
        n = len(self)
        added = frozenset(int(c) for c in indices if 0 <= int(c) < n)
        if not added or added <= self.zeroed:
            return self
        return CombinedForces(
            self.cases,
            self.row,
            self.plan,
            self.rs,
            self.rs_row,
            self.zeroed | added,
            self.subtractions,
            self.grade,
        )

    def with_subtracted(self, other: CombinedForces, scale: float) -> CombinedForces:
        """Returns a copy representing ``self - scale * other``."""
        return CombinedForces(
            self.cases,
            self.row,
            self.plan,
            self.rs,
            self.rs_row,
            self.zeroed,
            (*self.subtractions, (other, float(scale))),
            self.grade,
        )

    def with_grade(
        self,
        mask: np.ndarray,
        scale: np.ndarray,
        sway_add: tuple[CombinedForces, np.ndarray] | None = None,
    ) -> CombinedForces:
        """Returns a copy with seismic-grade scaling applied on ``mask``."""
        _readonly(mask)
        sc = np.ascontiguousarray(scale, dtype=np.float64)
        _readonly(sc)
        new_sway = None
        if sway_add is not None:
            sway_cf, sway_mult = sway_add
            sm = np.ascontiguousarray(sway_mult, dtype=np.float64)
            _readonly(sm)
            new_sway = (sway_cf, sm)
        return CombinedForces(
            self.cases,
            self.row,
            self.plan,
            self.rs,
            self.rs_row,
            self.zeroed,
            self.subtractions,
            _GradeScale(mask, sc, new_sway),
        )

    def with_tables(
        self,
        cases: CaseTable,
        row: int,
        rs: RsTable | None = None,
        rs_row: int | None = None,
    ) -> CombinedForces:
        """Returns a copy pointing at ``cases``/``rs`` (updating matching child refs too)."""
        orig_cases, orig_row = self.cases, self.row
        new_sub = tuple(
            (
                other.with_tables(
                    cases,
                    row,
                    rs if other.rs is not None else None,
                    rs_row if other.rs is not None else None,
                )
                if (other.cases is orig_cases and other.row == orig_row)
                else other,
                scale,
            )
            for other, scale in self.subtractions
        )
        new_grade = self.grade
        if new_grade is not None and new_grade.sway_add is not None:
            sway_cf, sway_mult = new_grade.sway_add
            if sway_cf.cases is orig_cases and sway_cf.row == orig_row:
                new_sway_cf = sway_cf.with_tables(
                    cases,
                    row,
                    rs if sway_cf.rs is not None else None,
                    rs_row if sway_cf.rs is not None else None,
                )
                new_grade = _GradeScale(new_grade.mask, new_grade.scale, (new_sway_cf, sway_mult))
        return CombinedForces(
            cases,
            row,
            self.plan,
            rs if self.rs is not None else None,
            rs_row if self.rs is not None else None,
            self.zeroed,
            new_sub,
            new_grade,
        )


def build_case_tables(
    by_case: dict[str, dict[int, np.ndarray]],
    ids: list[int],
) -> tuple[dict[int, tuple[CaseTable, int]], list[int]]:
    """Packs uniform-shape per-case element arrays into shared :class:`CaseTable`s.

    Returns ``(grouped, fallback)`` where ``grouped`` maps each grouped element id to
    ``(table, row_index)`` and ``fallback`` lists ids whose per-case arrays differ in shape or
    dtype or are missing in some cases.
    """
    case_names = tuple(by_case.keys())
    cases = list(by_case.values())
    groups: dict[tuple[Any, ...], list[int]] = {}
    fallback: list[int] = []
    for i in ids:
        first = cases[0].get(i) if cases else None
        key = (first.shape, first.dtype) if isinstance(first, np.ndarray) else None
        if (
            key is not None
            and len(key[0]) >= 1
            and all(
                isinstance(c.get(i), np.ndarray) and (c[i].shape, c[i].dtype) == key for c in cases
            )
        ):
            groups.setdefault(key, []).append(i)
        else:
            fallback.append(i)

    grouped: dict[int, tuple[CaseTable, int]] = {}
    for (shape, dtype), members in groups.items():
        data = np.empty((len(members), len(case_names), *shape), dtype=dtype)
        for j, code in enumerate(case_names):
            case_map = by_case[code]
            np.stack([case_map[i] for i in members], out=data[:, j])
        table = CaseTable(data, case_names)
        for row, member_id in enumerate(members):
            grouped[member_id] = (table, row)
    return grouped, fallback
