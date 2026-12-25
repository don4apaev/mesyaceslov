import asyncio
import json
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from logging import Logger
from pathlib import Path

import aiohttp
import aiosqlite

from domain.calendar import (
    get_crowning,
    get_fasting,
    get_fasting_type,
    gregorian_to_julian,
)
from domain.errors import DateDBError, UpdateError
from domain.ports import DaysRepo, UserRepo
from domain.transitive import update_transitive_dates

CHANNEL_DB_ID = 0

class SQLiteRepo:
    def __init__(self, db_name: Path, logger: Logger):
        self.lock = asyncio.Lock()
        self.db_name = db_name
        self._logger = logger

    async def __aenter__(self):
        self.db = await aiosqlite.connect(self.db_name)
        await self.db.execute("PRAGMA foreign_keys = ON")
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        await self.db.close()


class UserDBRepo(SQLiteRepo, UserRepo):
    async def add_user(self, user_id: int, platform: int) -> bool:
        async with self.lock:
            sql_req = "SELECT * FROM users WHERE id=? AND platform=?"
            cursor = await self.db.execute(sql_req, (user_id, platform))
            user = await cursor.fetchone()
            if user:
                self._logger.debug(
                    f"Try to add already existin user {user_id} in {platform}"
                )
                return False
            sql_req = (
                "INSERT INTO users (id, platform, admin, timezone) "
                "VALUES (?, ?, ?, ?)"
            )
            cursor = await self.db.execute(
                sql_req, (user_id, platform, False, 3,)
            )
            await self.db.commit()
            self._logger.debug(f"New user {user_id} in {platform} addded to DB")
            return True

    async def get_user_info(self, user_id: int, platform: int) -> dict | None:
        async with self.lock:
            keys = ("id", "admin", "timezone", "mailing")
            sql_req = f"SELECT {','.join(keys)} FROM users WHERE id=? AND platform=?"
            async with self.db.execute(sql_req, (user_id, platform)) as cursor:
                user = await cursor.fetchone()
                if not user:
                    return None
                return dict(zip(keys, user))

    async def get_channel_info(self, platform: int) -> dict | None:
        return await self.get_user_info(CHANNEL_DB_ID, platform)

    async def get_user_mailings(self, user_id: int, platform: int) -> dict:
        async with self.lock:
            sql_req = (
                "SELECT CT.mark, CT.name, DT.mark, DT.name, M.hour_utc "
                "FROM content_type_meaning AS CT "
                "LEFT JOIN mailings AS M ON M.content_type = CT.id AND M.id = ? AND M.platform = ? "
                "LEFT JOIN day_type_meaning AS DT ON DT.id = M.day_type"
            )
            async with self.db.execute(sql_req, (user_id, platform)) as cursor:
                mailings = await cursor.fetchall()
                return {cm: {"content_type": ct, "day_type": dt, "day_mark": dm, "hour_utc": h} 
                        for cm, ct, dm, dt, h in mailings}

    async def get_channel_mailings(self, platform: int) -> dict:
        return await self.get_user_mailings(CHANNEL_DB_ID, platform)

    async def _set_user_field(
        self, user_id: int, platform: int, field_name: str, field_value: bool | int
    ) -> bool:
        async with self.lock:
            sql_req = "SELECT * FROM users WHERE id=? AND platform=?"
            cursor = await self.db.execute(sql_req, (user_id, platform))
            user = await cursor.fetchone()
            if not user:
                self._logger.error(f"No user {user_id} in {platform} in DB")
                return False
            sql_req = f"UPDATE users SET {field_name} = ? WHERE id=? AND platform=?"
            await self.db.execute(sql_req, (field_value, user_id, platform))
            await self.db.commit()
            self._logger.debug(
                f"Update user {user_id} in {platform} {field_name} to {field_value}"
            )
            return True

    async def set_user_mailing(
        self, user_id: int, platform: int, mailing: bool
    ) -> bool:
        return await self._set_user_field(user_id, platform, "mailing", mailing)

    async def set_user_timezone(
        self, user_id: int, platform: int, timezone: int
    ) -> bool:
        return await self._set_user_field(user_id, platform, "timezone", timezone)

    async def set_channel_timezone(self, platform: int, timezone: int) -> bool:
        return await self.set_user_timezone(CHANNEL_DB_ID, platform, timezone)

    async def set_user_mailing_time(
        self, user_id: int, platform: int, content_type: str, day_type: str | None, hour_utc: int | None
    ) -> bool:
        async with self.lock:
            sql_req = "SELECT id FROM content_type_meaning WHERE mark=?"
            cursor = await self.db.execute(sql_req, (content_type,))
            content = await cursor.fetchone()
            if content is None:
                return False
            content = content[0]
            day = None
            if day_type is not None:
                sql_req = "SELECT id FROM day_type_meaning WHERE mark=?"
                cursor = await self.db.execute(sql_req, (day_type,))
                day = await cursor.fetchone()
                if day is None:
                    return False
                day = day[0]
            sql_req = (
                "INSERT OR REPLACE INTO  mailings (id, platform, content_type, day_type, hour_utc) " \
                "VALUES (?, ?, ?, ?, ?)"
            )
            await self.db.execute(sql_req, (user_id, platform, content, day, hour_utc))
            await self.db.commit()
            self._logger.debug(
                f"Update mailings for {user_id} in {platform}: content {content_type}({content}) " \
                f"to {day_type}({day}) at {hour_utc}"
            )
            return True

    async def set_channel_mailing_time(
        self, platform: int, content_type: str, day_type: str | None, hour_utc: int | None
    ) -> bool:
        return await self.set_user_mailing_time(CHANNEL_DB_ID, platform, content_type, day_type, hour_utc)

    async def get_mailing_users(
            self, platform: int, content_type: str, day_type: str, hour_utc: int
            ) -> tuple:
        async with self.lock:
            sql_req = (
                "SELECT U.id, U.timezone FROM users AS U "
                "JOIN mailings AS M ON M.id = U.id AND M.platform = U.platform "
                "JOIN content_type_meaning AS CT ON CT.id = M.content_type "
                "JOIN day_type_meaning AS DT ON DT.id = M.day_type "
                "WHERE U.mailing=1 AND U.platform=? AND CT.mark=? AND DT.mark=? AND "
                "M.hour_utc=? AND U.id != ?"
            )
            async with self.db.execute(sql_req, (platform, content_type, day_type,
                                                 hour_utc, CHANNEL_DB_ID)) as cursor:
                users = await cursor.fetchall()
                return tuple({"id": user[0], "timezone": user[1]} for user in users)

    async def get_users(self, platform: int) -> tuple:
        async with self.lock:
            sql_req = "SELECT id, mailing, timezone FROM users WHERE platform=?"
            async with self.db.execute(sql_req, (platform,)) as cursor:
                users = await cursor.fetchall()
                if len(users) == 0:
                    return ()
                return tuple(
                    {"id": user[0], "mailing": user[1], "timezone": user[2]}
                    for user in users)

    async def get_admins(self, platform: int) -> tuple:
        async with self.lock:
            sql_req = "SELECT id FROM users WHERE platform=? AND admin=1"
            async with self.db.execute(sql_req, (platform,)) as cursor:
                admins = await cursor.fetchall()
                if len(admins) == 0:
                    return ()
                return tuple(admin[0] for admin in admins)


