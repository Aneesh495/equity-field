"""Atomic publication and separate evidence verification."""

import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import __version__
from .audit import verify_book
from .campaign import campaign, frozen_plan
from .engine import playback
from .fixtures import demo
from .market import Market
from .panel import diagnostic
from .render import render
from .research_audit import audit_comparison
from .storage import (Invalid, digest, file_digest, read, read_bytes, require, write, write_bytes)

BASE_FILES = {"input.json", "plan.json", "book.json", "run.json", "report.html"}
RESEARCH_FILES = {"method.json", "research.json", "passive.json"}


def source_identity():
    root = Path(__file__).resolve().parents[1]
    if (root / "SOURCE").is_file():
        return (root / "SOURCE").read_text().strip()
    if (root / ".git").exists():
        git = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                             capture_output=True, timeout=5, text=True)
        dirty = subprocess.run(["git", "-C", str(root), "status", "--porcelain"],
                               capture_output=True, timeout=5, text=True)
        if git.returncode == dirty.returncode == 0:
            return git.stdout.strip() + ("+dirty" if dirty.stdout else "")
    return "unavailable"


def make_manifest(directory, names):
    return {"schema": 1, "entries": {name: file_digest(directory / name) for name in sorted(names)}}


def record(destination, market, mode, plan=None, method=None):
    """Create an evidence directory by atomic rename on its destination volume."""
    dst = Path(destination).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    lock = dst.with_name(f".{dst.name}.lock")
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise Invalid("another writer owns the evidence destination") from exc
    stage = None
    try:
        os.close(descriptor)
        require(not dst.exists(), "evidence destination already exists")
        stage = Path(tempfile.mkdtemp(prefix=f".{dst.name}.", dir=dst.parent))
        started = time.perf_counter()
        if mode == "research":
            plan, book, research, comparator = campaign(market, method, include_comparator=True)
        else:
            book, research, comparator = playback(market, plan), None, None
        source = source_identity()
        run_id = digest([mode, source, market.hash, digest(plan), digest(method)])[:16]
        runtime = {"schema": 1, "mode": mode, "market_hash": market.hash, "plan_hash": digest(plan),
                   "method_hash": digest(method), "run_id": run_id, "source": source,
                   "version": __version__, "wall_seconds": round(time.perf_counter() - started, 6),
                   "python": platform.python_version(), "platform": platform.platform(),
                   "processor": platform.processor() or platform.machine(), "logical_cpus": os.cpu_count(),
                   "execution_status": "completed"}
        for name, item in {"input.json": market.data, "book.json": book,
                           "plan.json": plan, "run.json": runtime}.items():
            write(stage / name, item)
        names = BASE_FILES.copy()
        if research is not None:
            write(stage / "research.json", research)
            write(stage / "method.json", method)
            write(stage / "passive.json", comparator)
            names.update(RESEARCH_FILES)
        write_bytes(stage / "report.html", render(market, plan, book, research, run_id))
        write(stage / "manifest.json", make_manifest(stage, names))
        stage.rename(dst)
        stage = None
    finally:
        if stage:
            shutil.rmtree(stage)
        lock.unlink(missing_ok=True)
    return runtime


def verify(directory, expected_source=None, trusted_input=None, trusted_method=None):
    root = Path(directory)
    require(root.is_dir(), "evidence directory missing")
    manifest = read(root / "manifest.json")
    require(manifest["schema"] == 1 and set(manifest["entries"]) in
            (BASE_FILES, BASE_FILES | RESEARCH_FILES), "manifest entry set mismatch")
    names = set(manifest["entries"])
    require({item.name for item in root.iterdir()} == names | {"manifest.json"}, "evidence file set mismatch")
    for name, value in manifest["entries"].items():
        path = root / name
        require(path.is_file() and not path.is_symlink(), f"invalid evidence path {name}")
        require(file_digest(path) == value, f"digest mismatch {name}")
    runtime = read(root / "run.json")
    require(runtime["schema"] == 1 and runtime["mode"] in {"demo", "manual", "research"}
            and runtime["execution_status"] == "completed" and runtime["wall_seconds"] >= 0,
            "invalid run record")
    if expected_source is not None:
        require(runtime["source"] == expected_source, "source identity mismatch")
    market = Market(read(root / "input.json"))
    plan = read(root / "plan.json")
    book = read(root / "book.json")
    require(market.hash == runtime["market_hash"] and digest(plan) == runtime["plan_hash"],
            "run input or plan identity mismatch")
    if trusted_input is not None:
        require(market.hash == digest(read(trusted_input)), "trusted input mismatch")
    if market.data["kind"] == "licensed":
        require(trusted_input is not None, "licensed evidence requires the trusted normalized input")
    if runtime["mode"] == "demo":
        known_input, known_plan = demo()
        require(market.hash == digest(known_input) and digest(plan) == digest(known_plan),
                "demo source or intent mismatch")
    audit = verify_book(market, plan, book)
    research, method = None, None
    if runtime["mode"] == "research":
        require("method.json" in names, "missing campaign evidence")
        method = read(root / "method.json")
        research = read(root / "research.json")
        require(runtime["method_hash"] == digest(method), "frozen method identity mismatch")
        if trusted_method is not None:
            require(digest(read(trusted_method)) == digest(method), "trusted method mismatch")
        if market.data["kind"] == "licensed":
            require(trusted_method is not None, "licensed research requires the frozen method")
        else:
            require(method["profile"] in {"quick", "full"}
                    and digest(frozen_plan(method["profile"])) == digest(method),
                    "synthetic frozen method mismatch")
            require(digest(diagnostic(method["profile"])) == market.hash, "synthetic research input mismatch")
        comparator = read(root / "passive.json")
        audit.update(audit_comparison(market, plan, book, comparator, method, research))
        reproduced_plan, _, reproduced_metrics, reproduced_passive = campaign(market, method, include_comparator=True)
        require(digest(reproduced_plan) == digest(plan), "research decision replay mismatch")
        require(digest(reproduced_passive["plan"]) == digest(comparator["plan"]),
                "risk-passive decision replay mismatch")
        require(digest(reproduced_metrics) == digest(research), "research trial or outcome replay mismatch")
        audit["trials"] = research["completed_trials"]
    else:
        require("method.json" not in names and runtime["method_hash"] == digest(None), "unexpected method files")
    reference = digest([runtime["mode"], runtime["source"], market.hash, digest(plan), digest(method)])[:16]
    require(reference == runtime["run_id"], "run identifier mismatch")
    require(read_bytes(root / "report.html") == render(market, plan, book, research, reference),
            "terminal report does not match verified artifacts")
    return {"status": "passed", "mode": runtime["mode"], "run_id": reference,
            "source": runtime["source"], "market_hash": market.hash, **audit}
