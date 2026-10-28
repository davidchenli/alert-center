from enum import StrEnum


class Environment(StrEnum):
    TEST = "test"
    STAGING = "staging"
    PROD = "prod"

class Department(StrEnum):
    SRE = "sre-sysb"
    DW = 'sr-dw'
    OP = 'it-op'
    GT_VS = "gt-vs"
    GT_MT = "gt-mt"
    GM = 'gm'


class DataType(StrEnum):
    Log = "log"
    Incident = "incident"


class LogLevel(StrEnum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    NOTICE = "NOTICE"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"
    ALERT = "ALERT"
    EMERGENCY = "EMERGENCY"


class IncidentState(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class NotificationTarget(StrEnum):
    TELEGRAM = "telegram"
    JSM = "jsm"
    GOOGLE_CHAT = "google_chat"


class NotificationPriority(StrEnum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class NotificationStatus(StrEnum):
    SENT = "sent"
    PROCESSED = "processed"
    SKIPPED_BELOW_THRESHOLD = "skipped_below_threshold"
    SKIPPED_SNOOZED = "skipped_snoozed"
    SKIPPED_UNHANDLED = "skipped_unhandled"
    SKIPPED_NO_TARGET = "skipped_no_target"


class ResponderTag(StrEnum):
    SRE = "team:SRE-SYSB"
    DW = "team:SR-DW"
    GT_VS = "team:GT-VS"
    GT_MT = "team:GT-MT"
    OP = "Op_FirstRes"
    GM = "GM_FirstRes"



class RuleName(StrEnum):
    WAGERS_AMOUNT_ERROR = "wagers-amount-error"
    GKE_LOST_CONNECTION = "GKE lost connection"
    GKE_CONTAINER_RESTART = "gke_container_restart"
    PUBSUB_DELAY = "pubsub-delay"
    AI_TAG_JOB_ERROR = "ai-tag-job-error"
    BIGQUERY_RESOURCE = "bigquery_resource"
    DBT_FAILURE = "DBT Table Merge 失敗監控"
    GCE_INSTANCE = "gce_instance"