class DaysDBRepo(SQLiteRepo, DaysRepo):
    def __init__(self, db_name: Path, logger: Logger):
        super().__init__(db_name=db_name, logger=logger)
        self._limit = 5
        self._days_cache: dict[date, tuple]  = {}
        self._saints_cache: dict[date, tuple]  = {}
        self._civil_cache: dict[date, tuple]  = {}
        
    async def __aenter__(self):
        await SQLiteRepo.__aenter__(self)
        sql_req = "SELECT gregorian FROM current_year"
        async with self.db.execute(sql_req) as cursor:
            self._table_year = (await cursor.fetchone())[0]

    async def update_database(self) -> None:
        """
        Обновить данные в days
        """
        cur_year = self._table_year + 1
        try:
            # Скачать и распаковать производственный календарь
            self._logger.debug(f"Download calendar for {cur_year}")
            holydays = await get_work_calendar(cur_year)
            self._logger.debug(f"Get days: {holydays}")

            # Обновить год в таблице
            sql_req = (
                "INSERT OR REPLACE INTO current_year (id, gregorian) VALUES (1, ?)"
            )
            await self.db.execute(sql_req, (cur_year,))

            # Перенести декабрь текущего года в пердыдущий
            sql_req = (
                "SELECT g_day, work_id, fasting_id, fasting_type_id, crowning_id, j_month, j_day "
                "FROM days WHERE g_month=12"
            )
            async with self.db.execute(sql_req) as cursor:
                old_days = await cursor.fetchall()
            sql_req = (
                "INSERT OR REPLACE INTO days "
                "(g_month, g_day, work_id, fasting_id, "
                "fasting_type_id, crowning_id, j_month, j_day) "
                "VALUES (-1, ?, ?, ?, ?, ?, ?, ?)"
            )
            cursor = await self.db.executemany(sql_req, old_days)
            year_days = fill_days_info(cur_year, holydays)
            # Заполнить даты в календаре на год
            sql_req = (
                "UPDATE days SET (work_id, fasting_id, fasting_type_id, crowning_id, j_month, j_day) = "
                "(?, ?, ?, ?, ?, ?) WHERE g_month=? AND g_day=?"
            )
            cursor = await self.db.executemany(sql_req, year_days)

            # Обновить даты переходящих праздников
            await update_transitive_events(self.db, cur_year)

            await self.db.commit()
            self._table_year = cur_year
        except Exception:
            await self.db.rollback()
            self._logger.exception(
                "Some exception while updatiing days"
            )
            return
        else:
            self._logger.info("days updated")

    async def get_day_values(self, day_date: date) -> tuple:
        if day_date in self._days_cache:
            return self._days_cache[day_date]
        try:
            sql_req = (
                "SELECT D.name, W.name, F.name, T.name, C.name, "
                "(SELECT E.title FROM ortodox_events AS E "
                "WHERE E.j_month = D.j_month AND E.j_day = D.j_day "
                "AND E.sign = 1 LIMIT 1) AS holy "
                "FROM days AS D "
                "JOIN work_meaning AS W ON W.id=D.work_id "
                "JOIN fasting_meaning AS F ON F.id=D.fasting_id "
                "JOIN fasting_type AS T ON T.id=D.fasting_type_id "
                "JOIN crowning_meaning AS C ON C.id=D.crowning_id "
                "WHERE D.g_month=? AND D.g_day=?"
            )
            async with self.db.execute(
                sql_req, (self._month_conversion(day_date), day_date.day)
            ) as cursor:
                day = tuple(await cursor.fetchone())
                self._cache(day_date, day=day)
                return day
        except Exception:
            self._logger.exception(
                "Some exception while get %s info from days",
                day_date
            )
            return ()

    async def get_saints(self, day_date: date) -> tuple:
        j_day_date = gregorian_to_julian(day_date)
        if day_date in self._saints_cache:
            return self._saints_cache[day_date]
        try:
            sql_req = "SELECT title, sign FROM ortodox_events WHERE j_month=? AND j_day=?"
            async with self.db.execute(
                sql_req, (j_day_date.month, j_day_date.day)
            ) as cursor:
                saints = tuple(tuple(saint) for saint in (await cursor.fetchall()))
                self._cache(day_date, saints=saints)
                return saints
        except Exception:
            self._logger.exception(
                "Some exception while get %s info from ortodox_events",
                day_date
            )
            return ()

    async def get_civil(self, day_date: date) -> tuple:
            if day_date in self._civil_cache:
                return self._civil_cache[day_date]
            try:
                sql_req = (
                    "SELECT T.name, C.name FROM civil_events AS C "
                    "LEFT JOIN civil_type_meaning AS T ON T.id=C.civil_type_id "
                    "WHERE C.g_month=? AND C.g_day=?"
                )
                async with self.db.execute(
                    sql_req, (self._month_conversion(day_date), day_date.day)
                ) as cursor:
                    civil = tuple(tuple(event) for event in (await cursor.fetchall()))
                    self._cache(day_date, civil=civil)
                    return civil
            except Exception:
                self._logger.exception(
                    "Some exception while get %s info from civil_events",
                    day_date
                )
                return ()

    def _month_conversion(self, day_date: date) -> int:
        if day_date.year != self._table_year:
            if day_date.month == 12:
                return -1
            else:
                raise DateDBError("Date from past year")
        else:
            return day_date.month
        
    def _cache(
            self, day_date: date, day: tuple = (), saints: tuple = (), civil: tuple = ()
            ) -> None:
        if day:
            cache = self._days_cache
            data = day
        elif saints:
            cache = self._saints_cache
            data = saints
        elif civil:
            cache = self._civil_cache
            data = civil
        else:
            return
        while len(cache) >= self._limit:
            keys = sorted(cache.keys())
            if day_date > keys[0]:
                cache.pop(keys[0])
        cache[day_date] = data


