from enum import StrEnum, Enum


class Environment(StrEnum):
    TEST = "test"
    STAGING = "staging"
    PROD = "prod"


class Department(StrEnum):
    SRE = "sre-sysb"
    OP = 'it-op'


class DataType(StrEnum):
    Log = "log"
    Incident = "incident"
    Api = "api"


class LogLevel(StrEnum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    NOTICE = "NOTICE"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"
    ALERT = "ALERT"
    EMERGENCY = "EMERGENCY"


class NotificationTarget(StrEnum):
    TELEGRAM = "telegram"
    JSM = "jsm"
    GOOGLE_CHAT = "google_chat"


class NotificationPriority(StrEnum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class ResponderTag(StrEnum):
    SRE = "team:SRE-SYSB"
    OP = "Op_FirstRes"


class VTeamProject(Enum):
    GT = {
        "rd2-bb-lottery-dev": "gcp-20211019-002",
        "rd2-bb-lottery-test": "gcp-20211019-001",
        "fxdx-casino-dev": "gcp-20211012-004",
        "kernel-casino-dev": "gcp-20211012-010",
        "fxdx-casino-test": "gcp-20211012-002",
        "kernel-casino-test": "gcp-20211012-008",
        "fxdx-live-dev": "gcp-20211012-003",
        "kernel-live-dev": "gcp-20211012-009",
        "fxdx-live-test": "gcp-20211012-001",
        "kernel-live-test": "gcp-20211012-007",
        "xc-casino-dev": "xc-casino-dev",
        "xc-mid-dev": "xc-mid-dev",
        "xc-casino-test": "xc-casino-test",
        "xc-mid-test": "xc-mid-test",
        "bbgp-gt-dev": "gcp-20250529-001",
        "gt-platform-dev": "gcp-20250616-001",
        "gt-platform-test": "gcp-20250616-002",
        "lottery-staging": "gcp-20240131-001",
        "game7-staging": "gcp-20240131-006",
        "casino-staging": "gcp-20240131-004",
        "live-staging": "gcp-20240131-002",
        "xc-casino-staging": "xc-casino-staging",
        "xc-mid-staging": "xc-mid-staging",
        "gt-platform-staging": "gcp-20250616-003",
        "rd2-bb-lottery-prod": "gcp-20210310-001",
        "game": "gcp-20201229-002",
        "demo-casino-prod": "gcp-20231031-001",
        "fxdx-casino-prod": "gcp-20191018-01",
        "kernel-casino-prod": "gcp-20210504-002",
        "fxdx-live-prod": "gcp-20190723-01",
        "kernel-live-prod": "gcp-20210504-001",
        #    "live-center" : "gcp-20230223-001",
        "xc-casino-prod": "xc-casino-prod",
        "xc-mid-prod": "xc-mid-prod",
        "gt-platform-prod": "gcp-20250616-004"
    }
    DW = {
        "bbin-data-platform-dev": "gcp-20221207-004",
        "bbin-data-platform-qa": "gcp-20221207-003",
        "bbgp-data-platform-qa": "gcp-20220831-001",
        "midori-bi-data-plat-it": "midori-bi-data-plat-it",
        "xc-data-platform-qa": "xc-data-platform-qa",
        "bbin-data-platform-staging": "gcp-20240131-018",
        "bbgp-data-platform-staging": "gcp-20240131-019",
        "midori-bi-data-plat-staging": "midori-bi-data-plat-staging",
        "bbin-data-platform-prod": "gcp-20221207-002",
        "bbgp-data-platform-prod": "gcp-20220720-001",
        "midori-bi-data-plat-prod": "ph-btg-bi",
        "xc-data-platform-prod": "xc-data-platform-prod"
    }

    DM = {
        "bi-cdp-dev-qa": "gcp-20230911-001",
        #    "bi-cdp-dev-rd" : "gcp-20221216-001",
        "xc-bi-cdp-dev-qa": "xc-bi-cdp-dev-qa",
        "bi-engineering-qa": "gcp-20220425-017",
        "bi-engineering-dev": "gcp-20220425-016",
        "bi-cdp-staging": "gcp-20240131-014",
        "midori-bi-cdp-staging": "midori-bi-cdp-staging",
        #    "xc-bi-cdp-staging" : "xc-bi-cdp-staging",
        "bi-engineering-staging": "gcp-20240131-020",
        "midori-bi-api-staging": "midori-bi-api-staging",
        "midori-bi-etl-staging": "midori-bi-etl-staging",
        "bi-cdp-prod": "gcp-20190903-01",
        "midori-bi-cdp-prod": "midori-bi-cdp-prod",
        "xc-bi-cdp-prod": "xc-bi-cdp-prod",
        "bi-api-prod": "gcp-20231130-001",
        "bi-engineering-prod": "gcp-20220425-018",
        "midori-bi-api-prod": "midori-bi-api",
        "midori-bi-etl-prod": "midori-bi-etl"}


class VTeamTag(StrEnum):
    GT = "GT"
    DW = 'SR-DW'
    DM = 'SR-DM'


class WebHookURL(StrEnum):
    SRE_PROD = "https://chat.googleapis.com/v1/spaces/AAQAeCoNc_M/messages?key=AIzaSyDdI0hCZtE6vySjMm-WEfRq3CPzqKqqsHI&token=ltHx4-pUwm05XmS_EhygzUk7L2YBpTHTG6JeBMTVBIA"
    SRE_TEST = "https://chat.googleapis.com/v1/spaces/AAQASEHb77Q/messages?key=AIzaSyDdI0hCZtE6vySjMm-WEfRq3CPzqKqqsHI&token=SQ-sflNaFisLnzx3VqsvnzD_ZVaX4691V0HSykEa98Y"
    SRE_SR = "https://chat.googleapis.com/v1/spaces/AAQAzuTXw2s/messages?key=AIzaSyDdI0hCZtE6vySjMm-WEfRq3CPzqKqqsHI&token=cBYrfv3Ib5d3Nf3cb-51yaIIZ4TghbzGHih0qhu36Zk"


class WebHook(StrEnum):
    SRE_PROD = "sre-prod"
    SRE_TEST = "sre-test"
    SRE_SR = "sre-sr"


