"""Script reproducible para empaquetar lambda_maintenance_detector en formato ZIP.

Instala por defecto las dependencias runtime (pydantic, pydantic-settings, httpx)
para Linux x86_64 / Python 3.12 (AWS Lambda) en un directorio temporal de staging
antes de generar el ZIP determinista.
"""

import argparse
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from shared.logging import get_logger

_FIXED_ZIP_TIMESTAMP = (2026, 1, 1, 0, 0, 0)
_EXCLUDED_PARTS = {"__pycache__", "tests", "dist"}
_EXCLUDED_DEP_SUFFIXES = (".pyc", ".pyo")

RUNTIME_DEPENDENCIES: tuple[str, ...] = (
    "pydantic>=2.8,<3",
    "pydantic-settings>=2.4,<3",
    "httpx>=0.27,<1",
)


def build_pip_install_command(staging_dir: Path) -> list[str]:
    """Construye el comando pip multiplataforma compatible con AWS Lambda Python 3.12."""
    return [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--quiet",
        "--target",
        str(staging_dir),
        "--platform",
        "manylinux2014_x86_64",
        "--implementation",
        "cp",
        "--python-version",
        "3.12",
        "--only-binary=:all:",
        *RUNTIME_DEPENDENCIES,
    ]


def _default_pip_runner(command: Sequence[str]) -> None:
    subprocess.run(list(command), check=True)  # noqa: S603


def _iter_source_files(root: Path, relative_dir: str) -> list[Path]:
    base = root / relative_dir
    files: list[Path] = []
    for path in sorted(base.rglob("*.py")):
        if any(part in _EXCLUDED_PARTS for part in path.parts):
            continue
        files.append(path)
    return files


def _iter_staging_files(staging_dir: Path) -> list[Path]:
    files: list[Path] = []
    for path in sorted(staging_dir.rglob("*")):
        if not path.is_file():
            continue
        if any(
            part == "__pycache__" or part.endswith(".dist-info") or part == "bin"
            for part in path.parts
        ):
            continue
        if path.suffix in _EXCLUDED_DEP_SUFFIXES:
            continue
        files.append(path)
    return files


def _write_deterministic_entry(archive: ZipFile, arcname: str, data: bytes) -> None:
    info = ZipInfo(filename=arcname, date_time=_FIXED_ZIP_TIMESTAMP)
    info.compress_type = ZIP_DEFLATED
    archive.writestr(info, data)


def build_package(
    repo_root: Path | None = None,
    output_zip: Path | None = None,
    *,
    include_deps: bool = True,
    pip_runner: Callable[[Sequence[str]], None] | None = None,
) -> Path:
    """Genera un ZIP determinista con dependencias Linux x86_64, shared/ y la Lambda."""
    root = repo_root or Path(__file__).resolve().parents[2]
    target = output_zip or (
        root / "lambdas" / "maintenance_detector" / "dist" / "maintenance_detector.zip"
    )
    target.parent.mkdir(parents=True, exist_ok=True)

    files_to_pack: list[Path] = [
        root / "lambdas" / "__init__.py",
        *_iter_source_files(root, "shared"),
        *_iter_source_files(root, "lambdas/maintenance_detector"),
    ]

    runner = pip_runner or _default_pip_runner

    with TemporaryDirectory(prefix="urbanmove-lambda-stage-") as temp_dir:
        staging_dir = Path(temp_dir)
        if include_deps:
            runner(build_pip_install_command(staging_dir))

        with ZipFile(target, mode="w", compression=ZIP_DEFLATED) as archive:
            if include_deps:
                for dep_file in _iter_staging_files(staging_dir):
                    arcname = dep_file.relative_to(staging_dir).as_posix()
                    _write_deterministic_entry(archive, arcname, dep_file.read_bytes())

            for file_path in files_to_pack:
                arcname = file_path.relative_to(root).as_posix()
                _write_deterministic_entry(archive, arcname, file_path.read_bytes())

    return target


def main(argv: Sequence[str] | None = None) -> None:
    """Punto de entrada CLI: ``python -m lambdas.maintenance_detector.package``."""
    parser = argparse.ArgumentParser(
        description="Empaqueta lambda_maintenance_detector en formato ZIP para AWS Lambda."
    )
    parser.add_argument(
        "--skip-deps",
        action="store_true",
        help="Omite la instalacion de dependencias de terceros (solo para pruebas rapidas).",
    )
    args = parser.parse_args(argv)

    logger = get_logger(
        name="urbanmove.lambda.maintenance_detector.package",
        service_name="lambda-maintenance-detector",
    )
    zip_path = build_package(include_deps=not args.skip_deps)
    logger.info(
        "Lambda package created",
        extra={"extra_data": {"path": str(zip_path), "include_deps": not args.skip_deps}},
    )


if __name__ == "__main__":
    main()
