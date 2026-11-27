import aiofiles
from datetime import date
from logging import Logger

from domain.ports import SignsRepo

class SignsFileRepo(SignsRepo):
    def __init__(self, files_path: str, logger: Logger):
        self._files_path = files_path
        self._logger = logger

    async def get_for_date(self, day_date: date) -> str:
        slovo = ""
        try:
            async with aiofiles.open(f"{self._files_path}/{day_date.month}/{day_date.day}.md", "r") as sign:
                async for line in sign:
                    slovo += line
        except FileNotFoundError:
            self._logger.error(f"Can't find  Slovo for  {day_date.day}.{day_date.month}")
        except Exception as e:
            self._logger.error(
                f"Some exception while get Slovo for  {day_date.day}.{day_date.month}\n\t{e}",
                exc_info=True
            )
        return ""