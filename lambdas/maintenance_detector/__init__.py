"""Lambda de deteccion automatica de mantenimiento (UrbanMove)."""

from lambdas.maintenance_detector.handler import handle_sqs_event, lambda_handler

__all__ = ["handle_sqs_event", "lambda_handler"]
