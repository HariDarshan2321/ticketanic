from app.loader.hierarchy import Hierarchy
from app.loader.pack import Pack


def test_studio_resolves_to_lindenhof_and_berlin(pack: Pack):
    h = Hierarchy.from_pack(pack)
    building, prop, city = h.ancestors("unt-04d1cfc2733a")
    assert building == "bld-c4dd6b9eba2c"
    assert prop == "prp-0efd576848a5"
    assert city == "cty-a263a36bd223"
    assert h.names[city] == "Berlin"
    assert "Lindenhof" in h.names["unt-04d1cfc2733a"]


def test_reservations_and_locks_hang_under_their_unit(pack: Pack):
    h = Hierarchy.from_pack(pack)
    assert h.parent("rsv-198d6c3f0eda") == "unt-04d1cfc2733a"
    assert h.find("sml-a8eb8ee4c426", "unit") == "unt-04d1cfc2733a"
    assert h.find("rsv-198d6c3f0eda", "city") == "cty-a263a36bd223"


def test_every_unit_reaches_a_city(pack: Pack):
    h = Hierarchy.from_pack(pack)
    for unit in pack["units.json"]:
        assert h.find(unit["resourceId"], "city"), unit["resourceId"]
