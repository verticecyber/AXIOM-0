#!/usr/bin/env python3
"""Materialize the bundled pilot workspaces and frozen F44 inputs."""

import argparse
import json
from pathlib import Path

from axiomc.dogfood_batch import materialize_batch_workspace
from axiomc.dogfood_proxy import DogfoodProxyService, _load_config


def prepare(destination: Path, profile: str):
    destination.mkdir(parents=True, exist_ok=False)
    host_policy = destination / "proxy/host-policy.json"
    host_policy.parent.mkdir()
    host_policy.write_text(json.dumps({
        "schema": "axiom.host.policy.v1", "capabilities": ["reserve.local.v1"],
        "peer_mode": "http" if profile == "consultable" else "http_opaque",
        "workers": 2, "budget_limit": 10,
    }, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    config_path = host_policy.parent / "config.json"
    config_path.write_text(json.dumps({
        "schema": "axiom.dogfood.proxy.config.v1",
        "accounting_workspace": "accounting/workspace",
        "policy_workspace": "policy/workspace",
        "workspace_policy": "workspace-policy.json",
        "host_policy": "host-policy.json",
        "http": {"host": "127.0.0.1", "port": 0, "profile": profile, "barrier": None},
    }, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    state_dir = destination / "proxy-state"
    service = DogfoodProxyService(_load_config(config_path), state_dir)
    service._ensure_workspaces()
    batch = materialize_batch_workspace(destination / "batch")
    return {"proxy": {"config": str(config_path), "state_dir": str(state_dir)}, "batch": batch}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--profile", choices=("consultable", "opaque"), default="consultable")
    args = parser.parse_args()
    print(json.dumps(prepare(args.output.resolve(), args.profile), sort_keys=True))


if __name__ == "__main__":
    main()
