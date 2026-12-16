"""Relay ligero SQS -> HTTP POST /events para entorno local (LocalStack).

Consume mensajes de las colas ``urbanmove-availability-sync-<env>`` y
``urbanmove-relocation-sync-<env>``, propaga ``X-Correlation-ID`` y solo borra
el mensaje de SQS cuando el microservicio responde 2xx (en caso contrario deja
el mensaje visible tras el visibility timeout para reintento y derivacion a DLQ).
"""

import argparse
import json
import os
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import httpx

from shared.aws import AWSClientFactory
from shared.config import Settings
from shared.events import DomainEvent
from shared.logging import correlation_context, get_logger

_HTTP_OK_MIN = 200
_HTTP_OK_MAX = 300


@dataclass(frozen=True)
class RelayRoute:
    """Asociacion entre una cola SQS y el endpoint HTTP destino."""

    queue_name: str
    target_url: str


@dataclass
class RelayStats:
    """Resumen de mensajes reenviados y fallidos en una iteracion del relay."""

    forwarded: int = 0
    failed: int = 0


def extract_domain_event(raw_body: str) -> DomainEvent:
    """Deserializa un DomainEvent desde SQS (raw delivery o SNS envelope)."""
    if not raw_body.strip():
        msg = "SQS message body is empty"
        raise ValueError(msg)
    parsed = json.loads(raw_body)
    if isinstance(parsed, dict) and "Message" in parsed and "event_id" not in parsed:
        return DomainEvent.from_json(str(parsed["Message"]))
    return DomainEvent.from_json(raw_body)


def relay_route_once(
    *,
    sqs_client: Any,
    http_client: httpx.Client,
    route: RelayRoute,
    queue_url: str,
    max_messages: int = 10,
    wait_time_seconds: int = 0,
) -> RelayStats:
    """Lee un lote de mensajes de SQS y los reenvia a POST /events."""
    logger = get_logger(name="urbanmove.scripts.local_event_relay", service_name="event-relay")
    stats = RelayStats()

    response = sqs_client.receive_message(
        QueueUrl=queue_url,
        MaxNumberOfMessages=max_messages,
        WaitTimeSeconds=wait_time_seconds,
    )
    messages = response.get("Messages", [])

    for message in messages:
        receipt_handle = str(message.get("ReceiptHandle", ""))
        body = str(message.get("Body", ""))
        try:
            event = extract_domain_event(body)
        except Exception:
            logger.exception(
                "Invalid SQS message payload; leaving message in queue for DLQ",
                extra={"extra_data": {"queue_name": route.queue_name}},
            )
            stats.failed += 1
            continue

        with correlation_context(event.correlation_id):
            try:
                http_response = http_client.post(
                    route.target_url,
                    content=event.to_json(),
                    headers={
                        "Content-Type": "application/json",
                        "X-Correlation-ID": event.correlation_id,
                    },
                )
            except httpx.HTTPError:
                logger.exception(
                    "HTTP delivery failed; keeping SQS message for retry/DLQ",
                    extra={
                        "extra_data": {
                            "queue_name": route.queue_name,
                            "target_url": route.target_url,
                            "event_id": str(event.event_id),
                        }
                    },
                )
                stats.failed += 1
                continue

            if _HTTP_OK_MIN <= http_response.status_code < _HTTP_OK_MAX:
                sqs_client.delete_message(QueueUrl=queue_url, ReceiptHandle=receipt_handle)
                stats.forwarded += 1
                logger.info(
                    "Relayed event successfully",
                    extra={
                        "extra_data": {
                            "queue_name": route.queue_name,
                            "event_id": str(event.event_id),
                            "event_type": event.event_type.value,
                            "status_code": http_response.status_code,
                        }
                    },
                )
            else:
                stats.failed += 1
                logger.warning(
                    "Target returned non-2xx; keeping SQS message for retry/DLQ",
                    extra={
                        "extra_data": {
                            "queue_name": route.queue_name,
                            "target_url": route.target_url,
                            "event_id": str(event.event_id),
                            "status_code": http_response.status_code,
                        }
                    },
                )

    return stats


def build_default_routes(environment: str = "dev") -> list[RelayRoute]:
    """Construye las rutas por defecto para availability-sync y relocation-sync."""
    availability_url = os.getenv("AVAILABILITY_SERVICE_URL", "http://localhost:8001").rstrip("/")
    relocation_url = os.getenv("RELOCATION_SERVICE_URL", "http://localhost:8004").rstrip("/")
    return [
        RelayRoute(
            queue_name=f"urbanmove-availability-sync-{environment}",
            target_url=f"{availability_url}/events",
        ),
        RelayRoute(
            queue_name=f"urbanmove-relocation-sync-{environment}",
            target_url=f"{relocation_url}/events",
        ),
    ]


def main(argv: Sequence[str] | None = None) -> None:
    """CLI: ``python -m scripts.local_event_relay [--once]``."""
    parser = argparse.ArgumentParser(
        description="Reenvia eventos SQS de LocalStack hacia POST /events de los microservicios."
    )
    parser.add_argument("--once", action="store_true", help="Ejecuta una sola pasada y sale.")
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=1.0,
        help="Segundos de espera entre pasadas en modo continuo.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=5.0,
        help="Timeout HTTP en segundos al llamar a POST /events.",
    )
    args = parser.parse_args(argv)

    settings = Settings(urbanmove_service_name="event-relay")
    sqs_client = AWSClientFactory(settings).create_client("sqs")
    routes = build_default_routes(environment=settings.environment)
    queue_urls = {
        route.queue_name: sqs_client.get_queue_url(QueueName=route.queue_name)["QueueUrl"]
        for route in routes
    }

    with httpx.Client(timeout=args.timeout) as http_client:
        while True:
            for route in routes:
                relay_route_once(
                    sqs_client=sqs_client,
                    http_client=http_client,
                    route=route,
                    queue_url=queue_urls[route.queue_name],
                )
            if args.once:
                break
            time.sleep(args.poll_interval)


if __name__ == "__main__":
    main()
