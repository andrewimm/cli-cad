"""Shallow, seeded wood-grain engraving on a planar patch, in millimetres."""

from __future__ import annotations

import math
from random import Random

from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeWire
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCP.Geom import Geom_BSplineCurve
from OCP.collections import Array1_double, Array1_gp_Pnt, Array1_int
from OCP.gp import gp_Pnt, gp_Vec

from . import _occ
from .errors import INVALID_ARGUMENT, OPERATION_FAILED, CadError
from .profile import Profile


def _check_patch(shape, face, plane, length, width, depth):
    """Require a continuous face and material under the whole patch, including around holes."""
    patch = Profile.rect(length, width).placed(plane)
    common = BRepAlgoAPI_Common(face, patch)
    if not common.IsDone() or not math.isclose(_occ.area(common.Shape()), length * width, abs_tol=1e-6):
        raise CadError(INVALID_ARGUMENT, "wood grain crosses a face boundary or opening",
                       hint="reduce length or width, or move the patch with at= to leave a smooth margin")
    distance = depth + 0.01
    slab = BRepPrimAPI_MakePrism(patch, gp_Vec(*(-distance * n for n in plane.normal))).Shape()
    solid = BRepAlgoAPI_Common(shape, slab)
    if not solid.IsDone() or not math.isclose(_occ.volume(solid.Shape()), length * width * distance,
                                            rel_tol=1e-7, abs_tol=1e-7):
        raise CadError(INVALID_ARGUMENT, "wood grain would break through the wall or into a cavity",
                       hint="reduce depth or move the patch to a thicker area")


def _curve(plane, points):
    """Clamped cubic B-spline. All boundaries share a basis and increasing X coordinates."""
    n = len(points)
    poles = Array1_gp_Pnt(1, n)
    knots = Array1_double(1, n - 2)
    mult = Array1_int(1, n - 2)
    for i, p in enumerate(points, 1):
        poles.SetValue(i, gp_Pnt(*plane.to_world(p)))
    for i in range(1, n - 1):
        knots.SetValue(i, (i - 1) / (n - 3))
        mult.SetValue(i, 4 if i in (1, n - 2) else 1)
    return Geom_BSplineCurve(poles, knots, mult, 3)


def _ribbon(lower, upper, start, end, vec):
    wire = BRepBuilderAPI_MakeWire()
    wire.Add(BRepBuilderAPI_MakeEdge(lower, start, end).Edge())
    wire.Add(BRepBuilderAPI_MakeEdge(lower.Value(end), upper.Value(end)).Edge())
    wire.Add(BRepBuilderAPI_MakeEdge(upper, start, end).Edge())
    wire.Add(BRepBuilderAPI_MakeEdge(upper.Value(start), lower.Value(start)).Edge())
    if not wire.IsDone():
        raise CadError(OPERATION_FAILED, "could not close a wood-grain ribbon", hint="increase spacing")
    base = BRepBuilderAPI_MakeFace(wire.Wire(), True)
    if not base.IsDone():
        raise CadError(OPERATION_FAILED, "could not build wood-grain profile", hint="increase spacing")
    return BRepPrimAPI_MakePrism(base.Face(), vec).Shape()


def cutters(shape, face, plane, length, width, depth, spacing, seed, knot):
    if min(depth, spacing) < .001:
        raise CadError(INVALID_ARGUMENT, "wood-grain detail is below modelling tolerance",
                       hint="increase spacing and depth to at least 0.001 mm")
    if width < (6 if knot else 2) * spacing or length < spacing * 4:
        raise CadError(INVALID_ARGUMENT, "wood-grain patch too small for the requested spacing",
                       hint="allow four spacings along the grain and two across it (six across with knot=True)")
    rows = round(width / spacing)
    count = max(9, math.ceil(length / 4) + 1)
    if rows > 256 or count * rows > 50000:
        raise CadError(INVALID_ARGUMENT, "wood-grain patch is too dense",
                       hint="increase spacing or split the patch into smaller areas")
    _check_patch(shape, face, plane, length, width, depth)
    rng = Random(seed)
    step = width / rows
    # Perturb the growth ring spacing, then bend the whole family together. The common
    # positive B-spline basis preserves the ordering of the poles between samples.
    weights = [rng.uniform(.72, 1.3) for _ in range(rows)]
    middle = rng.randrange(2, rows - 2) if knot else rows // 2
    xk = rng.uniform(-.29, .29) * length
    phase, slow = rng.random() * math.tau, rng.random() * math.tau
    xs = [length * (j / (count - 1) - .5) for j in range(count)]
    bands = [[] for _ in range(rows)]
    for x in xs:
        wave = (.77 * math.sin(x / 29 + slow) + .44 * math.sin(x / 12 + phase)
                + .15 * math.sin(x / 4.8 + slow) + rng.uniform(-.07, .07))
        bulge = math.exp(-((x - xk) / min(8., length * .14)) ** 2) if knot else 0.
        # Widen one growth interval around a small pin knot, compressing its neighbours.
        gaps = [w * (1 + .28 * math.sin(x / 15 + i * .93 + phase) + rng.uniform(-.08, .08))
                for i, w in enumerate(weights)]
        gaps[middle] += 3.4 * bulge
        scale = width / sum(gaps)
        # Warp shared interval boundaries, not individual centre lines. The
        # derivative stays positive even at peak displacement (1 - 4*.14*1.43).
        amplitude = min(1.2 * step, width * .14) * wave
        y = edge = -width / 2
        for i, gap in enumerate(gaps):
            y += gap * scale
            new_edge = y + amplitude * (1 - (2 * y / width) ** 2)
            bands[i].append(((edge + new_edge) / 2, new_edge - edge, bulge))
            edge = new_edge
    eps = .01
    surface = plane.offset(eps)
    vec = gp_Vec(*(-(depth + eps) * n for n in plane.normal))
    tools = []
    for i, band in enumerate(bands):
        phase = rng.random() * math.tau
        fraction = rng.uniform(.18, .42)
        lower, upper = [], []
        for x, (y, h, bulge) in zip(xs, band):
            half = min(.29 * h, step * .5 * fraction *
                       (1 + .48 * math.sin(x / 9 + phase) + rng.uniform(-.23, .23)))
            if i == middle:
                half += .22 * h * bulge
            half = min(half, .36 * h)
            lower.append((x, y - half))
            upper.append((x, y + half))
        lo, hi = _curve(surface, lower), _curve(surface, upper)
        # Stagger the ends and let some fibres disappear, leaving smooth stretches.
        start, end = rng.uniform(.002, .028), 1 - rng.uniform(.002, .028)
        if length > 45 and i != middle and rng.random() < .73:
            gap = rng.uniform(.16, .76)
            tools.append(_ribbon(lo, hi, start, gap, vec))
            start = gap + rng.uniform(.02, .16)
        tools.append(_ribbon(lo, hi, start, end, vec))
    return tools
