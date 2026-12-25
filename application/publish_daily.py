import asyncio
from datetime import datetime, timedelta, timezone
from logging import Logger

import domain.constants as CONST
from domain.messages import Error
from domain.models import make_civil_post, make_saints_post, make_sign_post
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
            # Рассылка пользователям
            for content_type in CONST.CONTENT_TYPES:
                for day_type in CONST.DAY_TYPES:
                    users = await self._users.get_mailing_users(
                        platform, content_type, day_type, cur_hour_utc
                    )
                    await self._fill_texts(users, content_type, day_type)
                    await asyncio.gather(notifier.send_mailing(users))

            # Публикация на стену или в канал
            channel = await self._users.get_channel_info(platform)
            print(channel)
            if channel:
                mailing = await self._users.get_channel_mailings(platform)
                print(mailing)
                for content_type in mailing:
                    if mailing[content_type]["hour_utc"] == cur_hour_utc:
                        await self._make_mail(
                            channel,
                            content_type,
                            mailing[content_type]["day_mark"],
                            True
                        )
                        await asyncio.gather(notifier.post_to_channel(channel.get("text", "")))
    
    async def _fill_texts(self, users: tuple[dict], content_type: str, day_type: str) -> None:
        # Группируем пользователей по часовым поясам
        by_tz: dict[int, list[dict]] = {}
        for user in users:
            by_tz.setdefault(user["timezone"], []).append(user)
        for group in by_tz.values():
            # Собираем текст для группы
            await self._make_mail(group[0], content_type, day_type)
            text = group[0]["text"]
            for user in group:
                user["text"] = text

    async def _make_mail(
            self,
            user: dict,
            content_type: str,
            day_type: str | None,
            is_channel: bool=False
        ) -> None:
        date = datetime.now(timezone(timedelta(hours=user["timezone"]))).date()
        if day_type == CONST.DAY_TOMORROW:
            date = date + timedelta(days=1)
            day = CONST.Days.TOMMOROW
        else:
            day = CONST.Days.TODAY
        # Получаем данные по дню
        if len(day_info := await self._days.get_day_values(date)) == 0:
            self._logger.error(f"Can't find day info for {date.day}.{date.month}")
            if not is_channel:
                user["text"] = Error
            return
        name, work, fasting, f_type, crowning, holy = day_info
        # Получаем список поминаемых святых
        if len(saints_list := await self._days.get_saints(date)) == 0:
            self._logger.error(f"Can't find saits info for {date.day}.{date.month}")
        # Получаем список гражданских праздников
        civils_list = await self._days.get_civil(date)
        # Получаем приметы
        sign = await self._signs.get_for_date(date)
        try:
            if content_type == CONST.CONTENT_HOLY:
                user["text"] = make_saints_post(
                    day_type=day, 
                    post_date=date,
                    holy=holy,
                    crowning=crowning,
                    fasting=fasting,
                    f_type=f_type,
                    saints=saints_list,
                )
            elif content_type == CONST.CONTENT_SIGN:
                user["text"] = make_sign_post(
                    day_type=day, 
                    day_name=name,
                    holy=holy,
                    sign=sign,
                )
            elif content_type == CONST.CONTENT_CIVIL:
                user["text"] = make_civil_post(
                    day_type=day, 
                    post_date=date,
                    work=work,
                    civils=civils_list,
                )
            else:
                if not is_channel:
                    user["text"] = Error
        except Exception:
            self._logger.exception(
                "Some exception while get Slovo for %s.%s",
                date.day, date.month
            )
            if not is_channel:
                user["text"] = Error