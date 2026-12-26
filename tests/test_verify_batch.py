import json
import shutil
from argparse import Namespace
from pathlib import Path

from cadparts.verify import run_batch


def test_batch(tmp_path, capsys):
    data = Path(__file__).resolve().parents[1] / "examples" / "witness"
    args = Namespace(directory=tmp_path)
    assert run_batch(args) == 2
    capsys.readouterr()
    for name in ("A", "B1"):
        shutil.copy(data / f"{name}.step", tmp_path)
        shutil.copy(data / f"{name}.json", tmp_path)
    assert run_batch(args) == 0
    assert len(json.loads(capsys.readouterr().out)["results"]) == 2
    shutil.copy(data / "A.json", tmp_path / "B1.json")
    assert run_batch(args) == 1
    capsys.readouterr()
    shutil.copy(data / "K.json", tmp_path)
    assert run_batch(args) == 2
    reports = json.loads(capsys.readouterr().out)["results"]
    assert [reports[k]["status"] for k in ("A", "B1", "K")] == ["pass", "fail", "error"]
    shutil.copy(data / "A.step", tmp_path / "A.stp")
    assert run_batch(args) == 2
