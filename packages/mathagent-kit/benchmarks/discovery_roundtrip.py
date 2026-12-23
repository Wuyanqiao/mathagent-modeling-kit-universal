"""Exercise equation discovery through separate CLI and stdio MCP processes, offline.

Run with the kit's Python. Each run creates and discards its own confirmed
workspace. No package internals are imported by this client.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


BIN = Path(__file__).resolve().parents[1] / "bin"
CASES = ("saturation", "threshold", "interaction", "zero_gain")


def _require(condition, context):
    if not condition:
        raise RuntimeError(context)


def _write(path, data):
    path.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")


def _invoke(ws, args, stdin):
    proc = subprocess.run([sys.executable, "-B", "-X", "utf8", *args], cwd=ws,
                          env=dict(os.environ, OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1"),
                          input=stdin, capture_output=True, encoding="utf-8", timeout=90)
    _require(proc.stdout and proc.returncode in (0, 1),
             f"{args[0].name} exit={proc.returncode} {proc.stderr[-700:]}")
    return proc


def cli(ws, action, payload, ok=True):
    proc = _invoke(ws, [BIN / "mma_entry.py", "evidence", action, "--workspace", str(ws),
                        "--payload", "-", "--json"], json.dumps(payload))
    data = json.loads(proc.stdout)
    _require(data["ok"] is ok and proc.returncode == int(not ok),
             f"CLI {action} status mismatch {data.get('error', '')}")
    return data


def mcp(ws, action, payload, ok=True):
    arguments = dict(workspace=str(ws), action=action, payload=payload)
    requests = [
        dict(id=1, method="initialize", params=dict(protocolVersion="2024-11-05", capabilities={},
                                                   clientInfo=dict(name="roundtrip", version="1"))),
        dict(method="notifications/initialized"),
        dict(id=2, method="tools/call", params=dict(name="manage_evidence", arguments=arguments)),
    ]
    stdin = "".join(json.dumps(dict(row, jsonrpc="2.0")) + "\n" for row in requests)
    proc = _invoke(ws, [BIN / "mcp_entry.py"], stdin)
    init, response = [json.loads(line) for line in proc.stdout.splitlines()]
    _require(proc.returncode == 0 and init["id"] == 1 and response["id"] == 2
             and init["result"]["serverInfo"]["name"] == "mathagent-modeling",
             "MCP handshake or response ID mismatch")
    result = response["result"]
    data = json.loads(result["content"][0]["text"])
    _require(data["ok"] is ok and result["isError"] is (not ok),
             f"MCP {action} status mismatch {data.get('error', '')}")
    return data


def _case(name):
    """Noiseless positive and negative controls. The knot is a training quantile."""
    interaction = name == "interaction"

    def row(i, j=0):
        x, z = (i + 1) / 16, (j + 1) / 4
        hinge = max(0, x - 9/16)
        y = {"saturation": 100*x / (x + 9/16), "threshold": 2 + x + 4*hinge,
             "interaction": 2 + x + 6*hinge*z, "zero_gain": 2 + 3*x}[name]
        return dict(id=f"{name}_{i}_{j}", x=[x, z] if interaction else [x], y=y)

    train = [row(i, j) for i in range(0, 17, 2) for j in range(5 if interaction else 1)]
    calibration = [row(i, i % 5) for i in (1, 5, 9, 13)]
    test = [row(i, i % 5) for i in (3, 7, 11, 15)]
    return (dict(features=["load", "drive"] if interaction else ["load"], fit=train,
                 calibration=calibration, minimum_gain=.0001, max_terms=2),
            dict(kind="model_discovery", test=test))


def _exercise(ws, index, name):
    writer, reader = (cli, mcp) if index % 2 else (mcp, cli)
    dev, holdout = _case(name)
    proposal = dict(id=name, path=f"{name}.json", subproblem=f"q{index}")
    check = dict(id=f"test_{name}", path=f"test_{name}.json", subproblem=f"q{index}", depends_on=[name])
    _write(ws / proposal["path"], dev)
    proposed = writer(ws, "propose", proposal)["record"]
    _require(proposed["kind"] == "proposal", "proposal was not frozen")
    # The holdout file does not exist in this workspace until after selection.
    if index == 1:
        invalid = dict(holdout, test=[*holdout["test"], dev["fit"][0]])
        _write(ws / check["path"], invalid)
        rejected = reader(ws, "verify", check, ok=False)
        _require("id" in rejected["error"].lower(), "expected repeated sample ID rejection")
    _write(ws / check["path"], holdout)
    verified = reader(ws, "verify", check)["record"]
    details = verified["details"]
    _require(verified["kind"] == "verification" and verified["parents"] == {name: proposed["digest"]},
             "verification lost its proposal digest")
    _require(details["n"] == 4 and details["rmse"] < 1e-7, f"{name} equation recovery failed")
    # The additive spline itself solves the threshold control, so accurate
    # prediction alone is insufficient evidence for an incremental contribution.
    expected = name in ("saturation", "interaction")
    _require(details["meets_threshold"] is expected, f"unexpected comparison outcome for {name}")
    for client in (writer, reader):
        trace = client(ws, "trace", {"id": check["id"]})
        _require(trace["chain"] == {name: proposed, check["id"]: verified},
                 f"{client.__name__} failed to replay {name}")
    if index == 2:
        replay = dict(check, id="second_holdout")
        rejected = writer(ws, "verify", replay, ok=False)
        _require("留出" in rejected["error"], "a repeated holdout was not identified")
    return dict(route=f"{writer.__name__}->{reader.__name__}", rmse=float(f"{details['rmse']:.8g}"),
                reference=details["reference"], gain=float(f"{details['gain']:.8g}"),
                meets_threshold=details["meets_threshold"])


def run():
    with tempfile.TemporaryDirectory(prefix="mma-roundtrip-") as tmp:
        ws = Path(tmp).resolve()
        (ws / ".mh").mkdir()
        _write(ws / ".mh/writing_spec.json", dict(intake=dict(confirmed=True, problem_scope="1,2,3,4")))
        cases = {name: _exercise(ws, i, name) for i, name in enumerate(CASES, 1)}
        # Alter only a synthetic training response, leaving the ledger untouched.
        dev, _ = _case("saturation")
        dev["fit"][0]["y"] += 1
        _write(ws / "saturation.json", dev)
        for client in (cli, mcp):
            stale = client(ws, "trace", {"id": "test_saturation"}, ok=False)
            _require(stale["stale"] == ["saturation", "test_saturation"],
                     f"{client.__name__} missed the changed development input")
        return dict(ok=True, cases=cases, negative_controls=["overlapping_id", "repeated_holdout",
                                                           "stale_proposal_and_verification"],
                    scope="Synthetic noiseless data with training-grid knots and four holdout points each. "
                          "Validates local CLI/MCP process handoff and evidence replay. "
                          "Does not establish novelty, real-task generalization or host UI behavior.")


if __name__ == "__main__":
    try:
        report = run()
    except (KeyError, TypeError, ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        report = dict(ok=False, error=str(exc))
    print(json.dumps(report, ensure_ascii=False, allow_nan=False))
    raise SystemExit(0 if report["ok"] else 1)
