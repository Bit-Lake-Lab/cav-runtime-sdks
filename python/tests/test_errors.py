import json
import re
from pathlib import Path

import cav_runtime
from cav_runtime.errors import CancelledError, CavRuntimeError, from_json


def test_error_from_runtime_json():
    e = from_json(json.dumps({"error": {"message": "disk full", "type": "MESH-E-NO-SPACE", "code": "MESH-E-NO-SPACE"}}))
    assert type(e) is CavRuntimeError
    assert e.code == "MESH-E-NO-SPACE"
    assert e.message == "disk full"
    assert str(e) == "MESH-E-NO-SPACE: disk full"


def test_cancelled_is_its_own_class():
    e = from_json(json.dumps({"error": {"message": "stopped", "code": "MESH-E-CANCELLED"}}))
    assert isinstance(e, CancelledError)
    assert isinstance(e, CavRuntimeError)


def test_error_that_is_not_json():
    e = from_json("boom")
    assert e.code == "MESH-E-UNKNOWN"
    assert e.message == "boom"
    assert from_json(None).code == "MESH-E-UNKNOWN"


def test_version_matches_pyproject():
    text = (Path(__file__).resolve().parent.parent / "pyproject.toml").read_text()
    assert re.search(r'^version = "([^"]+)"', text, re.M).group(1) == cav_runtime.__version__


def test_default_data_dir_is_absolute():
    assert cav_runtime.default_data_dir().is_absolute()
    assert cav_runtime.default_data_dir().name == "cav-runtime"
