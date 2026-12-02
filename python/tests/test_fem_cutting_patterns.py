"""Alpha 9 L7: cutting patterns of a fabric membrane (saengine.fem.cutting_patterns).

Known answers:

- A flat square 6 m × 6 m (corners at z = 0, fixed straight edges, 12 divisions of 500 mm) is
  developable: every panel flattens with no length change. With a 2.0 m roll and 50 mm seams
  the usable width is 1.9 m; less the fill compensation of 1.5 % a strip is 500 / 1.015 =
  492.6 mm, so three strips (1477.8 mm) fit and four (1970.4 mm) do not: four panels of three
  strips. Each is 6000 / 1.01 = 5940.6 mm long and 1500 / 1.015 = 1477.8 mm wide when cut.
- A hyperbolic paraboloid on corners (0, 0, 0), (6, 0, 2.4), (6, 6, 0), (0, 6, 2.4) m with
  equal warp and fill prestress and fixed straight edges: by symmetry the centre node sits at
  the corners' mean height, z = 1.20 m (the research's hypar example). Being doubly curved it
  is not developable: its panels distort, and narrower panels distort less.
"""

from __future__ import annotations

import itertools

import numpy as np
import pytest

from saengine.codes import context as code_context
from saengine.codes import registry
from saengine.fem import cutting_patterns as cp
from saengine.fem import form_finding as ff


def _using(pack_id: str):
    return code_context.using(registry.load(pack_id))


def _net(corners, n=12):
    net = ff.mesh(np.array(corners, dtype=float), n, 2.0, 2.0, False, 0.0)
    return ff.find_form(net)


FLAT = [(0, 0, 0), (6000, 0, 0), (6000, 6000, 0), (0, 6000, 0)]
HYPAR = [(0, 0, 0), (6000, 0, 2400), (6000, 6000, 0), (0, 6000, 2400)]


def test_flat_square_panels():
    with _using("aci318-asce7-22"):
        rule = code_context.table("membranes").cutting
        found, notes = cp.panels(_net(FLAT), 2000.0, rule)
    assert [(p.first, p.last) for p in found] == [(0, 3), (3, 6), (6, 9), (9, 12)]
    for p in found:
        assert p.distortion == pytest.approx(0.0, abs=1e-6)
        assert p.ok
        assert np.ptp(p.flat[..., 0]) == pytest.approx(6000 / 1.01, rel=1e-6)
        assert p.width == pytest.approx(1500 / 1.015, rel=1e-6)
        assert p.area == pytest.approx(9.0, rel=1e-9)
    assert "compensation warp 1 %, fill 1.5 %" in notes[0]


def test_hypar_centre_and_distortion():
    net = _net(HYPAR)
    centre = net.xyz[(12 + 1) * 6 + 6]
    assert centre[2] == pytest.approx(1200.0, abs=0.01)  # the tributary widths: 1200.004
    with _using("eurocodes"):
        rule = code_context.table("membranes").cutting
        wide, _ = cp.panels(net, 3200.0, rule)
        narrow, _ = cp.panels(net, 1200.0, rule)
    assert max(p.distortion for p in wide) > 0
    assert max(p.distortion for p in narrow) < max(p.distortion for p in wide)
    assert len(narrow) > len(wide)
    # The panels cover the whole width of the grid, one after another.
    assert narrow[0].first == 0 and narrow[-1].last == 12
    assert all(a.last == b.first for a, b in itertools.pairwise(narrow))


def test_compensation_from_the_fabric_and_dxf():
    with _using("aci318-asce7-22"):
        rule = code_context.table("membranes").cutting
        found, _ = cp.panels(_net(FLAT), 2000.0, rule, warp=0.0, fill=0.0)
    assert np.ptp(found[0].flat[..., 0]) == pytest.approx(6000.0, rel=1e-6)
    text = cp.dxf(found, float(rule.seamWidth))
    assert "LWPOLYLINE" in text and "P1 + 50 mm seams" in text


def test_fabric_too_narrow():
    with _using("aci318-asce7-22"):
        rule = code_context.table("membranes").cutting
        with pytest.raises(ValueError):
            cp.panels(_net(FLAT), 80.0, rule)
        found, _ = cp.panels(_net(FLAT), 400.0, rule)  # 300 mm usable < a 493 mm strip
    assert not found[0].ok and "refine the mesh" in found[0].notes[0]
