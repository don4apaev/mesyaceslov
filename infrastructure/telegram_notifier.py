#TODO
#Учесть, что может быть 2 рассылки пользователям и создать общую очередь limit_count

import re
from asyncio import TimeoutError, sleep
from logging import Logger

from aiohttp import ClientError as aiohttpErrors
from telebot.async_telebot import AsyncTeleBot
from telebot.asyncio_helper import ApiTelegramException
from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

import domain.constants as CONST
import domain.messages as MES
from application.answer_query import AnswerQuery
from domain.models import (
    hours_ending,
    make_mailing_info,
    make_timezone_info,
    parse_mailing_time,
    parse_tz,
)
from domain.ports import Notifier, UserRepo
from infrastructure.decorators import except_log
from infrastructure.feedback_cooldown import FeedbackCooldown

CMD_START = "start"
CMD_HELP = "help"
CMD_STAT = "stat"
CMD_TO_ALL = "toall: "
CMD_TO_CHANNEL = "tochannel: "
CMD_CHANNEL = "channel"
CMD_CHANNEL_TIMEZONE = "zone"
CMD_CHANNEL_SIGN = CONST.CONTENT_SIGN
CMD_CHANNEL_HOLY = CONST.CONTENT_HOLY
CMD_CHANNEL_CIVIL = CONST.CONTENT_CIVIL
CMD_CHANNEL_TYPE = (CMD_CHANNEL_SIGN, CMD_CHANNEL_HOLY, CMD_CHANNEL_CIVIL)
CMD_CHANNEL_TODAY = CONST.DAY_TODAY
CMD_CHANNEL_TOMORROW = CONST.DAY_TOMORROW
CMD_CHANNEL_DAY = (CMD_CHANNEL_TODAY, CMD_CHANNEL_TOMORROW)
CMD_CHANNEL_STOP = "stop"
CMD_TODAY = "today"
CMD_TOMORROW = "tomorrow"
CMD_YESTERDAY = "yesterday"
CMD_TIMEZONE = "timezone"
CMD_MAILING = "mailing"
BTN_CANCEL = "editing_cancel"
BTN_TZ_CHANGE = f"{CMD_TIMEZONE}_change"
BTN_ML_TIME_BACK = f"{CMD_MAILING}_back"
BTN_ML_TURN_TO = f"{CMD_MAILING}_turn_"
BTN_ML_TIME_EDIT = f"{CMD_MAILING}_edit_"
BTN_ML_TYPE_SIGN = CONST.CONTENT_SIGN
BTN_ML_TYPE_HOLY = CONST.CONTENT_HOLY
BTN_ML_TYPE_CIVIL = CONST.CONTENT_CIVIL
BTN_ML_TYPE = {
    BTN_ML_TYPE_SIGN: MES.Mailing_type_sign,
    BTN_ML_TYPE_HOLY: MES.Mailing_type_holy,
    BTN_ML_TYPE_CIVIL: MES.Mailing_type_civil, 
}
BTN_ML_TODAY = CONST.DAY_TODAY + "_"
BTN_ML_TOMORROW = CONST.DAY_TOMORROW + "_"
BTN_ML_DAY = {
    BTN_ML_TODAY: MES.Mailing_time_now,
    BTN_ML_TOMORROW: MES.Mailing_time_next,
}
BTN_ML_TIME_SET = f"{CMD_MAILING}_time_"
BTN_ON = "on_"
BTN_OFF = "off_"

