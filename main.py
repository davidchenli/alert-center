import os
import json
from contextlib import asynccontextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

import structlog
import uvicorn
from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED, JobExecutionEvent
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI, HTTPException

from common.config import Settings
from common.logger import setup_logging
from domain.models import PublishLogRequest
from repositories.message_sources import PubSubMessageSource
from repositories.notifications import CompositeNotifier, GoogleChatNotifier, JsmNotifier, TelegramNotifier
from repositories.publish_resource import PubSubPublisher
from services.cronjob.certificate_monitor import CertificateMonitor
from services.message_parser import MessageParser
from services.process import ProcessMessage
from services.rule_handlers.incident.registry import IncidentRegistry
from services.rule_handlers.log.registry import LogRegistry
from services.rule_handlers.api.registry import APIRegistry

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

    job_history: dict[str, dict] = {}

    def job_listener(event: JobExecutionEvent) -> None:
        now_str = datetime.now(ZoneInfo("Asia/Taipei")).isoformat()
        if event.exception:
            logger.error(
                "Scheduled job failed",
                job_id=event.job_id,
                error=str(event.exception),
            )
            job_history[event.job_id] = {
                "last_run_at": now_str,
                "status": "ERROR",
                "error": str(event.exception),
            }
        else:
            logger.info(
                "Scheduled job executed successfully",
                job_id=event.job_id,
            )
            job_history[event.job_id] = {
                "last_run_at": now_str,
                "status": "SUCCESS",
                "error": None,
            }

    scheduler = AsyncIOScheduler(timezone="Asia/Taipei")
    scheduler.add_listener(job_listener, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)

    for target in settings.cert_monitor_target:
        monitor = CertificateMonitor(
            settings=settings,
            publisher=publisher,
            product=target["product"],
            monitor_project_id=target["monitor_project_id"],
            monitor_chat_target=target["monitor_chat_target"],
            monitor_target_list=target["monitor_target_list"],
        )
        job_id = f"cert_monitor_{target['product']}"
        scheduler.add_job(
            monitor.run,
            trigger=CronTrigger(hour=10, minute=0, timezone="Asia/Taipei"),
            id=job_id,
            name=f"Cert Monitor ({target['monitor_project_id']})",
            replace_existing=True,
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info("Starting message processing and scheduler in background...")
        use_case.run()
        scheduler.start()

        for job in scheduler.get_jobs():
            logger.info(
                "Registered scheduled job",
                job_id=job.id,
                name=job.name,
                next_run_time=str(job.next_run_time),
            )

        yield

        logger.info("Initiating graceful shutdown...")
        scheduler.shutdown(wait=False)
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

    @web_app.get("/jobs/status")
    def get_all_jobs_status():
        jobs_info = []
        for job in scheduler.get_jobs():
            jobs_info.append(
                {
                    "job_id": job.id,
                    "name": job.name,
                    "next_run_time": str(job.next_run_time),
                    "last_execution": job_history.get(job.id, {"status": "NEVER_RUN"}),
                }
            )
        return {
            "scheduler_running": scheduler.running,
            "jobs": jobs_info,
        }

    @web_app.post("/jobs/{job_id}/trigger")
    def trigger_job_now(job_id: str):
        job = scheduler.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
        job.modify(next_run_time=datetime.now(ZoneInfo("Asia/Taipei")))
        return {"status": "triggered", "job_id": job_id}

    logger.info("Application initialized successfully")
    return web_app


def main() -> None:
    web_app = create_app()
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(web_app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()