async def update_transitive_events(db: aiosqlite.Connection, year: int) -> None:
    # Обновить переходящие церковные праздники
    cursor = await db.execute(
        "SELECT E.id, R.name, E.rule_params FROM ortodox_events E "
        "JOIN transition_rules R ON R.id = E.rule_id "
        "WHERE E.rule_id IS NOT NULL"
    )
    rows = await cursor.fetchall()
    events = [
        {"id": eid, "rule_name": rname, "params": json.loads(rparams)}
        for eid, rname, rparams in rows
    ]
    updates = update_transitive_dates(year, events, True)
    await db.executemany(
        "UPDATE ortodox_events SET j_month = ?, j_day = ? WHERE id = ?",
        [(jd.month, jd.day, eid) for eid, jd in updates],
    )
    # Обновить переходящие гражданские праздники
    cursor = await db.execute(
        "SELECT E.id, R.name, E.rule_params FROM civil_events E "
        "JOIN transition_rules R ON R.id = E.rule_id "
        "WHERE E.rule_id IS NOT NULL"
    )
    rows = await cursor.fetchall()
    events = []
    for eid, rname, rparams in rows:
        events.append({"id": eid, "rule_name": rname, "params": json.loads(rparams)})
    # events = [
    #     {"id": eid, "rule_name": rname, "params": json.loads(rparams)}
    #     for eid, rname, rparams in rows
    # ]
    updates = update_transitive_dates(year, events, False)
    await db.executemany(
        "UPDATE civil_events SET g_month = ?, g_day = ? WHERE id = ?",
        [(gd.month, gd.day, eid) for eid, gd in updates],
    )
    await db.commit()


