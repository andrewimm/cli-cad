"""Wood grain is engraved geometry. Keep holes, mating surfaces and thin walls intact."""
import pytest

from cad import CadError, Part
from cad.export import export_shape, stl_check


def blank():
    p = Part("rail")
    p.box(60, 20, 12, name="stock")
    return p


def test_seeded_grain_round_trip(tmp_path):
    def rail(seed):
        p = blank()
        p.wood_grain(on=p.faces("stock.front"), length=52, width=9, depth=.18,
                     spacing=1.5, seed=seed, knot=True, name="oak")
        return p

    p = rail(17)
    assert p.is_valid() and p.solid_count == 1
    assert 60 * 20 * 12 - 52 * 9 * .18 < p.volume < 60 * 20 * 12
    assert len(p.faces("oak.floor")) >= 6
    assert len(p.faces("oak.floor").at("y", -9.82)) == len(p.faces("oak.floor"))
    assert rail(17).volume == pytest.approx(p.volume, abs=1e-7)
    assert abs(rail(18).volume - p.volume) > .01
    export_shape(p.shape, tmp_path / "rail.step")
    q = Part.from_file(str(tmp_path / "rail.step"))
    assert q.is_valid() and q.volume == pytest.approx(p.volume, rel=1e-5)
    export_shape(p.shape, tmp_path / "rail.stl")
    assert stl_check(tmp_path / "rail.stl")["watertight"]


def test_local_patch_orientation():
    p = blank()
    p.wood_grain(on=p.faces("stock.top"), length=16, width=6, at=(0, 20),
                 up=(1, 0, 0), spacing=2, name="cut")
    floors = p.faces("cut.floor")
    assert len(floors) == 3
    assert len(floors.between("x", 17, 23)) == 3
    assert p.is_valid()


@pytest.mark.parametrize("params", [
    {"width": 1}, {"length": 1}, {"depth": 0}, {"seed": 1.5}, {"spacing": -1},
    {"knot": True, "spacing": 2}, {"at": (28, 0)}, {"depth": 20}, {"spacing": .001},
    {"depth": .000001}, {"width": 2.7, "spacing": 1.4},
])
def test_invalid_grain(params):
    p = blank()
    with pytest.raises(CadError):
        p.wood_grain(on=p.faces("stock.front"), **({"length": 30, "width": 8} | params))
    assert p.volume == pytest.approx(60 * 20 * 12)


@pytest.mark.parametrize("start", [-11, -9.9])
def test_protect_through_hole_and_hidden_cavity(start):
    p = blank()
    p.cylinder(3, 23, at=(0, start, 6), axis="y", op="cut")
    with pytest.raises(CadError, match="opening|cavity"):
        p.wood_grain(on=p.faces("stock.front"), length=46, width=8, depth=.2)


def test_requires_a_single_flat_face():
    p = blank()
    with pytest.raises(CadError):
        p.wood_grain(on=p.faces(), length=30, width=8)
    p = Part("round")
    p.cylinder(20, 40, name="rod")
    with pytest.raises(CadError, match="planar"):
        p.wood_grain(on=p.faces("rod.side"), length=30, width=8)
