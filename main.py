import json
import signal
import threading

import structlog

from common.config import Settings
from common.logger import setup_logging

from repositories.message_sources import PubSubMessageSource
from repositories.notifications import CompositeNotifier
from repositories.notifications import GoogleChatNotifier
from repositories.notifications import JsmNotifier
from repositories.notifications import TelegramNotifier

from services.message_parser import MessageParser
from services.process import ProcessMessage
from services.rule_handlers.incident.registry import IncidentRegistry
from services.rule_handlers.log.registry import LogRegistry


from domain.models import PublishLogRequest
from repositories.publish_resource import PubSubPublisher

logger = structlog.get_logger()

from fastapi import FastAPI, HTTPException


def create_app() -> tuple[ProcessMessage, FastAPI]:
    settings = Settings()
    setup_logging(settings.log_level)

    logger.info(
        "Starting application",
        env=settings.env,
        log_level=settings.log_level,
    )

    publisher = PubSubPublisher(project_id=settings.project_id)
    web_app = FastAPI(title="PubSub Ingestion API")

    @web_app.post("/publish")
    async def publish_endpoint(req: PublishLogRequest):

        try:
            payload_dict = req.to_pubsub_payload()
            payload_bytes = json.dumps(payload_dict, ensure_ascii=False).encode(
                "utf-8"
            )
            msg_id = publisher.publish_message(
                topic_id=settings.topic_id,
                data=payload_bytes,
            )
            print(payload_dict)
            return {"status": "success", "message_id": msg_id}

        except Exception as e:
            logger.error("Failed to publish message", error=str(e))
            raise HTTPException(status_code=500, detail=f"Failed to publish: {str(e)}")

    pubsub_adapter = PubSubMessageSource(
        project_id=settings.project_id,
        subscription_id=settings.subscription_id,
        max_messages=settings.pubsub_max_messages,
    )

    notifiers = [
        TelegramNotifier(
            bot_token=settings.telegram_bot_token,
            chat_id=settings.telegram_chat_id,
        ),
        JsmNotifier(
            api_key=settings.jsm_api_key,
        ),
        GoogleChatNotifier(
            settings=settings,
        ),
    ]
    composite_notifier = CompositeNotifier(notifiers)
    message_parser = MessageParser(settings.env)

    incident_registry = IncidentRegistry()
    log_registry = LogRegistry()

    use_case = ProcessMessage(
        message_source=pubsub_adapter,
        parser=message_parser,
        settings=settings,
        log_handlers=log_registry.get_handlers(),
        # log_handlers=[],
        # incident_handlers=incident_registry.get_handlers(),
        incident_handlers=[],
        notifier=composite_notifier,
    )

    logger.info("Application initialized successfully")

    return use_case, web_app


def main() -> None:
    use_case, web_app = create_app()
    shutdown_event = threading.Event()

    def _signal_handler(*_):
        logger.info("Shutdown signal received. Stopping application...")
        shutdown_event.set()

    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    try:
        # consumer_thread = threading.Thread(target=use_case.run, daemon=True)
        # consumer_thread.start()
        use_case.run()

        # import uvicorn
        # uvicorn.run(web_app, host="0.0.0.0", port=8000)

        shutdown_event.wait()
    except Exception as e:
        logger.exception("Fatal error during application runtime", error=str(e))
    finally:
        logger.info("Initiating graceful shutdown...")
        use_case.stop()
        # consumer_thread.stop()
        logger.info("Shutdown complete.")


if __name__ == "__main__":
    main()
