from functools import wraps
from vkbottle import VKAPIError
from telebot.asyncio_helper import ApiTelegramException
from aiosqlite import Error as aiosqliteError

def except_log(func):
    @wraps(func)
    async def wrapper(self, *args, **kwargs):
        ret = None
        try:
            return await func(self, *args, **kwargs)
        except ApiTelegramException as e:
            self._logger.warning(
                f'Exception in Telegram API in <{func.__name__}>\n\t"{e}"'
            )
        except VKAPIError as e:
            self._logger.warning(
                f'Exception in VK API in <{func.__name__}>\n\t"{e}"'
            )
        except aiosqliteError as e:
            self._logger.error(f'Exception in DB in <{func.__name__}>\n\t"{e}"')
        except Exception as e:
            self._logger.error(
                f'Some undefined exception in <{func.__name__}>\n\t"{e}"'
            )
    return wrapper
