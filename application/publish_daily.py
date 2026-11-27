#TODO
# оптимизировать получение текста рассылки

import asyncio
from datetime import datetime, timedelta, timezone
from logging import Logger

from domain.messages import Error
from domain.models import make_evening_post, make_morning_post
from domain.ports import DaysRepo, Notifier, SignsRepo, UserRepo


class PublishDailyPost:
    def __init__(
            self,
            users: UserRepo,
            days: DaysRepo,
            signs: SignsRepo,
            notifiers: dict[int, Notifier],
            logger: Logger
        ):
        self._users = users
        self._days = days
        self._signs = signs
        self._notifiers = notifiers
        self._logger = logger

    async def execute(self, cur_hour_utc: int):
        for platform, notifier in self._notifiers.items():
            # Рассылка на сегодня
            users = await self._users.get_today_mailing_users(platform, cur_hour_utc)
            await self._fill_texts(users, self._make_morning)
            await asyncio.gather(notifier.send_mailing(users))

            # Рассылка на завтра
            users = await self._users.get_tomorrow_mailing_users(platform, cur_hour_utc)
            await self._fill_texts(users, self._make_evening)
            await asyncio.gather(notifier.send_mailing(users))

            # Публикация на стену или в канал
            channel = await self._users.get_channel_info(platform)
            if channel and cur_hour_utc == channel["today"]:
                await self._make_morning(channel, True)
                await asyncio.gather(notifier.post_to_channel(channel["text"]))
            if channel and cur_hour_utc == channel["tomorrow"]:
                await self._make_evening(channel, True)
                await asyncio.gather(notifier.post_to_channel(channel["text"]))
    
    async def _fill_texts(self, users: tuple[dict], make_func) -> None:
        # Группируем пользователей по часовым поясам
        by_tz: dict[int, list[dict]] = {}
        for user in users:
            by_tz.setdefault(user["timezone"], []).append(user)\

        for group in by_tz.values():
            # Собираем текст для группы
            await make_func(group[0])
            text = group[0]["text"]
            for user in group:
                user["text"] = text

    async def _make_morning(self, user: dict, is_channel: bool=False) -> None:
        date = datetime.now(timezone(timedelta(hours=user["timezone"]))).date()
        # Получаем данные по дню
        if len(day_info := await self._days.get_day_values(date)) == 0:
            self._logger.error(f"Can't find day info for {date.day}.{date.month}")
            if not is_channel:
                user["text"] = Error
            return
        _, _, fasting, f_type, _, holy = day_info
        # Получаем список поминаемых святых
        if len(saints_list := await self._days.get_saints(date)) == 0:
            self._logger.error(f"Can't find saits info for {date.day}.{date.month}")
        try:
            user["text"] = make_morning_post(post_date=date,
                                holy=holy,
                                fasting=fasting,
                                f_type=f_type,
                                saints=saints_list)
        except Exception:
            self._logger.exception(
                "Some exception while get Slovo for %s.%s",
                date.day, date.month
            )
            if not is_channel:
                user["text"] = Error

    async def _make_evening(self, user: dict, is_channel: bool=False) -> None:
        date = datetime.now(timezone(timedelta(hours=user["timezone"]))).date() + timedelta(days=1)
        # Получаем данные по дню
        if len(day_info := await self._days.get_day_values(date)) == 0:
            self._logger.error(f"Can't find day info for {date.day}.{date.month}")
            if not is_channel:
                user["text"] = Error
            return
        name, work, fasting, _, crowning, holy = day_info
        # Получаем приметы
        sign = await self._signs.get_for_date(date)
        try:
            user["text"] = make_evening_post(post_date=date,
                                day_name=name,
                                work=work,
                                fasting=fasting,
                                crowning=crowning,
                                holy=holy,
                                sign=sign)
        except Exception:
            self._logger.exception(
                "Some exception while get Slovo for %s.%s",
                date.day, date.month
            )
            if not is_channel:
                user["text"] = Error
