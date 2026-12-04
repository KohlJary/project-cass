"""The wiring map reads literal wiring out of a source tree (scripts/wiring_map.py)."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "wiring_map", Path(__file__).resolve().parents[1] / "scripts" / "wiring_map.py")
wm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wm)


def _tree(tmp_path, files):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return wm.build(tmp_path)


def test_it_reads_events_state_tables_and_folders(tmp_path):
    m = _tree(tmp_path, {
        "database/schema.py": 'S = "CREATE TABLE IF NOT EXISTS notes (id TEXT)"\n',
        "writer.py": (
            'EV = "note.saved"\n'
            'def save(bus, db, DATA_DIR):\n'
            '    db.execute("INSERT INTO notes VALUES (?)")\n'
            '    bus._emit_note_event("note.saved", {})\n'
            '    kind = "a.b" if db else "a.c"\n'
            '    bus.emit_event(kind, {})\n'
            '    bus.write_delta(StateDelta(source="w", emotional_delta={"calm": 0.1}, event=EV))\n'
            '    return DATA_DIR / "notes" / "x.json"\n'),
        "reader.py": (
            'def hear(bus, db):\n'
            '    bus.subscribe("note.saved", print)\n'
            '    db.execute("SELECT * FROM notes")\n'
            '    bus.read_state()\n'),
        "cfg/map.json": '{"events": {"a.b": {}}}',
    })
    assert m["events"]["note.saved"] == {"emitted_by": ["writer"], "heard_by": ["reader"], "mentioned_by": []}
    assert m["events"]["a.b"]["emitted_by"] == ["writer"]
    assert m["events"]["a.b"]["mentioned_by"] == ["cfg/map.json"]
    assert m["events"]["a.c"]["emitted_by"] == ["writer"]
    assert m["state_writes"] == {"emotional.calm": ["writer"]}
    assert m["workspace_readers"] == ["reader"]
    assert m["tables"]["notes"] == {"read_by": ["reader"], "written_by": ["writer"]}
    assert m["data_dirs"] == {"notes": ["writer"]}
    assert m["unresolved"] == []


def test_a_name_it_cant_resolve_is_listed_not_dropped(tmp_path):
    m = _tree(tmp_path, {"x.py": 'def f(bus, thing):\n    bus.emit_event(thing.name, {})\n'})
    assert m["events"] == {}
    assert m["unresolved"] == [{"where": "x.py:2", "what": "emit_event() with a computed event name"}]


def test_a_wrapper_forwarding_its_parameter_is_not_a_gap(tmp_path):
    m = _tree(tmp_path, {"x.py": 'def _emit_event(self, event_type, data):\n    self.bus.emit_event(event_type, data)\n'})
    assert m["unresolved"] == []


def test_a_tree_without_a_bus_or_schema_maps_to_nothing(tmp_path):
    m = _tree(tmp_path, {"old.py": "print('hello')\n"})
    assert m["events"] == {} and m["tables"] == {} and m["unparsed"] == []
