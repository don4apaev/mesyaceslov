from asyncio import TimeoutError
from functools import wraps

from aiohttp import ClientError as aiohttpErrors
from aiosqlite import Error as aiosqliteError
from telebot.asyncio_helper import ApiTelegramException
from vkbottle import VKAPIError


def except_log(func):
    @wraps(func)
    async def wrapper(self, *args, **kwargs):
        try:
            return await func(self, *args, **kwargs)
        except ApiTelegramException:
            self._logger.exception(
                f'Exception in Telegram API in <{func.__name__}>'
            )
        except VKAPIError:
            self._logger.exception(
                f'Exception in VK API in <{func.__name__}>'
            )
        except aiosqliteError:
            self._logger.exception(f'Exception in DB in <{func.__name__}>')
        except aiohttpErrors:
            self._logger.exception(f'Exception in aiohttp in <{func.__name__}>')
        except TimeoutError:
            self._logger.exception(
                f'asyncio.TimeoutError exception in <{func.__name__}>'
            )
        except ConnectionResetError:
            self._logger.exception(f'ConnectionResetError exception in <{func.__name__}>')
        except Exception:
            self._logger.exception(
                f'Some undefined exception in <{func.__name__}>"'
            )
    return wrapper

