import json
import os
from contextlib import asynccontextmanager

import structlog
import uvicorn
from fastapi import FastAPI, HTTPException

from common.config import Settings
from common.logger import setup_logging
from domain.models import PublishLogRequest
from repositories.message_sources import PubSubMessageSource
from repositories.notifications import CompositeNotifier, GoogleChatNotifier, JsmNotifier, TelegramNotifier
from repositories.publish_resource import PubSubPublisher
from services.message_parser import MessageParser
from services.process import ProcessMessage
from services.rule_handlers.api.registry import APIRegistry
from services.rule_handlers.incident.registry import IncidentRegistry
from services.rule_handlers.log.registry import LogRegistry

logger = structlog.get_logger()


def create_app() -> FastAPI:
    settings = Settings()
    setup_logging(settings.log_level)

    logger.info(
        "Starting application",
        env=settings.env,
        log_level=settings.log_level,
    )

    publisher = PubSubPublisher(project_id=settings.project_id)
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
    api_registry = APIRegistry()
    log_registry = LogRegistry()

    use_case = ProcessMessage(
        message_source=pubsub_adapter,
        parser=message_parser,
        settings=settings,
        api_handlers=api_registry.get_handlers(),
        log_handlers=log_registry.get_handlers(),
        incident_handlers=incident_registry.get_handlers(),
        notifier=composite_notifier,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info("Starting message processing in background...")
        use_case.run()
        yield
        logger.info("Initiating graceful shutdown...")
        use_case.stop()
        logger.info("Shutdown complete.")

    web_app = FastAPI(title="PubSub Ingestion API", lifespan=lifespan)

    @web_app.get("/")
    def health_check():
        return {"status": "OK"}

    @web_app.post("/publish")
    async def publish_endpoint(req: PublishLogRequest):
        try:
            payload_dict = req.to_pubsub_payload()
            payload_bytes = json.dumps(payload_dict, ensure_ascii=False).encode("utf-8")
            msg_id = publisher.publish_message(
                topic_id=settings.topic_id,
                data=payload_bytes,
            )
            logger.debug("Published payload successfully", payload=payload_dict)
            return {"status": "success", "message_id": msg_id}

        except Exception as e:
            logger.error("Failed to publish message", error=str(e))
            raise HTTPException(status_code=500, detail=f"Failed to publish: {str(e)}")

    logger.info("Application initialized successfully")
    return web_app


def main() -> None:
    web_app = create_app()
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(web_app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()