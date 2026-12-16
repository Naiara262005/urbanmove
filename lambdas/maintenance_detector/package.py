"""Script reproducible para empaquetar lambda_maintenance_detector en formato ZIP."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from shared.logging import get_logger

_FIXED_ZIP_TIMESTAMP = (2026, 1, 1, 0, 0, 0)
_EXCLUDED_PARTS = {"__pycache__", "tests", "dist"}


def _iter_source_files(root: Path, relative_dir: str) -> list[Path]:
    base = root / relative_dir
    files: list[Path] = []
    for path in sorted(base.rglob("*.py")):
        if any(part in _EXCLUDED_PARTS for part in path.parts):
            continue
        files.append(path)
    return files


def build_package(repo_root: Path | None = None, output_zip: Path | None = None) -> Path:
    """Genera un ZIP determinista con shared/ y lambdas/maintenance_detector/."""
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

    with ZipFile(target, mode="w", compression=ZIP_DEFLATED) as archive:
        for file_path in files_to_pack:
            arcname = file_path.relative_to(root).as_posix()
            info = ZipInfo(filename=arcname, date_time=_FIXED_ZIP_TIMESTAMP)
            info.compress_type = ZIP_DEFLATED
            archive.writestr(info, file_path.read_bytes())

    return target


def main() -> None:
    """Punto de entrada CLI: ``python -m lambdas.maintenance_detector.package``."""
    logger = get_logger(
        name="urbanmove.lambda.maintenance_detector.package",
        service_name="lambda-maintenance-detector",
    )
    zip_path = build_package()
    logger.info("Lambda package created", extra={"extra_data": {"path": str(zip_path)}})


if __name__ == "__main__":
    main()
