from datetime import datetime, timedelta, timezone
from logging import Logger

import domain.constants as CONST
from domain.messages import Error
from domain.models import make_query_answer
from domain.ports import DaysRepo, SignsRepo


class AnswerQuery:
    def __init__(self, days: DaysRepo, signs: SignsRepo, logger: Logger):
        self._days = days
        self._signs = signs
        self._logger = logger

    async def execute(self, user: dict, day: CONST.Days) -> str:
        # Определяем дату пользователя
        date = datetime.now(timezone(timedelta(hours=user["timezone"]))).date()
        if day == CONST.Days.YESTERDAY:
            date = date - timedelta(days=1)
        elif day == CONST.Days.TOMMOROW:
            date = date + timedelta(days=1)
        # Получаем данные по дню
        if len(day_info := await self._days.get_day_values(date)) == 0:
            self._logger.error(f"Can't find day info for {date.day}.{date.month}")
            return Error
        name, work, fasting, _, crowning, holy = day_info
        # Получаем список поминаемых святых
        if len(saints_list := await self._days.get_saints(date)) == 0:
            self._logger.error(f"Can't find saits info for {date.day}.{date.month}")
        # Получаем список гражданских праздников
        civils_list = await self._days.get_civil(date)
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
                civils=civils_list,
                sign=sign,
            )
        except Exception:
            self._logger.exception(
                "Some exception while get Slovo for  %s.%s",
                date.day, date.month
            )
            return Error
        
 