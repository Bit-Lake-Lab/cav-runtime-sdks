"""Tests that load the runtime library. They need it: in the installed wheel, or at
$CAV_RUNTIME_LIBRARY. Those that download a model run only when CAV_RUNTIME_TEST_MODEL
names one (CI uses smollm-135m)."""

import json
import os
import threading
from pathlib import Path

import pytest

import cav_runtime

if not cav_runtime.library_path().exists():
    pytest.skip("no runtime library for this platform", allow_module_level=True)

MODEL = os.environ.get("CAV_RUNTIME_TEST_MODEL")
NATIVES = json.loads((Path(__file__).resolve().parents[2] / "natives.json").read_text())


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory):
    shared = os.environ.get("CAV_RUNTIME_TEST_DATA")
    return Path(shared) if shared else tmp_path_factory.mktemp("cav-runtime")


@pytest.fixture(scope="module")
def rt(data_dir):
    with cav_runtime.Runtime(data_dir) as runtime:
        yield runtime


def test_runtime_version_is_the_pinned_one():
    assert cav_runtime.runtime_version() == NATIVES["runtime"]


def test_device_info(rt):
    info = rt.device_info()
    assert info["version"] == NATIVES["runtime"]
    assert "native" in info["engines"]
    assert info["cpu"]["cores"] > 0


def test_close_twice_and_calls_after_close(data_dir):
    runtime = cav_runtime.Runtime(data_dir / "closed")
    runtime.close()
    runtime.close()
    assert runtime.closed
    with pytest.raises(cav_runtime.CavRuntimeError) as e:
        runtime.installed()
    assert e.value.code == "MESH-E-INVALID"


def test_bad_config_raises(data_dir):
    with pytest.raises(cav_runtime.CavRuntimeError) as e:
        cav_runtime.Runtime(data_dir / "bad", config={"source": ""})
    assert e.value.code == "MESH-E-INVALID"


def test_installed_starts_empty(data_dir):
    with cav_runtime.Runtime(data_dir / "empty", catalog=None) as runtime:
        assert runtime.installed()["models"] == []


def test_sources_catalog(rt):
    catalog = rt.sources_catalog()
    assert catalog["version"] == 5
    ids = {m["id"] for m in catalog["models"]}
    assert "smollm-135m" in ids


def test_unknown_model_says_so(rt):
    with pytest.raises(cav_runtime.CavRuntimeError) as e:
        rt.ensure("no-such-model-anywhere")
    assert e.value.code == "MESH-E-NOT-FOUND"
    assert "not in the catalog" in e.value.message


needs_model = pytest.mark.skipif(not MODEL, reason="set CAV_RUNTIME_TEST_MODEL to download a model")


@needs_model
def test_ensure_reports_progress(rt):
    phases = []
    result = rt.ensure(MODEL, on_progress=lambda e: phases.append(e["phase"]))
    assert result["model"].startswith(MODEL)
    assert phases[-1] == "load"


@needs_model
def test_chat(rt):
    reply = rt.chat(MODEL, [{"role": "user", "content": "Say hello."}], max_tokens=8, temperature=0)
    choice = reply["choices"][0]
    assert choice["message"]["content"]
    assert reply["usage"]["completion_tokens"] <= 8


@needs_model
def test_chat_stream_matches_the_response(rt):
    with rt.chat_stream(MODEL, [{"role": "user", "content": "Count to three."}], max_tokens=12, temperature=0) as s:
        text = "".join(s)
    assert text
    assert s.response["choices"][0]["message"]["content"] == text


@needs_model
def test_stop_from_the_callback(rt):
    seen = []

    def on_text(piece):
        seen.append(piece)
        return len(seen) < 2

    reply = rt.chat(MODEL, [{"role": "user", "content": "Tell a long story."}], max_tokens=64, on_text=on_text)
    assert reply["choices"][0]["finish_reason"] == "cancelled"
    assert len(seen) == 2


@needs_model
def test_leaving_the_loop_stops_the_model(rt):
    with rt.chat_stream(MODEL, [{"role": "user", "content": "Tell a long story."}], max_tokens=200) as s:
        next(iter(s))
    assert s.response["choices"][0]["finish_reason"] == "cancelled"


@needs_model
def test_decide(rt):
    answers = rt.decide(MODEL, {"state": "I was charged twice.", "questions": {
        "team": {"type": "choice", "criteria": ["billing", "shipping"]},
        "angry": {"type": "noul"}}})["answers"]
    assert answers["team"]["choice"] in ("billing", "shipping")
    assert abs(sum(answers["team"]["probabilities"].values()) - 1) < 1e-3
    assert 0 <= answers["angry"]["noul"] <= 1


@needs_model
def test_calls_from_several_threads(rt):
    """Answered at the same time, each call gets the answer it gets alone."""
    questions = ["Hi", "Count to five.", "Name a color.", "What is the sea?"]
    together = {}

    def ask(question):
        reply = rt.chat(MODEL, [{"role": "user", "content": question}], max_tokens=16, temperature=0)
        return reply["choices"][0]["message"]["content"]

    def run(question):
        try:
            together[question] = ask(question)
        except Exception as e:  # pragma: no cover
            together[question] = e

    alone = {q: ask(q) for q in questions}
    threads = [threading.Thread(target=run, args=(q,)) for q in questions]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert together == alone


@needs_model
def test_cancel_ensure(rt):
    with pytest.raises(cav_runtime.CancelledError):
        rt.ensure("smollm-360m", on_progress=lambda e: e["phase"] != "download")


@needs_model
def test_installed_lists_the_model(rt):
    names = [m.get("id") or m.get("name") for m in rt.installed()["models"]]
    assert MODEL in names
