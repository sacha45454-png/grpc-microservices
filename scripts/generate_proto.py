#!/usr/bin/env python3
"""Генерация Python-кода из protos/recommendations.proto для обоих сервисов."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROTO_DIR = ROOT / "protos"
SERVICES = ("recommendations", "marketplace")


def main() -> int:
    for service in SERVICES:
        service_dir = ROOT / service
        service_dir.mkdir(exist_ok=True)
        subprocess.run(
            [
                sys.executable,
                "-m",
                "grpc_tools.protoc",
                "-I",
                str(PROTO_DIR),
                f"--python_out={service_dir}",
                f"--pyi_out={service_dir}",
                f"--grpc_python_out={service_dir}",
                "recommendations.proto",
            ],
            check=True,
        )
        generated = sorted(p.name for p in service_dir.glob("recommendations_pb2*"))
        print(f"{service} -> {', '.join(generated)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
