"""Rooms bounded by the floor plan's walls (brick partitions drawn in 05 Floor Plan), not only by
the architecture's own walls."""

from saengine.library import architecture as al


def _arch(rooms):
    return al.Architecture.model_validate({"rooms": rooms})


def _building():
    walls = [
        ((0, 0), (6000, 0)),
        ((6000, 0), (6000, 5000)),
        ((6000, 5000), (0, 5000)),
        ((0, 5000), (0, 0)),
    ]
    return {
        "elements": [
            {
                "id": f"W{i}",
                "kind": "wall",
                "type": "W250",
                "start": list(a),
                "end": list(b),
                "bottom": 0.0,
                "top": 3000.0,
            }
            for i, (a, b) in enumerate(walls, start=1)
        ]
    }


OBJECTS = {"objects": [{"id": "W250", "kind": "wall", "thickness": 250.0}]}


def test_room_in_floor_plan_walls_is_enclosed():
    arch = _arch([{"id": "R1", "story": "GF", "point": [3000, 2500], "name": "Room"}])
    elevations = {"GF": 0.0, "L1": 3000.0}
    assert al.room_boundary(arch, arch.rooms[0], elevations) is None
    al.with_building_walls(arch, _building(), OBJECTS)
    face, net = al.room_boundary(arch, arch.rooms[0], elevations)
    assert round(face.area / 1e6, 2) == 30.0
    assert round(net.area / 1e6, 2) == round(5.75 * 4.75, 2)


def test_floor_plan_walls_only_bound_their_own_story():
    arch = _arch([{"id": "R1", "story": "L1", "point": [3000, 2500], "name": "Room"}])
    al.with_building_walls(arch, _building(), OBJECTS)
    assert al.room_boundary(arch, arch.rooms[0], {"GF": 0.0, "L1": 3000.0}) is None


def test_floor_plan_walls_are_not_architecture_walls():
    arch = _arch([{"id": "R1", "story": "GF", "point": [3000, 2500], "name": "Room"}])
    al.with_building_walls(arch, _building(), OBJECTS)
    assert arch.walls == []
    assert "boundingWalls" not in arch.model_dump(by_alias=True)
