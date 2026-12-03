# TODO
# Обновление:
# - поле переходности праздников + таблица правил перехода праздников
# Третий раздел - гражданский
# четвёртый раздел - мусульманский
# Пост картинкой: фазы луны, и .т.д.
# Поиск именин: поле имени + алгоритм распознования
# Информация о святом
# Поддержка форматирования в ВК
# inline-режим в тг-бота

import asyncio
import logging
import os
import sys
from pathlib import Path

from application.answer_query import AnswerQuery
from application.publish_daily import PublishDailyPost
from domain.errors import InitError
from domain.ports import Notifier
from infrastructure.init_databases import init_mesyaceslov_db, init_users_db
from infrastructure.scheduler import SchedulerService
from infrastructure.signs_repo import SignsFileRepo
from infrastructure.sqlite_repo import DaysDBRepo, UserDBRepo
from infrastructure.telegram_notifier import TGNotifier
from infrastructure.vk_notifier import VKNotifier

PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"
SEED_DIR = DATA_DIR / "seed"
SIGNS_FILES_PATH = DATA_DIR / "signs"
USERS_DB_NAME = DATA_DIR / "users.db"
DAYS_DB_NAME = DATA_DIR / "mesyaceslov.db"
LOG_FILE_NAME = PROJECT_ROOT / "log"

TG_TOKEN_ENV_NAME = "TG_MS_TOKEN"
TG_CHANNEL_ENV_NAME = "TG_MS_CHANNEL"
VK_BOT_TOKEN_ENV_NAME = "VK_BOT_MS_TOKEN"
VK_API_TOKEN_ENV_NAME = "VK_API_MS_TOKEN"
VK_GROUP_ID_ENV_NAME = "VK_MS_GROUP_ID"


def setup_logger(verbose: bool) -> logging.Logger:
    # отключить лишний вывод aiosqlite и vkbottle
    logging.getLogger("aiosqlite").setLevel(logging.WARNING)
    logging.getLogger("vkbottle").setLevel(logging.WARNING)
    # Инициировать логгер
    log_formater = logging.Formatter(
        "%(asctime)s %(filename)s:%(lineno)s %(levelname)s: %(message)s"
    )
    logger = logging.getLogger(__name__)
    logger.setLevel(logging.DEBUG)
    fileHandler = logging.FileHandler(LOG_FILE_NAME)
    fileHandler.setFormatter(log_formater)
    logger.addHandler(fileHandler)
    if verbose:
        consoleHandler = logging.StreamHandler()
        consoleHandler.setFormatter(log_formater)
        logger.addHandler(consoleHandler)
    return logger


def read_env() -> dict:
    # Проверить входщие данные
    tg_token, vk_bot_token = None, None
    if (tg_token := os.environ.get(TG_TOKEN_ENV_NAME)) is None and\
    (vk_bot_token := os.environ.get(VK_BOT_TOKEN_ENV_NAME)) is None:
        raise (
            InitError(f'Need "{TG_TOKEN_ENV_NAME}" or "{VK_BOT_TOKEN_ENV_NAME}" variables with bot token')
        )
    tg_chan_name = None
    if tg_token and (tg_chan_name := os.environ.get(TG_CHANNEL_ENV_NAME)) is None:
        raise (InitError(f'Need "{TG_CHANNEL_ENV_NAME}" variable with Tg channel name'))
    vk_api_token = None
    if vk_bot_token and (vk_api_token := os.environ.get(VK_API_TOKEN_ENV_NAME)) is None:
        raise (InitError(f'Need "{VK_API_TOKEN_ENV_NAME}" variable with VK API token'))
    vk_group_id = None
    if vk_bot_token and (vk_group_id := os.environ.get(VK_GROUP_ID_ENV_NAME)) is None:
        raise (InitError(f'Need "{VK_GROUP_ID_ENV_NAME}" variable with VK Gropu ID'))

    return {"tg_token": tg_token,
            "tg_channel_name": tg_chan_name,
            "vk_bot_token": vk_bot_token,
            "vk_api_token": vk_api_token,
            "vk_group_id": vk_group_id}


def build(logger: logging.Logger, env: dict) -> tuple[SchedulerService, dict, UserDBRepo, DaysDBRepo]:
    users = UserDBRepo(USERS_DB_NAME, logger)
    days = DaysDBRepo(DAYS_DB_NAME, logger)
    signs = SignsFileRepo(SIGNS_FILES_PATH, logger)

    answer = AnswerQuery(days, signs, logger)

    notifiers: dict[int, Notifier] = {}
    if env["tg_token"]:
        notifiers[TGNotifier.platform] = TGNotifier(
            token = env["tg_token"],
            channel_name = env["tg_channel_name"],
            users = users,
            answer_query = answer,
            logger = logger
            )
    if env["vk_bot_token"]:
        notifiers[VKNotifier.platform] = VKNotifier(
            bot_token = env["vk_bot_token"],
            api_token = env["vk_api_token"], 
            group_id = env["vk_group_id"],
            users = users,
            answer_query = answer,
            logger = logger
            )

    publish = PublishDailyPost(users, days, signs, notifiers, logger)
    scheduler = SchedulerService(publish, days, logger)
    return scheduler, notifiers, users, days


async def run(scheduler: SchedulerService, notifiers: dict, users: UserDBRepo, days: DaysDBRepo) -> None:
    async with users, days:
        tasks = [n.poll() for n in notifiers.values()]
        tasks.append(scheduler.run())
        await asyncio.gather(*tasks)


async def main():
    verbose = "-v" in sys.argv
    logger = setup_logger(verbose)
    logger.debug("Start Mesyaceslov bot")
    try:
        env = read_env()
        await init_users_db(USERS_DB_NAME, SEED_DIR, logger)
        await init_mesyaceslov_db(DAYS_DB_NAME, SEED_DIR, logger)
        scheduler, notifiers, users, days = build(logger, env)
        await run(scheduler, notifiers, users, days)
    except InitError as e:
        logger.error(f"Init error: {e}")
        sys.exit(1)
    except (KeyboardInterrupt, SystemExit, asyncio.exceptions.CancelledError):
        pass
    finally:
        logger.debug("Stop Mesyaceslov bot")


if __name__ == "__main__":
    asyncio.run(main())