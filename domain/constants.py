from enum import Enum


class PlatformType(Enum):
    VK = 0
    TG = 1


class Days(Enum):
    YESTERDAY = -1
    TODAY = 0
    TOMMOROW = 1
    ERROR = 2


CONTENT_CIVIL = "civil"
CONTENT_HOLY = "holy"
CONTENT_SIGN = "sign"
CONTENT_TYPES = (CONTENT_SIGN, CONTENT_HOLY, CONTENT_CIVIL)

DAY_TODAY = "tdy"
DAY_TOMORROW = "tmr"
DAY_TYPES = (DAY_TODAY, DAY_TOMORROW)