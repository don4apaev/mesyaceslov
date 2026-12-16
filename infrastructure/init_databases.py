import json
from datetime import date
from logging import Logger
from pathlib import Path

import aiofiles
import aiosqlite

from infrastructure.sqlite_repo import (
    fill_days_info,
    get_work_calendar,
    update_transitive_events,
)

MS_SEED_FILES = (
    "ms_data_base.sql",
    "guide.sql",
    "transition_rules.sql",
    "ort_great_events.sql",
    "ort_trans_events.sql",
    "ort_stat_events.sql",
    "civil_trans_events.sql",
    "civil_stat_events.sql",
)

MS_DAYS_JSON = "days.json"

USERS_SEED_FILE = "users_data_base.sql"


async def init_users_db(db_path: Path, seed_dir: Path, logger: Logger, channels_list: list[int] | None=None) -> None:
    async with aiosqlite.connect(db_path) as db:
        cursor = await db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='users'"
        )
        if await cursor.fetchone() is None:
            logger.info("Don't find Users DB at %s creating it.", db_path)
            sql = (seed_dir / USERS_SEED_FILE).read_text(encoding="utf-8")
            await db.executescript(sql)
            await db.commit()
        if channels_list:
            sql_channels_values: list[tuple[int, int, bool, None, int, None, None]] = []
            sql_req = "SELECT type FROM users WHERE id=0"
            cursor = await db.execute(sql_req)
            channels_type = await cursor.fetchall()
            channels_type = [c[0] for c in channels_type]
            for channel_platform in channels_list:
                if channel_platform in channels_type:
                    continue
                sql_channels_values.append((0, channel_platform, False, None, 3, None, None))
            sql_req = (
                            "INSERT INTO users (id, type, admin, mailing, timezone, today, tomorrow) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?)"
                        )
            await db.executemany(sql_req, sql_channels_values)
            await db.commit()


async def init_mesyaceslov_db(db_path: Path, seed_dir: Path, logger: Logger) -> None:
    async with aiosqlite.connect(db_path) as db:
        # check if initialized
        await db.execute("PRAGMA foreign_keys = ON")
        cursor = await db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='ortodox_events'"
        )
        if await cursor.fetchone() is not None:
            cursor = await db.execute("SELECT COUNT(*) FROM ortodox_events")
            if (count := await cursor.fetchone()) and count[0] > 0:
                return

        logger.info("Don't find Mesyaceslov DB at %s creating it.", db_path)
        # initialize if not
        for name in MS_SEED_FILES:
            sql = (seed_dir / name).read_text(encoding="utf-8")
            await db.executescript(sql)

        year = date.today().year
        await db.execute(
            "INSERT OR REPLACE INTO current_year (id, gregorian) VALUES (1, ?)",
            (year,),
        )

        # update transit events
        await update_transitive_events(db, year)

        # get days table
        async with aiofiles.open(seed_dir / MS_DAYS_JSON, "r", encoding="utf-8") as file:
            content = await file.read()
            days_name = json.loads(content)

        # get current and previos years days info
        try:
            work_current = await get_work_calendar(year)
        except Exception:
            await db.rollback()
            logger.exception(
                "Some exception while download current year calendar"
            )
            return
        try:
            work_prev = await get_work_calendar(year - 1)
        except Exception:
            logger.exception(
                "Some exception while download previos year calendar"
            )
            work_prev = work_current
        info_current = fill_days_info(year, work_current)
        info_prev = fill_days_info(year - 1, work_prev)

        # make current year and last month of previos year complite info
        all_days: list[tuple[int, int, int, int, int, int, int, int, str]] = []

        info_map = {
            (row[6], row[7]): row[:6]
            for row in info_current
        }
        for d in days_name:
            g_month, g_day, name = d["g_month"], d["g_day"], d["name"]
            info = info_map.get((g_month, g_day), (1, 0, 0, 0, g_month, g_day))
            work_id, fasting_id, fasting_type_id, crowning_id, j_month, j_day = info
            all_days.append((
                g_month, g_day,
                work_id, fasting_id, fasting_type_id, crowning_id,
                j_month, j_day, name,
            ))

        name_by_day = {d["g_day"]: d["name"] for d in days_name if d["g_month"] == 12}
        info_prev_map = {
            (row[6], row[7]): row[:6]
            for row in info_prev
        }
        for g_day in range(1, 32):
            info = info_prev_map.get((12, g_day), (1, 0, 0, 0, 12, g_day))
            work_id, fasting_id, fasting_type_id, crowning_id, j_month, j_day = info
            all_days.append((
                -1, g_day,
                work_id, fasting_id, fasting_type_id, crowning_id,
                j_month, j_day, name_by_day[g_day],
            ))

        # write to db
        sql_req = (
            "INSERT OR REPLACE INTO days "
            "(g_month, g_day, work_id, fasting_id, fasting_type_id, "
            "crowning_id, j_month, j_day, name) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
        )
        cursor = await db.executemany(sql_req, all_days)

        # commit all
        await db.commit()
