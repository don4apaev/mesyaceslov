import asyncio
from datetime import datetime, timezone, date
from logging import Logger

from application.publish_daily import PublishDailyPost
from infrastructure.sqlite_repo import DaysDBRepo


class SchedulerService:
    def __init__(self, publish: PublishDailyPost, days: DaysDBRepo,logger: Logger):
        self._publish = publish
        self._days = days
        self._logger = logger
        self._last_hour: int | None = None
        self._last_update_date: date | None = None

    async def run(self) -> None:
        self._logger.debug("Scheduler started")
        while True:
            now = datetime.now(timezone.utc)
            if now.hour != self._last_hour:
                self._last_hour = now.hour
                try:
                    await self._publish.execute(self._last_hour)
                except Exception as e:
                    self._logger.error(
                        f"Scheduler tick failed at {self._last_hour} UTC: {e}",
                        exc_info=True,
                    )
                if now.month == 12 and now.day == 31 and now.date() != self._last_update_date:
                    try:
                        await self._days.fill_daytable()
                        self._last_update_date = now.date()
                    except Exception as e:
                        self._logger.error(f"Calendar update failed: {e}", exc_info=True)

            await asyncio.sleep(60)
