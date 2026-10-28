import structlog
from google.cloud import pubsub_v1
from google.cloud.pubsub_v1 import PublisherClient

logger = structlog.get_logger()


class PubSubPublisher:
    def __init__(self, project_id: str):
        self.project_id = project_id
        self.publisher: PublisherClient = pubsub_v1.PublisherClient()

    def publish_message(self, topic_id: str, data: bytes) -> str:
        topic_path = self.publisher.topic_path(self.project_id, topic_id)
        future = self.publisher.publish(topic_path, data)
        message_id = future.result()

        logger.info(
            "Published message to Pub/Sub",
            topic_id=topic_id,
            message_id=message_id,
        )
        return message_id