async def get_work_calendar(year: int) -> dict:
    holydays = {}
    url = f"https://xmlcalendar.ru/data/ru/{year}/calendar.xml"
    for attempt in range(3):
        try:
            timeout = aiohttp.ClientTimeout(total=30, sock_connect=10)
            async with aiohttp.ClientSession(timeout=timeout) as session, session.get(url) as response:
                calendar = (await response.read()).decode()
            break
        except (aiohttp.ClientError, asyncio.TimeoutError):
            await asyncio.sleep(5)

    root = ET.fromstring(calendar)
    xmldays = root.find("days")
    if xmldays is None:
        raise UpdateError("No days in XML calendar")
    for day in xmldays:
        # В XML теги <days>:
        #     d - дата в формате ММ.ДД.
        #     t - тип записи: см. work_meaning
        #     h - ссылкой на идентификатор праздника из <holidays>.
        #     f - дата с которой был перенесен выходной день в формате ММ.ДД
        d_attr = day.get("d")
        t_attr = day.get("t")
        if d_attr is None or t_attr is None:
            continue
        xml_date = d_attr.split(".")
        holydays[int(xml_date[0]) * 100 + int(xml_date[1])] = int(t_attr)
    # {month*100+day: int_type}
    return holydays


def fill_days_info(year: int, holydays: dict) -> list[tuple[int, int, int, int, int, int, int, int]]:
    days_info = []
    iter_date = date(year=year, month=1, day=1)
    while iter_date.year == year:
        if not (work_id := holydays.get(iter_date.month * 100 + iter_date.day)):
            work_id = 3 if iter_date.isoweekday() < 6 else 1
        fasting_id = get_fasting(iter_date)
        fasting_type_id = get_fasting_type(iter_date)
        crowning_id = get_crowning(iter_date)
        j_date = gregorian_to_julian(iter_date)
        days_info.append((
            work_id, fasting_id, fasting_type_id, crowning_id,
            j_date.month, j_date.day, iter_date.month, iter_date.day
        ))
        iter_date += timedelta(days=1)
    return days_info