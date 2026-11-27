import asyncio
from datetime import datetime, timezone
from logging import Logger

from application.publish_daily import PublishDailyPost


class SchedulerService:
    def __init__(self, publish: PublishDailyPost, logger: Logger):
        self._publish = publish
        self._logger = logger
        self._last_hour: int | None = None

    async def run(self) -> None:
        self._logger.debug("Scheduler started")
        while True:
            cur_hour = datetime.now(timezone.utc).hour
            if cur_hour != self._last_hour:
                self._last_hour = cur_hour
                try:
                    await self._publish.execute(cur_hour)
                except Exception as e:
                    self._logger.error(
                        f"Scheduler tick failed at {cur_hour} UTC: {e}",
                        exc_info=True,
                    )
            await asyncio.sleep(1)
