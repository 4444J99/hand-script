#!/usr/bin/env python3
"""Python support policy helpers and the built-archive compatibility smoke check.

Subcommands (standard library only):

``matrix [--lines]``
    Print the supported versions from ``.github/python-support.json`` as a JSON list (the
    CI test matrix reads it), or one per line with ``--lines`` (for setup-python).

``smoke --interpreter PYTHON --dist DIR [--keep-going]``
    Install the wheel and the sdist found in DIR, each into a fresh virtual environment
    made by PYTHON, with no index and no dependencies, and run a focused smoke suite from
    a folder outside the checkout. Every failure is labelled with its phase:
    ``INCOMPATIBLE-BUILD`` (the archives are missing or malformed), ``INCOMPATIBLE-INSTALL``
    (pip could not install the archive), ``INCOMPATIBLE-METADATA`` (the installed metadata
    disagrees with the policy or the source), ``INCOMPATIBLE-RUNTIME`` (an installed
    command failed). The exit status is 1 if any phase failed.

``build --out DIR``
    Build the wheel and sdist once with hatchling's PEP 517 hooks.
"""

from __future__ import annotations

import argparse
import filecmp
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / ".github" / "python-support.json"
# Pip constraint variables are for CI's networked installs; the smoke phase has no index.
DROP_ENV = {"PYTHONPATH", "VIRTUAL_ENV", "PIP_CONSTRAINT", "PIP_BUILD_CONSTRAINT"}


class Failure(Exception):
    """A smoke failure carrying the phase that failed."""

    def __init__(self, phase: str, message: str) -> None:
        super().__init__(f"INCOMPATIBLE-{phase}: {message}")
        self.phase = phase


def load_policy() -> dict:
    return json.loads(POLICY.read_text(encoding="utf-8"))


