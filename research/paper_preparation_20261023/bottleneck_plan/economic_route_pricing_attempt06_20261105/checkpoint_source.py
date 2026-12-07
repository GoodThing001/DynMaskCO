"""Resolve the single f0_r0 checkpoint from the approved plan record."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path


def resolve_checkpoint(plan: dict) -> dict:
    record = plan["checkpoint_reference"]
    if (record["id"] != "f0_r0" or record["train_seed"] != 2000 or
            record["steps"] != 1440 or
            record["remote_directory"] != plan["checkpoint_directory"] or
            record["metadata_sha256"] != plan["checkpoint_metadata_sha256"]):
        raise ValueError("approved f0_r0 checkpoint identity differs")
    directory = Path(record["remote_directory"])
    if not directory.is_absolute() or not directory.is_dir():
        raise FileNotFoundError("approved checkpoint directory missing")
    metadata = directory / "checkpoint.json"
    weights = directory / "weights.npz"
    if not metadata.is_file() or not weights.is_file():
        raise FileNotFoundError("approved checkpoint metadata or weights missing")
    if not os.access(metadata, os.R_OK) or not os.access(weights, os.R_OK):
        raise PermissionError("approved checkpoint metadata or weights unreadable")
    if hashlib.sha256(metadata.read_bytes()).hexdigest() != record["metadata_sha256"]:
        raise ValueError("approved checkpoint metadata differs")
    if not record["files"].get("weights.npz"):
        raise ValueError("approved checkpoint weight identity missing")
    return record
