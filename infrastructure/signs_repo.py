from datetime import date
from logging import Logger
from pathlib import Path

import aiofiles

from domain.ports import SignsRepo


class SignsFileRepo(SignsRepo):
    def __init__(self, files_path: Path, logger: Logger):
        self._files_path = files_path
        self._logger = logger

    async def get_for_date(self, day_date: date) -> str:
        slovo = ""
        path = self._files_path / str(day_date.month) / f"{day_date.day}.md"
        try:
            async with aiofiles.open(path, "r", encoding="utf-8") as sign:
                async for line in sign:
                    slovo += line
        except FileNotFoundError:
            self._logger.error(f"Can't find  Slovo for  {day_date.day}.{day_date.month}")
        except Exception:
            self._logger.exception(
                "Some exception while get Slovo for %s.%s",
                day_date.day, day_date.month
            )
        return slovo