class TGNotifier(Notifier):
    platform = CONST.PlatformType.TG.value

    def __init__(
            self,
            token: str,
            channel_name: str,
            users: UserRepo,
            answer_query: AnswerQuery,
            logger: Logger
            ):
        self._bot = AsyncTeleBot(token)
        self._channel_name = channel_name
        self._users = users
        self._answer_query = answer_query
        self._logger = logger
        self._user_inreract: dict[int, dict] = {}
        self._feedback_cooldown = FeedbackCooldown(60)

        self._bot.message_handler(commands=[CMD_START]) (self._welcome_send)
        self._bot.message_handler(commands=[CMD_HELP]) (self._help_send)
        self._bot.message_handler(commands=[CMD_STAT], chat_types=["private"]) (self._stat_send)
        self._bot.message_handler(
            func=lambda m: m.text.startswith(CMD_TO_ALL), chat_types=["private"]
        ) (self._send_from_admin_to_all)
        self._bot.message_handler(
            func=lambda m: m.text.startswith(CMD_CHANNEL), chat_types=["private"]
        ) (self._channel_edit)
        self._bot.message_handler(
            func=lambda m: m.text.startswith(CMD_TO_CHANNEL), chat_types=["private"]
        ) (self._post_from_admin_to_channel)
        self._bot.message_handler(commands=[CMD_TODAY, CMD_TOMORROW, CMD_YESTERDAY]) (self._slovo_reply_commands)
        self._bot.message_handler(commands=[CMD_TIMEZONE]) (self._timezone_start_choice)
        self._bot.callback_query_handler(func=lambda call: call.data == BTN_TZ_CHANGE)(self._timezone_change)
        self._bot.message_handler(commands=[CMD_MAILING]) (self._mailing_start_choice)
        self._bot.callback_query_handler(
            func=lambda call: call.data == BTN_ML_TIME_BACK
        ) (self._mailing_return_to_start_choice)
        self._bot.callback_query_handler(
            func=lambda call: call.data.startswith(BTN_ML_TURN_TO)
        ) (self._mailing_turn)
        self._bot.callback_query_handler(
            func=lambda call: call.data[:13] == BTN_ML_TIME_EDIT
        ) (self._mailing_edit_choice)
        self._bot.callback_query_handler(
            func=lambda call: call.data[:16] == f"{BTN_ML_TIME_SET}{BTN_ON}"
        ) (self._mailing_day_select)
        self._bot.callback_query_handler(
            func=lambda call: 
                call.data[:17] in (f"{BTN_ML_TIME_SET}{BTN_ML_TODAY}", f"{BTN_ML_TIME_SET}{BTN_ML_TOMORROW}")
        ) (self._mailing_time_change)
        self._bot.callback_query_handler(
            func=lambda call: call.data[:17] == f"{BTN_ML_TIME_SET}{BTN_OFF}"
        ) (self._mailing_off_change)
        self._bot.callback_query_handler(func=lambda call: call.data == BTN_CANCEL) (self._editing_cancel_edit)
        self._bot.message_handler() (self._over_parse)

    @except_log
    async def _welcome_send(self, message):
        """
        Начало работы с ботом, команда CMD_START: оповещение и опрос
        """
        self._logger.info(f"New Telegram user {message.chat.id}")
        if await self._users.add_user(message.chat.id, TGNotifier.platform):
            await self._bot.send_message(
                message.chat.id,
                MES.Hello_to.format(
                    f"/{CMD_TODAY}", f"/{CMD_YESTERDAY}", f"/{CMD_TOMORROW}"
                ),
            )
            keyboard = InlineKeyboardMarkup(row_width=1)
            keyboard.add(
                InlineKeyboardButton(text=MES.Btn_as_is, callback_data=BTN_CANCEL)
            )
            message = await self._bot.send_message(
                message.chat.id,
                MES.First_quest.format(f"/{CMD_TIMEZONE}"),
                reply_markup=keyboard,
            )
            self._user_inreract[message.chat.id] = {
                "type": 2,
                "msg": message.message_id,
            }
        else:
            user = await self._users.get_user_info(
                message.chat.id, TGNotifier.platform
            )
            mailing = await self._users.get_user_mailings(
                message.chat.id, TGNotifier.platform
            )
            text = MES.Already + "\n" + make_timezone_info(user)
            text += "\n" + make_mailing_info(user, mailing)
            await self._bot.send_message(message.chat.id, text)

    @except_log
    async def _help_send(self, message):
        """
        Подсказка, команда CMD_HELP: вывод доступных команд
        """
        await self._bot.send_message(
            message.chat.id,
            MES.Help.format(
                f"/{CMD_YESTERDAY}",
                f"/{CMD_TODAY}",
                f"/{CMD_TOMORROW}",
                f"/{CMD_MAILING}",
                f"/{CMD_TIMEZONE}",
            ),
        )
        if (user := await self._users.get_user_info(
            message.chat.id, TGNotifier.platform
        )) and user["admin"] == True:
            await self._bot.send_message(message.chat.id,
                    MES.Admin_help.format(
                    "/"+CMD_STAT, CMD_TO_ALL, CMD_TO_CHANNEL
                ) + '\n\n' + MES.Post_help.format(
                    CMD_CHANNEL, CMD_CHANNEL_TIMEZONE, CMD_CHANNEL_HOLY,
                    CMD_CHANNEL_SIGN, CMD_CHANNEL_CIVIL, CMD_CHANNEL_TODAY,
                    CMD_CHANNEL_TOMORROW, CMD_CHANNEL_STOP
                )
            )

    @except_log
    async def _stat_send(self, message):
        """
        обработка команды CMD_STAT: статистика по боту
        """
        text = MES.Unknown
        # Только если пользователь существует и администратор
        if (user := await self._users.get_user_info(
            message.chat.id, TGNotifier.platform
        )) and user["admin"] == True:
            all_users = await self._users.get_users(TGNotifier.platform)
            p_count, g_count = [0, 0], [0, 0]
            for u in all_users:
                if u["id"] > 0:
                    counter = p_count
                else:
                    counter = g_count
                counter[0] += 1
                if u["mailing"]:
                    counter[1] += 1
            text = MES.Statistic.format(
                p_count[0], p_count[1], g_count[0], g_count[1]
            )
        await self._bot.reply_to(message, text)

    @except_log
    async def _send_from_admin_to_all(self, message):
        """
        Обработка команды CMD_TO_ALL: рассылка всем пользователям в БД
        """
        text = MES.Unknown
        # Только если пользователь существует и администратор
        if (user := await self._users.get_user_info(
            message.chat.id, TGNotifier.platform
        )) and user["admin"] == True:
            text_to_all = message.text.removeprefix(CMD_TO_ALL)
            if message.entities:
                for e in message.entities:
                    e.offset -= len(CMD_TO_ALL)
            all_users = await self._users.get_users(TGNotifier.platform)
            bad = []
            ok = 0
            limit_count = 0
            for u in all_users:
                if limit_count == 20:
                    await sleep(1)
                    limit_count = 0
                try:
                    await self._bot.send_message(
                        u["id"], text_to_all, entities=message.entities
                    )
                except (ApiTelegramException, aiohttpErrors) as e:
                    bad.append(str(u["id"]))
                    self._logger.info(
                        f"Broadcast error for TG user {u['id']}: {e}"
                    )
                else:
                    ok += 1
                    self._logger.debug(f"Send broadcast to TG user {u['id']}")
                finally:
                    limit_count += 1
            text = MES.Broadcast_ok.format(ok)
            if len(bad):
                text += MES.Broadcast_bad.format(len(bad), ', '.join(bad))
        await self._bot.reply_to(message, text)

    @except_log
    async def _channel_edit(self, message):
        """
        обработка команды CMD_CHANNEL: управление публикациями на стене
        """
        text = MES.Unknown
        # Только если пользователь существует и администратор
        if (user := await self._users.get_user_info(
            message.chat.id, TGNotifier.platform
        )) and user["admin"] == True:
            subcmds = message.text.removeprefix(CMD_CHANNEL).split()
            wall = await self._users.get_channel_info(TGNotifier.platform)
            if wall is None:
                await self._bot.reply_to(message, MES.Wall_Error)
                return
            if len(subcmds) == 0:
                # Только запрос - вернуть настройки
                text = await self._channel_edit_show(wall)
            elif subcmds[0] == CMD_CHANNEL_TIMEZONE:
                # Редактирование часового пояса
                if len(subcmds) == 2:
                    text = await self._channel_edit_timezone(subcmds[1])
                else:
                    text = MES.Post_tz_form_error.format(len(subcmds), ' '.join(subcmds))
            elif subcmds[0] in CMD_CHANNEL_TYPE:
                # Редактирование времени публикации
                if (len(subcmds) == 2 and subcmds[1] == CMD_CHANNEL_STOP) or \
                (len(subcmds) == 3 and subcmds[1] in CMD_CHANNEL_DAY):
                    text = await self._channel_edit_mailing(wall, subcmds)
                else:
                    text = MES.Post_mail_form_error.format(len(subcmds), ' '.join(subcmds))
            else:
                # Ошибка распознавания
                text = (
                    MES.Post_parse_error.format(' '.join(subcmds)) + '\n\n' + 
                    MES.Post_help.format(
                        CMD_CHANNEL, CMD_CHANNEL_TIMEZONE, CMD_CHANNEL_HOLY,
                        CMD_CHANNEL_SIGN, CMD_CHANNEL_CIVIL, CMD_CHANNEL_TODAY,
                        CMD_CHANNEL_TOMORROW, CMD_CHANNEL_STOP
                    )
                )
        await self._bot.reply_to(message, text)

    async def _channel_edit_show(self, wall_info: dict) -> str:
        tz = wall_info["timezone"]-3
        tz_suf = ""
        if tz < 0:
            tz_suf = f"{tz}"
        elif tz > 0:
            tz_suf = f"+{tz}"
        text = MES.Post_tz.format(tz_suf)
        mailing = await self._users.get_channel_mailings(TGNotifier.platform)
        mail_inf = ""
        for m in mailing.values():
            if m["hour_utc"] is not None:
                time = (m["hour_utc"] + wall_info["timezone"]) % 24
                mail_inf += MES.Mailing_info_time_on.format(
                    m["content_type"],
                    m["day_type"],
                    time,
                    hours_ending(time)
                )
            else:
                mail_inf += MES.Mailing_info_time_off.format(m["content_type"])
        text += '\n' + MES.Post_mailing.format(mail_inf)
        return text

    async def _channel_edit_timezone(self, value: str) -> str:
        tz = parse_tz(value)
        if tz is None:
            return MES.Post_tz_val_error.format(value)
        timezone = tz + 3
        await self._users.set_channel_timezone(
            TGNotifier.platform,
            timezone
        )
        tz_suf = ""
        if tz < 0:
            tz_suf = f"{tz}"
        elif tz > 0:
            tz_suf = f"+{tz}"
        return MES.Post_tz.format(tz_suf)

    async def _channel_edit_mailing(self, wall_info: dict, cmd_list: list):
        if cmd_list[1] == CMD_CHANNEL_STOP:
            day = None
            db_time = None
        else:
            day = cmd_list[1]
            time = parse_mailing_time(cmd_list[2])
            if time is None:
                return MES.Post_mail_val_error.format(cmd_list[2])
            db_time = (time - wall_info["timezone"]) % 24
            
        await self._users.set_channel_mailing_time(
            TGNotifier.platform,
            cmd_list[0], day, db_time
        )
        mailing = await self._users.get_channel_mailings(TGNotifier.platform)
        mail_inf = ""
        for m in mailing.values():
            if m["hour_utc"] is not None:
                time = (m["hour_utc"] + wall_info["timezone"]) % 24
                mail_inf += MES.Mailing_info_time_on.format(
                    m["content_type"],
                    m["day_type"],
                    time,
                    hours_ending(time)
                )
            else:
                mail_inf += MES.Mailing_info_time_off.format(m["content_type"])
        return MES.Post_mailing.format(mail_inf)

    @except_log
    async def _post_from_admin_to_channel(self, message):
        """
        Обработка команды CMD_TO_CHANNEL: опубликовать текст в канале
        """
        text = MES.Unknown
        # Только если пользователь существует и администратор
        if (user := await self._users.get_user_info(
            message.chat.id, TGNotifier.platform
        )) and user["admin"] == True:
            text_to_channel = message.text.removeprefix(CMD_TO_CHANNEL)
            try:
                await self._bot.send_message(self._channel_name, text_to_channel)
            except (ApiTelegramException, aiohttpErrors) as e:
                text = MES.Post_error.format(e)
                self._logger.info(f'TG channel posting error: {e}')
            else:
                text = MES.Post_success
                self._logger.debug(text)
        await self._bot.reply_to(message, text)

    @except_log
    async def _slovo_reply_commands(self, message):
        """
        Обработка команд CMD_TODAY, CMD_TOMORROW, CMD_YESTERDAY: показать информацию о дне
        """
        cmd = message.text.split("@")[0]
        # Получаем часовой пояс пользователя
        user = await self._users.get_user_info(message.chat.id, TGNotifier.platform)
        if user is None:
            user = {"timezone": 0}
        # Получаем запрашиваемый день
        if cmd.endswith(CMD_YESTERDAY):
            day = CONST.Days.YESTERDAY
        elif cmd.endswith(CMD_TOMORROW):
            day = CONST.Days.TOMMOROW
        else:
            day = CONST.Days.TODAY
        text = await self._answer_query.execute(user, day)
        parse = "Markdown"
        # Отправить сообщение
        for attempt in range(3):
            try:
                await self._bot.send_message(message.chat.id, text, parse_mode=parse)
                break
            except (aiohttpErrors, TimeoutError, ConnectionResetError) as e:
                if attempt == 2:
                    self._logger.error(f'Failed to send after 3 attempts: {e}')
                else:
                    await sleep(2 ** attempt)  # 1, 2, 4
        self._logger.debug(f"Send Slovo for request of TG user {message.chat.id}")

    @except_log
    async def _timezone_start_choice(self, message):
        """
        Обработка команды CMD_TIMEZONE: спросить, что делаем
        """
        keyboard = None
        if user := await self._users.get_user_info(
            message.chat.id, TGNotifier.platform
        ):
            text = MES.TZ_promt
            text += make_timezone_info(user)
            text += MES.TZ_quest
            keyboard = InlineKeyboardMarkup(row_width=1)
            button_list = []
            button_list.append(
                InlineKeyboardButton(text=MES.Btn_change, callback_data=BTN_TZ_CHANGE)
            )
            button_list.append(
                InlineKeyboardButton(text=MES.Btn_nothing, callback_data=BTN_CANCEL)
            )
            keyboard.add(*button_list)
        else:
            text = MES.User_Error.format('/'+CMD_START)

        await self._bot.send_message(message.chat.id, text, reply_markup=keyboard)

    @except_log
    async def _timezone_change(self, call):
        """
        Обработка команды CMD_TIMEZONE, кнопка BTN_TZ_CHANGE: запросить и ожидать ввод
        """
        message = call.message
        text = message.text[: message.text.rindex("\n")]
        text += MES.TZ_quest
        keyboard = InlineKeyboardMarkup(row_width=1)
        keyboard.add(
            InlineKeyboardButton(text=MES.Btn_undo, callback_data=BTN_CANCEL)
        )
        # Запомнить пользователя
        self._user_inreract[message.chat.id] = {
            "type": 1,
            "msg": message.message_id,
        }
        await self._bot.edit_message_text(
            text,
            message.chat.id,
            message_id=message.message_id,
            reply_markup=keyboard,
        )

    @except_log
    async def _mailing_start_choice(self, message):
        """
        Обработка команды CMD_MAILING: спросить, что делаем
        """
        text, keyboard = await self._make_mailing_choice(message.chat.id)
        if keyboard:
            text += MES.Mailin_first_quest
        await self._bot.send_message(message.chat.id, text, reply_markup=keyboard)

    @except_log
    async def _mailing_return_to_start_choice(self, call):
        """
        Обработка команды CMD_MAILING, кнопки BTN_ML_TIME_BACK:
        вернуться к главному меню
        """
        message = call.message
        if self._user_inreract.get(message.chat.id):
            self._user_inreract.pop(message.chat.id)
        text, keyboard = await self._make_mailing_choice(message.chat.id)
        text += MES.Mailin_first_quest
        await self._bot.edit_message_text(
            text,
            message.chat.id,
            message_id=message.message_id,
            reply_markup=keyboard,
        )

    @except_log
    async def _mailing_turn(self, call):
        """
        Обработка команды CMD_MAILING, кнопки BTN_ML_TURN_TO + (BTN_ON/BTN_OFF):
        переключить всю рассылку и запросить дальнейшие действия
        """
        message = call.message
        turn_to = bool(call.data.endswith(BTN_ON))
        if await self._users.set_user_mailing(
            message.chat.id, TGNotifier.platform, turn_to
        ):
            text, keyboard = await self._make_mailing_choice(message.chat.id)
            text += MES.Mailin_second_quest
        else:
            text = MES.User_Error.format('/'+CMD_START)
            keyboard = None

        await self._bot.edit_message_text(
            text,
            message.chat.id,
            message_id=message.message_id,
            reply_markup=keyboard,
        )

    @except_log
    async def _mailing_edit_choice(self, call):
        """
        Обработка команды CMD_MAILING, кнопка BTN_ML_TIME_EDIT + BTN_ML_TYPE:
        запросить дальнейшие действия с рассылкой
        """
        message = call.message
        selected_type = call.data[13:]
        if selected_type not in BTN_ML_TYPE:
            await self._bot.edit_message_reply_markup(
                message.chat.id, message.message_id,
                reply_markup=None,
            )
            await self._bot.send_message(message.chat.id, MES.Error)
            return
        text = message.text[: message.text.rindex("\n")]
        text += MES.Mailing_type_first_quest.format(BTN_ML_TYPE[selected_type])

        keyboard = InlineKeyboardMarkup(row_width=1)
        button_list = []
        mailing = await self._users.get_user_mailings(message.chat.id, TGNotifier.platform)
        if mailing[selected_type]["hour_utc"] is None:
            button_list.append(
                InlineKeyboardButton(
                    text=MES.Btn_on_time,
                    callback_data=f"{BTN_ML_TIME_SET}{BTN_ON}{selected_type}",
                )
            )
        else:
            button_list.append(
                InlineKeyboardButton(
                    text=MES.Btn_chn_time,
                    callback_data=f"{BTN_ML_TIME_SET}{BTN_ON}{selected_type}",
                )
            )
            button_list.append(
                InlineKeyboardButton(
                    text=MES.Btn_off_time,
                    callback_data=f"{BTN_ML_TIME_SET}{BTN_OFF}{selected_type}",
                )
            )
        button_list.append(
            InlineKeyboardButton(text=MES.Btn_back, callback_data=BTN_ML_TIME_BACK)
        )
        keyboard.add(*button_list)

        await self._bot.edit_message_text(
            text,
            message.chat.id,
            message_id=message.message_id,
            reply_markup=keyboard,
        )

    @except_log
    async def _mailing_day_select(self, call):
        """
        Обработка команды CMD_MAILING, кнопка BTN_ML_TIME_SET + BTN_ON + BTN_ML_TYPE:
        запросить и ожидать ввод вермя рассылки
        """
        message = call.message
        selected_type = call.data[16:]
        if selected_type not in BTN_ML_TYPE:
            await self._bot.edit_message_reply_markup(
                message.chat.id, message.message_id,
                reply_markup=None,
            )
            await self._bot.send_message(message.chat.id, MES.Error)
            return
        text = message.text[: message.text.rindex("\n")]
        text += MES.Mailing_time_first_quest.format(BTN_ML_TYPE[selected_type])

        keyboard = InlineKeyboardMarkup(row_width=1)
        button_list = []
        button_list.append(
            InlineKeyboardButton(
                text=MES.Btn_td_time,
                callback_data=f"{BTN_ML_TIME_SET}{BTN_ML_TODAY}{selected_type}",
            )
        )
        button_list.append(
            InlineKeyboardButton(
                text=MES.Btn_tm_time,
                callback_data=f"{BTN_ML_TIME_SET}{BTN_ML_TOMORROW}{selected_type}",
            )
        )
        button_list.append(
            InlineKeyboardButton(text=MES.Btn_back, callback_data=BTN_ML_TIME_BACK)
        )
        keyboard.add(*button_list)

        await self._bot.edit_message_text(
            text,
            message.chat.id,
            message_id=message.message_id,
            reply_markup=keyboard,
        )

    @except_log
    async def _mailing_time_change(self, call):
        """
        Обработка команды CMD_MAILING, кнопка BTN_ML_TIME_SET +  
            (BTN_ML_TODAY/BTN_ML_TOMORROW) + BTN_ML_TYPE
        запросить и ожидать ввод вермя рассылки
        """
        message = call.message
        selected_type = call.data[17:]
        selected_day = call.data[13:17]
        if selected_type not in BTN_ML_TYPE or selected_day not in BTN_ML_DAY:
            await self._bot.edit_message_reply_markup(
                message.chat.id, message.message_id,
                reply_markup=None,
            )
            await self._bot.send_message(message.chat.id, MES.Error)
            return
        text = message.text[: message.text.rindex("\n")]
        text += MES.Mailing_time_second_quest.format(
            BTN_ML_TYPE[selected_type], BTN_ML_DAY[selected_day]
        )

        keyboard = InlineKeyboardMarkup(row_width=1)
        keyboard.add(
            InlineKeyboardButton(text=MES.Btn_back, callback_data=BTN_ML_TIME_BACK)
        )

        # Запомнить пользователя
        self._user_inreract[message.chat.id] = {
            "type": 3,
            "content": selected_type,
            "day": selected_day[:-1],
            "msg": message.message_id,
        }

        await self._bot.edit_message_text(
            text,
            message.chat.id,
            message_id=message.message_id,
            reply_markup=keyboard,
        )

    @except_log
    async def _mailing_off_change(self, call):
        """
        Обработка команды CMD_MAILING, кнопка BTN_ML_TIME_SET + BTN_OFF + BTN_ML_TYPE:
        отключить рассылку и запросить дальнейшие действия
        """
        message = call.message
        if await self._users.get_user_info(message.chat.id, TGNotifier.platform) is None:
            await self._bot.edit_message_reply_markup(
                message.chat.id, message.message_id, None
            )
            await self._bot.send_message(
                message.chat.id, MES.User_Error.format('/'+CMD_START)
            )
            return

        selected_type = call.data[17:]
        if selected_type not in BTN_ML_TYPE:
            await self._bot.edit_message_reply_markup(
                message.chat.id, message.message_id,
                reply_markup=None,
            )
            await self._bot.send_message(message.chat.id, MES.Error)
            return
        keyboard = None

        if await self._users.set_user_mailing_time(
            message.chat.id,
            TGNotifier.platform,
            selected_type,
            None,
            None
        ):
            text, keyboard = await self._make_mailing_choice(message.chat.id)
            text += MES.Mailin_second_quest
            await self._bot.edit_message_text(
                text,
                message.chat.id,
                message_id=message.message_id,
                reply_markup=keyboard,
            )
        else:
            await self._bot.edit_message_reply_markup(
                message.chat.id, message.message_id, None
            )
            await self._bot.send_message(
                message.chat.id, MES.User_Error.format('/'+CMD_START)
            )

    @except_log
    async def _editing_cancel_edit(self, call):
        """
        Обработка кнопки BTN_CANCEL:
        ничего не менять, прекратить диалог
        """
        message = call.message
        if type(self._user_inreract.get(message.chat.id)) is dict:
            inter_type = self._user_inreract[message.chat.id]["type"]
            self._user_inreract.pop(message.chat.id)
        else:
            inter_type = None
        # Отредактировать сообщение - удалить часть с вопросом и кнопки
        text = message.text[: message.text.rindex("\n")]
        await self._bot.edit_message_text(
            text, message.chat.id, message_id=message.message_id
        )
        # При старте спросить про рассылку
        if inter_type == 2:
            text, keyboard = await self._make_mailing_choice(message.chat.id)
            text = MES.Secon_quest.format(f"/{CMD_MAILING}", text)
            await self._bot.send_message(
                message.chat.id, text, reply_markup=keyboard
            )

    @except_log
    async def _over_parse(self, message):
        """
        Обрабка всего прочего:
        - Проверка на текстовый ввод для CMD_MAILING или BTN_TZ_CHANGE;
        - Все остальные случаи.
        """
        # Проверка на текстовый ввод для бота
        user_id = message.chat.id
        if type(self._user_inreract.get(user_id)) is dict:
            if self._user_inreract[user_id].get("type") in (1, 2, 3):
                # Ввод часового пояса (командой или при старте)
                if self._user_inreract[user_id]["type"] in (1, 2):
                    await self._timezone_parse(message, user_id)
                    return
                # Ввод времени рассылки
                elif self._user_inreract[user_id]["type"] == 3:
                    await self._mailing_parse(message, user_id)
                    return
            else:
                self._user_inreract.pop(user_id)
        # В личных чатах
        if user_id > 0:
            # Ответ админа или обратная связь
            admins = await self._users.get_admins(TGNotifier.platform)
            if message.reply_to_message is not None and user_id in admins:
                await self._handle_admin_reply(message)
                return
            # Обратная связь (любое текстовое сообщение)
            if admins and message.text:
                await self._handle_feedback(message, user_id, admins)
                return
            # Все остальные случаи
            text = MES.Unknown
            await self._bot.reply_to(message, text)

    async def _timezone_parse(self, message, user_id):
        if user := await self._users.get_user_info(user_id, TGNotifier.platform):
            # Распознать число со знаком и проврить вхождение в интервал
            tz_num = parse_tz(message.text)
            if tz_num is not None:
                # Убрать кнопку отмены и очистить хранилище
                await self._bot.edit_message_reply_markup(
                    user_id, self._user_inreract[user_id]["msg"], None
                )
                inter_type = self._user_inreract[user_id]["type"]
                self._user_inreract.pop(user_id)
                # Привести ЧП к UTC из МСК и записать результаты в БД
                timezone = tz_num + 3
                await self._users.set_user_timezone(
                    user_id, TGNotifier.platform, timezone
                )
                user = await self._users.get_user_info(
                    user_id, TGNotifier.platform
                )
                text = MES.TZ_finish
                text += make_timezone_info(user)
                await self._bot.send_message(user_id, text)
                # При старте спросить про рассылку
                if inter_type == 2:
                    text, keyboard = await self._make_mailing_choice(user_id)
                    text = MES.Secon_quest.format(f"/{CMD_MAILING}", text)
                    await self._bot.send_message(
                        user_id, text, reply_markup=keyboard
                    )
            else:
                text = MES.TZ_warning
                await self._bot.send_message(user_id, text)
        else:
            self._user_inreract.pop(user_id)
            await self._bot.edit_message_reply_markup(
                user_id, self._user_inreract[user_id]["msg"], None
            )
            await self._bot.send_message(
                user_id, MES.User_Error.format('/'+CMD_START)
            )

    async def _mailing_parse(self, message, user_id):
        if user := await self._users.get_user_info(user_id, TGNotifier.platform):
            time = parse_mailing_time(message.text)
            if time is not None:
                await self._bot.edit_message_reply_markup(
                    user_id, self._user_inreract[user_id]["msg"], None
                )
                selected_type = self._user_inreract[user_id]["content"]
                selected_day =  self._user_inreract[user_id]["day"]
                self._user_inreract.pop(user_id)

                # Привести Время к UTC и записать результаты в БД
                time = (time - user["timezone"]) % 24
                if await self._users.set_user_mailing_time(
                    user_id,
                    TGNotifier.platform,
                    selected_type,
                    selected_day,
                    time
                ):
                    text, keyboard = await self._make_mailing_choice(user_id)
                    text += MES.Mailin_second_quest
                else:
                    text, keyboard = (MES.Update_Error, None)
                await self._bot.send_message(
                    user_id, text, reply_markup=keyboard
                )
            else:
                text = MES.Mailing_time_warning
                await self._bot.send_message(user_id, text)
        else:
            self._user_inreract.pop(user_id)
            await self._bot.edit_message_reply_markup(
                user_id, self._user_inreract[user_id]["msg"], None
            )
            await self._bot.send_message(
                user_id, MES.User_Error.format('/'+CMD_START)
            )

    async def _handle_admin_reply(self, message):
        """
        Если админ отвечает на пересланное — отправить пользователю
        """
        replied = message.reply_to_message
        if replied is None or replied.text is None or\
        not replied.text.startswith(MES.FEEDBACK_MARKER):
            await self._bot.reply_to(message, MES.Feedback_answer_unknown)
            return
        if (m := re.search(r"chat_id:\s*(-?\d+)", replied.text)) is None:
            await self._bot.reply_to(message, MES.Feedback_answer_unknown)
            return
        target_chat = int(m.group(1))
        try:
            await self._bot.send_message(target_chat, f"Ответ администратора:\n{message.text}")
        except (ApiTelegramException, aiohttpErrors) as e:
            self._logger.info(f"Admin reply error to {target_chat}: {e}")
            await self._bot.reply_to(message, "Какая-то ошибка во время ответа")
        else:
            await self._bot.reply_to(message, MES.Feddback_answer_ok)

    async def _handle_feedback(self, message, user_id, admins):
        """
        Переслать сообщение пользователя/группы всем админам.
        """
        ok, remaining = self._feedback_cooldown.check_and_update(user_id)
        if not ok:
            await self._bot.reply_to(message, MES.Feedback_cooldown.format(remaining))
            return

        sent = 0
        for admin_id in admins:
            try:
                await self._bot.forward_message(
                    chat_id=admin_id,
                    from_chat_id=user_id,
                    message_id=message.message_id,
                )
                await self._bot.send_message(
                    admin_id, MES.Feedback_to_admin.format(user_id)
                )
            except (ApiTelegramException, aiohttpErrors) as e:
                self._logger.info(f"Feedback forward error to {admin_id}: {e}")
                continue
            sent += 1

        if sent:
            await self._bot.reply_to(message, MES.Feedback_ok)
        else:
            await self._bot.reply_to(message, MES.Feedback_fail)

    def poll(self):
        """
        Вернуть асинхронную функцию бесконечного опроса бота
        """
        return self._bot.polling()

    @except_log
    async def send_mailing(self, users: tuple[dict]):
        """
        Отправить сообщение с рассылкой
        """
        parse = "Markdown"
        limit_count = 0
        for user in users:
            if limit_count == 30:
                await sleep(1)
                limit_count = 0
            for attempt in range(3):
                try:
                    await self._bot.send_message(user["id"], user["text"], parse_mode=parse)
                except (aiohttpErrors, TimeoutError, ConnectionResetError) as e:
                    if attempt == 2:
                        self._logger.error(f'Failed to send after 3 attempts: {e}')
                    else:
                        await sleep(2 ** attempt)  # 1, 2, 4                
                except (ApiTelegramException) as e:
                    self._logger.info(f"Mailing error for Telegram user {user['id']}: {e}")
                else:
                    self._logger.debug(
                        f"Send mailing to Telegram user {user['id']}"
                    )
                    break
            limit_count += 1

    @except_log
    async def post_to_channel(self, text: str):
        """
        Опубликовать запись в канале
        """
        if len(text):
            parse = "Markdown"
            # Получаем Слово на день и публикуем
            for attempt in range(3):
                try:
                    await self._bot.send_message(self._channel_name, text, parse_mode=parse)
                    break
                except (aiohttpErrors, TimeoutError, ConnectionResetError) as e:
                    if attempt == 2:
                        self._logger.error(f'Failed to send after 3 attempts: {e}')
                    else:
                        await sleep(2 ** attempt)  # 1, 2, 4

    async def _make_mailing_choice(self, user_id: int):
        """
        Обработка команды /mailing - собрать главное меню для отображения
        """
        text: str
        keyboard = None
        if user := await self._users.get_user_info(user_id, TGNotifier.platform):
            mailing = await self._users.get_user_mailings(user_id, TGNotifier.platform)
            text = (
                MES.Mailing_info
                + make_timezone_info(user)
                + "\n"
                + make_mailing_info(user, mailing)
            )
            keyboard = InlineKeyboardMarkup(row_width=1)
            button_list = []
            if user["mailing"] != 1:
                button_list.append(
                    InlineKeyboardButton(
                        text=MES.Btn_on, callback_data=f"{BTN_ML_TURN_TO}{BTN_ON}"
                    )
                )
            else:
                button_list.append(
                    InlineKeyboardButton(
                        text=MES.Btn_sing_type,
                        callback_data=f"{BTN_ML_TIME_EDIT}{BTN_ML_TYPE_SIGN}",
                    )
                )
                button_list.append(
                    InlineKeyboardButton(
                        text=MES.Btn_saint_type,
                        callback_data=f"{BTN_ML_TIME_EDIT}{BTN_ML_TYPE_HOLY}",
                    )
                )
                button_list.append(
                    InlineKeyboardButton(
                        text=MES.Btn_civil_type,
                        callback_data=f"{BTN_ML_TIME_EDIT}{BTN_ML_TYPE_CIVIL}",
                    )
                )
                button_list.append(
                    InlineKeyboardButton(
                        text=MES.Btn_off, callback_data=f"{BTN_ML_TURN_TO}{BTN_OFF}"
                    )
                )
            button_list.append(
                InlineKeyboardButton(text=MES.Btn_nothing, callback_data=BTN_CANCEL)
            )
            keyboard.add(*button_list)
        else:
            text = MES.User_Error.format('/'+CMD_START)
        return text, keyboard
