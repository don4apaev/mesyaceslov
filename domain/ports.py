from datetime import date
from typing import Protocol, TypedDict


class MailingInfo(TypedDict):
    content_type: str
    day_type: str | None
    day_mark: str | None
    hour_utc: int | None


class UserRepo(Protocol):
    async def add_user(self, user_id: int, platform: int) -> bool: ...

    async def get_user_info(self, user_id: int, platform: int) -> dict | None: ...

    async def get_channel_info(self, platform: int) -> dict | None: ...

    async def get_user_mailings(self, user_id: int, platform: int) \
        -> dict[str, MailingInfo]: ...

    async def get_channel_mailings(self, platform: int) \
        -> dict[str, MailingInfo]: ...
    
    async def set_user_mailing(
        self, user_id: int, platform: int, mailing: bool
    ) -> bool: ...

    async def set_user_timezone(
        self, user_id: int, platform: int, timezone: int
    ) -> bool: ...

    async def set_channel_timezone(self, platform: int, timezone: int) -> bool: ...

    async def set_user_mailing_time(
        self, user_id: int, platform: int, content_type: str, day_type: str | None, hour_utc: int | None
    ) -> bool: ...

    async def set_channel_mailing_time(
        self, platform: int, content_type: str, day_type: str | None, hour_utc: int | None
    ) -> bool: ...

    async def get_mailing_users(
        self, platform: int, content_type: str, day_type: str, hour_utc: int
    ) -> tuple: ...

    async def get_users(self, platform: int) -> tuple: ...

    async def get_admins(self, platform: int) -> tuple: ...


class DaysRepo(Protocol):
    async def update_database(self) -> None: ...

    async def get_day_values(self, day_date: date) -> tuple: ...

    async def get_saints(self, day_date: date) -> tuple: ...

    async def get_civil(self, day_date: date) -> tuple: ...


class SignsRepo(Protocol):
    async def get_for_date(self, day_date: date) -> str: ...


class Notifier(Protocol):
    platform: int
    async def send_mailing(self, users: tuple[dict]) -> None: ...
    async def post_to_channel(self, text: str) -> None: ...
