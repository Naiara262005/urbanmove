"""Tests unitarios del handler SQS (ReportBatchItemFailures) y empaquetado ZIP."""

import json
from pathlib import Path
from zipfile import ZipFile

from lambdas.maintenance_detector.client import InMemoryMaintenanceClient
from lambdas.maintenance_detector.handler import lambda_handler
from lambdas.maintenance_detector.package import build_package
from lambdas.maintenance_detector.processor import MaintenanceDetectorProcessor
from shared.events import EventFactory, EventType
from shared.idempotency import InMemoryProcessedEventsStore


def test_lambda_handler_processes_raw_and_sns_envelope_records() -> None:
    client = InMemoryMaintenanceClient()
    store = InMemoryProcessedEventsStore()
    processor = MaintenanceDetectorProcessor(
        maintenance_client=client,
        processed_events_store=store,
    )
    factory = EventFactory(source="availability")

    raw_event = factory.create(
        EventType.VEHICLE_BATTERY_LOW,
        payload={"vehicle_id": "bike-raw", "zone_id": "zone-a", "battery_level": 11},
    )
    wrapped_event = factory.create(
        EventType.INCIDENT_REPORTED,
        payload={"vehicle_id": "scooter-sns", "zone_id": "zone-b", "description": "Broken light"},
    )
    normal_ride = factory.create(
        EventType.RIDE_FINISHED,
        payload={
            "vehicle_id": "bike-ok",
            "destination_zone_id": "zone-a",
            "battery_level": 88,
            "uses_since_last_inspection": 3,
        },
    )

    sqs_event = {
        "Records": [
            {"messageId": "msg-1", "body": raw_event.to_json()},
            {"messageId": "msg-2", "body": json.dumps({"Message": wrapped_event.to_json()})},
            {"messageId": "msg-3", "body": normal_ride.to_json()},
        ]
    }

    response = lambda_handler(sqs_event, None, processor=processor)

    assert response == {"batchItemFailures": []}
    assert [cmd.vehicle_id for cmd, _ in client.commands] == ["bike-raw", "scooter-sns"]


def test_lambda_handler_reports_only_failed_items_for_sqs_retry_and_dlq() -> None:
    failing_client = InMemoryMaintenanceClient(fail_always=True)
    store = InMemoryProcessedEventsStore()
    processor = MaintenanceDetectorProcessor(
        maintenance_client=failing_client,
        processed_events_store=store,
    )
    factory = EventFactory(source="availability")

    normal_ride = factory.create(
        EventType.RIDE_FINISHED,
        payload={
            "vehicle_id": "bike-healthy",
            "destination_zone_id": "zone-a",
            "battery_level": 90,
            "uses_since_last_inspection": 5,
        },
    )
    low_battery = factory.create(
        EventType.VEHICLE_BATTERY_LOW,
        payload={"vehicle_id": "scooter-down", "zone_id": "zone-c", "battery_level": 10},
    )

    sqs_event = {
        "Records": [
            {"messageId": "msg-ok", "body": normal_ride.to_json()},
            {"messageId": "msg-fail", "body": low_battery.to_json()},
            {"messageId": "msg-malformed", "body": "not-valid-json"},
        ]
    }

    response = lambda_handler(sqs_event, None, processor=processor)

    assert response == {
        "batchItemFailures": [
            {"itemIdentifier": "msg-fail"},
            {"itemIdentifier": "msg-malformed"},
        ]
    }
    assert store.has_been_processed(normal_ride.event_id) is True
    assert store.has_been_processed(low_battery.event_id) is False


def test_build_package_creates_deterministic_zip_without_tests(tmp_path: Path) -> None:
    output_zip = tmp_path / "maintenance_detector.zip"
    created = build_package(output_zip=output_zip, include_deps=False)

    assert created.exists()
    with ZipFile(created, "r") as archive:
        names = set(archive.namelist())

    assert "lambdas/maintenance_detector/handler.py" in names
    assert "lambdas/maintenance_detector/processor.py" in names
    assert "shared/events/domain_event.py" in names
    assert not any("/tests/" in name for name in names)


def test_build_package_invokes_linux_x86_64_pip_and_packs_staged_dependencies(
    tmp_path: Path,
) -> None:
    captured_commands: list[list[str]] = []

    def _fake_pip_runner(command) -> None:
        cmd_list = list(command)
        captured_commands.append(cmd_list)
        target_idx = cmd_list.index("--target") + 1
        staging_dir = Path(cmd_list[target_idx])
        (staging_dir / "httpx").mkdir(parents=True, exist_ok=True)
        (staging_dir / "httpx" / "__init__.py").write_text("# stub httpx\n", encoding="utf-8")
        (staging_dir / "httpx-0.29.0.dist-info").mkdir(parents=True, exist_ok=True)
        (staging_dir / "httpx-0.29.0.dist-info" / "METADATA").write_text("meta", encoding="utf-8")

    output_zip = tmp_path / "with_deps.zip"
    build_package(output_zip=output_zip, include_deps=True, pip_runner=_fake_pip_runner)

    assert len(captured_commands) == 1
    cmd = captured_commands[0]
    assert "--platform" in cmd
    assert "manylinux2014_x86_64" in cmd
    assert "--python-version" in cmd
    assert "3.12" in cmd
    assert "--only-binary=:all:" in cmd

    with ZipFile(output_zip, "r") as archive:
        names = set(archive.namelist())

    assert "httpx/__init__.py" in names
    assert not any(".dist-info/" in name for name in names)
    assert "lambdas/maintenance_detector/handler.py" in names
