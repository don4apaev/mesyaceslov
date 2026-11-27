from datetime import datetime, timedelta, timezone
from logging import Logger

from domain.models import Days, make_query_answer
from domain.ports import DaysRepo, SignsRepo
from domain.messages import Error

class AnswerQuery:
    def __init__(self, days: DaysRepo, signs: SignsRepo, logger: Logger):
        self._days = days
        self._signs = signs
        self._logger = logger

    async def execute(self, user: dict, day: Days) -> str:
        # Определяем дату пользователя
        date = datetime.now(timezone(timedelta(hours=user["timezone"]))).date()
        if day == Days.YESTERDAY:
            date = date - timedelta(days=1)
        elif day == Days.TOMMOROW:
            date = date + timedelta(days=1)
        # Получаем данные по дню
        if len(day_info := await self._days.get_day_values(date)) == 0:
            self._logger.error(f"Can't find day info for {date.day}.{date.month}")
            return Error
        name, work, fasting, _, crowning, holy = day_info
        # Получаем список поминаемых святых
        if len(saints_list := await self._days.get_saints(date)) == 0:
            self._logger.error(f"Can't find saits info for {date.day}.{date.month}")
        # Получаем приметы
        sign = await self._signs.get_for_date(date)

        try:
            return make_query_answer(
                query_date=date,
                day_name=name,
                work=work,
                fasting=fasting,
                crowning=crowning,
                holy=holy,
                saints=saints_list,
                sign=sign
                )
        except Exception as e:
            self._logger.error(
                f"Some exception while get Slovo for  {date.day}.{date.month}\n\t{e}",
                exc_info=True
                )
            return Error
        
 