def build(out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    built = []
    for hook in ("build_wheel", "build_sdist"):
        code = f"import sys, hatchling.build; print(hatchling.build.{hook}(sys.argv[1]))"
        done = subprocess.run(
            [sys.executable, "-c", code, str(out)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode:
            raise Failure("BUILD", f"{hook} failed:\n{done.stderr.strip()}")
        built.append(out / done.stdout.strip().splitlines()[-1])
    return built


def _env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in DROP_ENV}
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    return env


def _run(phase: str, argv: list[str], cwd: Path, env: dict[str, str]) -> str:
    done = subprocess.run(argv, capture_output=True, text=True, cwd=cwd, env=env, check=False)
    if done.returncode:
        raise Failure(
            phase, f"{' '.join(argv[-4:])} exited {done.returncode}: {done.stderr.strip()}"
        )
    return done.stdout


def find_archives(dist: Path) -> tuple[Path, Path]:
    wheels = sorted(dist.glob("*.whl"))
    sdists = sorted(dist.glob("*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        raise Failure(
            "BUILD",
            f"{dist} must hold one wheel and one sdist, found {len(wheels)} and {len(sdists)}",
        )
    return wheels[0], sdists[0]


def smoke_one(kind: str, archive: Path, interpreter: str, scratch: Path) -> None:
    """Install one archive with ``interpreter`` and exercise it from outside the checkout."""
    env = _env()
    try:
        probe = subprocess.run(
            [interpreter, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise Failure("INSTALL", f"interpreter {interpreter} cannot run: {exc}") from exc
    if probe.returncode:
        raise Failure("INSTALL", f"interpreter {interpreter} cannot run: {probe.stderr.strip()}")
    running = probe.stdout.strip()

    env_dir = scratch / f"venv-{kind}"
    try:
        subprocess.run(
            [interpreter, "-m", "venv", str(env_dir)], check=True, capture_output=True, env=env
        )
    except (subprocess.CalledProcessError, OSError) as exc:
        raise Failure("INSTALL", f"cannot create a virtual environment: {exc}") from exc
    bindir = env_dir / ("Scripts" if os.name == "nt" else "bin")
    python = bindir / "python"

    pip = [str(python), "-m", "pip", "install", "--quiet", "--no-deps", "--no-index"]
    if kind == "sdist":
        # Build requirements already installed for the running interpreter stay visible;
        # --no-build-isolation guarantees pip cannot contact an index.
        import hatchling

        site = subprocess.run(
            [str(python), "-c", "import site; print(site.getsitepackages()[0])"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        (Path(site) / "build-requirements.pth").write_text(
            str(Path(hatchling.__file__).resolve().parents[1]) + "\n", encoding="utf-8"
        )
        pip.append("--no-build-isolation")
    _run("INSTALL", [*pip, str(archive)], scratch, env)

    work = scratch / f"elsewhere-{kind}"
    work.mkdir()
    if ROOT in work.parents:
        raise Failure("RUNTIME", "the scratch folder is inside the checkout")

    # Metadata: the installed distribution agrees with the policy and the source.
    policy = load_policy()
    meta_code = (
        "import json, importlib.metadata as m, hand_script, sys;"
        "d = m.metadata('hand-script');"
        "print(json.dumps({'requires': d['Requires-Python'], 'version': d['Version'],"
        " 'module': hand_script.__version__, 'file': hand_script.__file__,"
        " 'python': '%d.%d' % sys.version_info[:2]}))"
    )
    meta = json.loads(_run("METADATA", [str(python), "-c", meta_code], work, env))
    if meta["requires"] != policy["requires_python"]:
        raise Failure(
            "METADATA",
            f"{kind} says Requires-Python {meta['requires']!r}, policy says "
            f"{policy['requires_python']!r}",
        )
    if meta["version"] != meta["module"]:
        raise Failure(
            "METADATA", f"{kind} metadata version {meta['version']} != module {meta['module']}"
        )
    if running not in policy["versions"]:
        raise Failure(
            "METADATA", f"Python {running} is not in the policy versions {policy['versions']}"
        )
    if not Path(meta["file"]).resolve().is_relative_to(env_dir.resolve()):
        raise Failure(
            "RUNTIME", f"hand_script imported from {meta['file']}, not the installed {kind}"
        )

    cli = str(bindir / "hand-script")
    out = _run("RUNTIME", [cli, "--version"], work, env).strip()
    if out != f"hand-script {meta['version']}":
        raise Failure("RUNTIME", f"--version printed {out!r}")

    report = json.loads(
        _run("RUNTIME", [cli, "doctor", "--json", "--output-dir", str(work)], work, env)
    )
    if report.get("ok") is not True:
        bad = [c["name"] for c in report["checks"] if c["status"] == "FAIL"]
        raise Failure("RUNTIME", f"doctor reported failures: {bad}")

    validate = (
        "import sys;"
        "from importlib import resources;"
        "from hand_script import doctor;"
        "bad = [];"
        "[bad.append(n) for n in doctor.EXPECTED_REGISTRIES"
        " if not resources.files('hand_script').joinpath('data', n + '.json').is_file()];"
        "sys.exit('missing registries: %s' % bad if bad else 0)"
    )
    _run("RUNTIME", [str(python), "-c", validate], work, env)
    registry = {c["name"]: c for c in report["checks"] if c["name"].startswith("registry.")}
    failed = [n for n, c in registry.items() if c["status"] != "OK"]
    if not registry or failed:
        raise Failure("RUNTIME", f"registry validation failed: {failed or 'no registry checks'}")

    first, second = work / "sheets-a", work / "sheets-b"
    _run("RUNTIME", [cli, "sheets", "greek", "--out", str(first)], work, env)
    _run("RUNTIME", [cli, "sheets", "greek", "--out", str(second)], work, env)
    names = sorted(p.name for p in first.iterdir())
    if not names or names != sorted(p.name for p in second.iterdir()):
        raise Failure("RUNTIME", f"sheet generation wrote {names}")
    _, mismatch, errors = filecmp.cmpfiles(first, second, names, shallow=False)
    if mismatch or errors:
        raise Failure("RUNTIME", f"sheet generation is not deterministic: {mismatch + errors}")


def smoke(interpreter: str, dist: Path, keep_going: bool) -> int:
    failures: list[str] = []
    try:
        wheel, sdist = find_archives(dist.resolve())
    except Failure as exc:
        print(exc, file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        for kind, archive in (("wheel", wheel), ("sdist", sdist)):
            try:
                smoke_one(kind, archive, interpreter, scratch)
            except Failure as exc:
                failures.append(f"{kind} with {interpreter}: {exc}")
                if not keep_going:
                    break
                continue
            print(f"ok: {kind} ({archive.name}) with {interpreter}")
    for line in failures:
        print(line, file=sys.stderr)
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p_matrix = sub.add_parser("matrix")
    p_matrix.add_argument("--lines", action="store_true")
    p_smoke = sub.add_parser("smoke")
    p_smoke.add_argument("--interpreter", required=True)
    p_smoke.add_argument("--dist", type=Path, required=True)
    p_smoke.add_argument("--keep-going", action="store_true")
    p_build = sub.add_parser("build")
    p_build.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "matrix":
        versions = load_policy()["versions"]
        print("\n".join(versions) if args.lines else json.dumps(versions))
        return 0
    if args.command == "build":
        try:
            for path in build(args.out):
                print(path)
        except Failure as exc:
            print(exc, file=sys.stderr)
            return 1
        return 0
    return smoke(args.interpreter, args.dist, args.keep_going)


if __name__ == "__main__":
    raise SystemExit(main())
