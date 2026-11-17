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
    GT = ['gcp-20211019-002', 'gcp-20211019-001', 'gcp-20211012-004', 'gcp-20211012-010', 'gcp-20211012-002',
          'gcp-20211012-008', 'gcp-20211012-003', 'gcp-20211012-009', 'gcp-20211012-001', 'gcp-20211012-007',
          'xc-casino-dev', 'xc-mid-dev', 'xc-casino-test', 'xc-mid-test', 'gcp-20250529-001', 'gcp-20250616-001',
          'gcp-20250616-002', 'gcp-20240131-001', 'gcp-20240131-006', 'gcp-20240131-004', 'gcp-20240131-002',
          'xc-casino-staging', 'xc-mid-staging', 'gcp-20250616-003', 'gcp-20210310-001', 'gcp-20201229-002',
          'gcp-20231031-001', 'gcp-20191018-01', 'gcp-20210504-002', 'gcp-20190723-01', 'gcp-20210504-001',
          'xc-casino-prod', 'xc-mid-prod', 'gcp-20250616-004']
    DW = ["gcp-20221207-004", "gcp-20221207-003", "gcp-20220831-001", "midori-bi-data-plat-it", "xc-data-platform-qa",
          "gcp-20240131-018", "gcp-20240131-019", "midori-bi-data-plat-staging", 'gcp-20221207-002', 'gcp-20220720-001',
          'ph-btg-bi', 'xc-data-platform-prod']
    DM = []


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
