#TODO
#Учесть, что может быть 2 рассылки пользователям и создать общую очередь limit_count

from telebot.async_telebot import AsyncTeleBot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from asyncio import sleep
from logging import Logger

from domain.models import PlatformType, Days
from domain.models import hours_ending, parse_mailing_time, parse_tz, make_timezone_info, make_mailing_info
from domain.ports import Notifier, UserRepo
from application.answer_query import AnswerQuery
from infrastructure.decorators import except_log
import domain.messages as MES

CMD_START = "start"
CMD_HELP = "help"
CMD_STAT = "stat"
CMD_TO_ALL = "toall: "
CMD_TO_CHANNEL = "tochannel: "
CMD_CHANNEL = "channel"
CMD_CHANNEL_TIMEZONE = " zone "
CMD_CHANNEL_TODAY = " today "
CMD_CHANNEL_TOMORROW = " tomorrow "
CMD_TODAY = "today"
CMD_TOMORROW = "tomorrow"
CMD_YESTERDAY = "yesterday"
CMD_TIMEZONE = "timezone"
CMD_MAILING = "mailing"
BTN_CANCEL = "editing_cancel"
BTN_SIGN = "sign_"
BTN_HOLY = "holy_"
BTN_TZ_CHANGE = f"{CMD_TIMEZONE}_change"
BTN_ML_TIME_BACK = f"{CMD_MAILING}_back"
BTN_ML_TURN_TO = f"{CMD_MAILING}_turn_"
BTN_ML_TIME_EDIT = f"{CMD_MAILING}_edit_"
BTN_ML_TODAY = "today"
BTN_ML_TOMORROW = "tomorrow"
BTN_ML_TIME_SET = f"{CMD_MAILING}_time_"
BTN_ON = "on_"
BTN_OFF = "off_"

Admin_help = (
    f"Для проказа статистики используй \"/{CMD_STAT}\".\n"
    f"Для рассылки используй \"{CMD_TO_ALL}\"."
)

class TGNotifier(Notifier):
    platform = PlatformType.TG.value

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

        @self._bot.message_handler(commands=[CMD_START])
        @except_log
        async def welcome_send(message):
            """
            Начало работы с ботом: оповещение и опрос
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
                text = MES.Already + "\n" + make_timezone_info(user)
                text += "\n" + make_mailing_info(user)
                await self._bot.send_message(message.chat.id, text)

        @self._bot.message_handler(commands=[CMD_HELP])
        @except_log
        async def help_send(message):
            """
            Подсказка - вывод доступных команд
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
            if user := await self._users.get_user_info(
                message.chat.id, TGNotifier.platform
            ):
                if user["admin"] == True:
                    await self._bot.send_message(message.chat.id,
                         MES.Admin_help.format(
                            CMD_STAT, CMD_TO_ALL, CMD_TO_CHANNEL
                        ) + '\n\n' + MES.Post_help.format(
                            CMD_CHANNEL, CMD_CHANNEL_TIMEZONE, 
                            CMD_CHANNEL_TODAY, CMD_CHANNEL_TOMORROW
                        )
                    )

        @self._bot.message_handler(commands=[CMD_STAT], chat_types=["private"])
        @except_log
        async def stat_send(message):
            """
            Статистика по боту
            """
            text = MES.Unknown
            # Только если пользователь существует и администратор
            if user := await self._users.get_user_info(
                message.chat.id, TGNotifier.platform
            ):
                if user["admin"] == True:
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

        @self._bot.message_handler(
            func=lambda m: m.text.startswith(CMD_TO_ALL), chat_types=["private"]
        )
        @except_log
        async def send_from_admin_to_all(message):
            """
            Статистика по боту
            """
            text = MES.Unknown
            # Только если пользователь существует и администратор
            if user := await self._users.get_user_info(
                message.chat.id, TGNotifier.platform
            ):
                if user["admin"] == True:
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
                        except Exception as e:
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

        @self._bot.message_handler(
            func=lambda m: m.text.startswith(CMD_CHANNEL), chat_types=["private"]
        )
        @except_log
        async def wall_edit(message):
            """
            Управление публикациями на стене
            """
            text = MES.Unknown
            # Только если пользователь существует и администратор
            if user := await self._users.get_user_info(
                message.chat.id, TGNotifier.platform
            ):
                if user["admin"] == True:
                    subcmd = message.text.removeprefix(CMD_CHANNEL)
                    wall = await self._users.get_channel_info(TGNotifier.platform)
                    if subcmd == '':
                        # Только запрос - вернуть настройки
                        tz = wall["timezone"]-3
                        if tz < 0:
                            tz_suf = f"{tz}."
                        elif tz > 0:
                            tz_suf = f"+{tz}."
                        else:
                            tz_suf = "."
                        text = MES.Post_tz.format(tz_suf)
                        if wall["today"] is not None:
                            time = (wall["today"] + wall["timezone"]) % 24
                            td_suf = MES.Mailing_info_time_on.format(
                                time,
                                hours_ending(time)
                            )
                        else:
                            td_suf = MES.Mailing_info_time_off
                        text += "\n" + MES.Post_today.format(td_suf)
                        if wall["tomorrow"] is not None:
                            time = (wall["tomorrow"] + wall["timezone"]) % 24
                            tm_suf = MES.Mailing_info_time_on.format(
                                time,
                                hours_ending(time)
                            )
                        else:
                            tm_suf = MES.Mailing_info_time_off
                        text += "\n" + MES.Post_tomorrow.format(tm_suf)
                    elif subcmd.startswith(CMD_CHANNEL_TIMEZONE):
                        # Редактирование часового пояса
                        val = subcmd.removeprefix(CMD_CHANNEL_TIMEZONE)
                        tz = parse_tz(val)
                        if tz is None:
                            text = MES.Post_tz_error.format(val)
                        else:
                            timezone = tz + 3
                            await self._users.set_channel_timezone(
                                TGNotifier.platform,
                                timezone
                            )
                            if tz < 0:
                                tz_suf = f"{tz}."
                            if tz > 0:
                                tz_suf = f"+{tz}."
                            else:
                                tz_suf = "."
                            text = MES.Post_tz.format(tz_suf)
                    elif subcmd.startswith(CMD_CHANNEL_TODAY):
                        # Редактирование публикации святых на сегодня
                        val = subcmd.removeprefix(CMD_CHANNEL_TODAY)
                        time = parse_mailing_time(val)
                        if time is None:
                            db_time = time
                        else:
                            db_time = (time - wall["timezone"]) % 24
                        await self._users.set_channel_today_time(
                            TGNotifier.platform,
                            db_time
                        )
                        if time is not None:
                            td_suf = MES.Mailing_info_time_on.format(
                                time,
                                hours_ending(time)
                            )
                        else:
                            td_suf = MES.Mailing_info_time_off
                        text = MES.Post_today.format(td_suf)
                    elif subcmd.startswith(CMD_CHANNEL_TOMORROW):
                        # Редактирование публикации святых на сегодня
                        val = subcmd.removeprefix(CMD_CHANNEL_TOMORROW)
                        time = parse_mailing_time(val)
                        if time is None:
                            db_time = time
                        else:
                            db_time = (time - wall["timezone"]) % 24
                        await self._users.set_channel_tomorrow_time(
                            TGNotifier.platform,
                            db_time
                        )
                        if time is not None:
                            tm_suf = MES.Mailing_info_time_on.format(
                                time,
                                hours_ending(time)
                            )
                        else:
                            tm_suf = MES.Mailing_info_time_off
                        text = MES.Post_tomorrow.format(tm_suf)
                    else:
                        # Ошибка распознавания
                        text = (
                            MES.Post_parse_error.format(subcmd) + '\n\n' + 
                            MES.Post_help.format(
                                CMD_CHANNEL, CMD_CHANNEL_TIMEZONE, 
                                CMD_CHANNEL_TODAY, CMD_CHANNEL_TOMORROW
                            )
                        )
            await self._bot.reply_to(message, text)

        @self._bot.message_handler(
            func=lambda m: m.text.startswith(CMD_TO_CHANNEL), chat_types=["private"]
        )
        @except_log
        async def post_from_admin_to_channel(message):
            """
            Управление публикациями на стене
            """
            text = MES.Unknown
            # Только если пользователь существует и администратор
            if user := await self._users.get_user_info(
                message.chat.id, TGNotifier.platform
            ):
                if user["admin"] == True:
                    text_to_channel = message.text.removeprefix(CMD_TO_CHANNEL)
                    try:
                        await self._bot.send_message(self._channel_name, text_to_channel)
                    except Exception as e:
                        text = MES.Post_error.format(e)
                        self._logger.info(f'TG channel posting error: {e}')
                    else:
                        text = MES.Post_success
                        self._logger.debug(text)
            await self._bot.reply_to(message, text)

        @self._bot.message_handler(commands=[CMD_TODAY, CMD_TOMORROW, CMD_YESTERDAY])
        @except_log
        async def slovo_reply_commands(message):
            """
            Обработка команд /today, /tomorrow, /yesterday - показать кнопки
            """
            text = MES.Day_quest
            cmd = message.text.split("@")[0]
        #     # Назначаем кнопки
        #     keyboard = InlineKeyboardMarkup(row_width=1)
        #     button_sing = InlineKeyboardButton(
        #         text=MES.Btn_signs, callback_data=f"{BTN_SIGN}{cmd[1:]}"
        #     )
        #     button_holy = InlineKeyboardButton(
        #         text=MES.Btn_saints, callback_data=f"{BTN_HOLY}{cmd[1:]}"
        #     )
        #     keyboard.add(button_sing, button_holy)
        #     await self._bot.send_message(message.chat.id, text, reply_markup=keyboard)

        # @self._bot.callback_query_handler(
        #     func=lambda call: call.data[:5] in (BTN_SIGN, BTN_HOLY)
        # )
        # @except_log
        # async def slovo_send_by_request(call):
        #     """
        #     Обработка команд /today, /tomorrow, /yesterday - результат нажатия кнопки
        #     """
        #     message = call.message
            # Получаем часовой пояс пользователя
            user = await self._users.get_user_info(message.chat.id, TGNotifier.platform)
            if user is None:
                user = {"timezone": 0}
        #     # Получаем запрашиваемый день
        #     if call.data.endswith(CMD_YESTERDAY):
        #         day = Days.YESTERDAY
        #     elif call.data.endswith(CMD_TOMORROW):
        #         day = Days.TOMMOROW
        #     else:
        #         day = Days.TODAY
        #     # Получаем Слово на день
        #     if call.data.startswith(BTN_SIGN):
        #        text_func = self._ms_producer.make_sign
        #     else:
        #        text_func = self._ms_producer.make_holy
            if cmd == CMD_YESTERDAY:
                day = Days.YESTERDAY
            elif cmd == CMD_TOMORROW:
                day = Days.TOMMOROW
            else:
                day = Days.TODAY
            text = await self._answer_query.execute(user, day)
            parse = "Markdown"
            # Отредактировать сообщение
            # await self._bot.edit_message_text(
            #     text, message.chat.id, message_id=message.message_id, parse_mode=parse
            # )
            await self._bot.send_message(message.chat.id, text, parse_mode=parse)
            self._logger.debug(f"Send Slovo for request of TG user {message.chat.id}")

        @self._bot.message_handler(commands=[CMD_TIMEZONE])
        @except_log
        async def timezone_start_choice(message):
            """
            Обработка команды /timezone - спросить, что делаем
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
                text = MES.Error
            await self._bot.send_message(message.chat.id, text, reply_markup=keyboard)

        @self._bot.callback_query_handler(func=lambda call: call.data == BTN_TZ_CHANGE)
        @except_log
        async def timezone_change(call):
            """
            Обработка команды /timezone - запросить и ожидать ввод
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

        @self._bot.message_handler(commands=[CMD_MAILING])
        @except_log
        async def mailing_start_choice(message):
            """
            Обработка команды /mailing - спросить, что делаем
            """
            text, keyboard = await self._make_mailing_choice(message.chat.id)
            if keyboard:
                text += MES.Mailin_first_quest
            await self._bot.send_message(message.chat.id, text, reply_markup=keyboard)

        @self._bot.callback_query_handler(
            func=lambda call: call.data == BTN_ML_TIME_BACK
        )
        @except_log
        async def mailing_return_to_start_choice(call):
            """
            Обработка команды /mailing - вернуться к главному меню
            """
            message = call.message
            text, keyboard = await self._make_mailing_choice(message.chat.id)
            text += MES.Mailin_first_quest
            await self._bot.edit_message_text(
                text,
                message.chat.id,
                message_id=message.message_id,
                reply_markup=keyboard,
            )

        @self._bot.callback_query_handler(
            func=lambda call: call.data.startswith(BTN_ML_TURN_TO)
        )
        @except_log
        async def mailing_turn(call):
            """
            Обработка команды /mailing - переключить и запросить дальнейшие действия
            """
            message = call.message
            turn_to = True if call.data.endswith(BTN_ON) else False
            if await self._users.set_user_mailing(
                message.chat.id, TGNotifier.platform, turn_to
            ):
                text, keyboard = await self._make_mailing_choice(message.chat.id)
                text += MES.Mailin_second_quest
            else:
                text = MES.Error
                keyboard = None
            await self._bot.edit_message_text(
                text,
                message.chat.id,
                message_id=message.message_id,
                reply_markup=keyboard,
            )

        @self._bot.callback_query_handler(
            func=lambda call: call.data[:13] == BTN_ML_TIME_EDIT
        )
        @except_log
        async def mailing_edit_choice(call):
            """
            Обработка команды /mailing - запросить дальнейшие действия с рассылкой
            """
            message = call.message
            text = message.text[: message.text.rindex("\n")]
            text += MES.Mailing_time_first_quest.format(
                MES.Mailing_time_next
                if call.data[13:] == BTN_ML_TOMORROW
                else MES.Mailing_time_now
            )
            keyboard = InlineKeyboardMarkup(row_width=1)
            button_list = []
            user = await self._users.get_user_info(message.chat.id, TGNotifier.platform)
            if user[call.data[13:]] is None:
                button_list.append(
                    InlineKeyboardButton(
                        text=MES.Btn_on_time,
                        callback_data=f"{BTN_ML_TIME_SET}{BTN_ON}{call.data[13:]}",
                    )
                )
            else:
                button_list.append(
                    InlineKeyboardButton(
                        text=MES.Btn_chn_time,
                        callback_data=f"{BTN_ML_TIME_SET}{BTN_ON}{call.data[13:]}",
                    )
                )
                button_list.append(
                    InlineKeyboardButton(
                        text=MES.Btn_off_time,
                        callback_data=f"{BTN_ML_TIME_SET}{BTN_OFF}{call.data[13:]}",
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

        @self._bot.callback_query_handler(
            func=lambda call: call.data[:16] == f"{BTN_ML_TIME_SET}{BTN_ON}"
        )
        @except_log
        async def mailing_time_change(call):
            """
            Обработка команды /mailing - запросить и ожидать ввод вермя рассылки
            """
            message = call.message
            text = message.text[: message.text.rindex("\n")]
            text += MES.Mailing_time_second_quest.format(
                MES.Mailing_time_next
                if call.data[16:] == BTN_ML_TOMORROW
                else MES.Mailing_time_now
            )
            keyboard = InlineKeyboardMarkup(row_width=1)
            keyboard.add(
                InlineKeyboardButton(text=MES.Btn_undo, callback_data=BTN_CANCEL)
            )
            # Запомнить пользователя
            if call.data[16:] == BTN_ML_TOMORROW:
                change_type = 4
            else:
                change_type = 3
            self._user_inreract[message.chat.id] = {
                "type": change_type,
                "msg": message.message_id,
            }
            await self._bot.edit_message_text(
                text,
                message.chat.id,
                message_id=message.message_id,
                reply_markup=keyboard,
            )

        @self._bot.callback_query_handler(
            func=lambda call: call.data[:17] == f"{BTN_ML_TIME_SET}{BTN_OFF}"
        )
        @except_log
        async def mailing_off_change(call):
            """
            Обработка команды /mailing - отключить рассылку и запросить дальнейшие действия
            """
            message = call.message
            keyboard = None
            if call.data.endswith(BTN_ML_TOMORROW):
                edit_func = self._users.set_user_tomorrow_time
            else:
                edit_func = self._users.set_user_today_time
            if await edit_func(message.chat.id, TGNotifier.platform, None):
                text, keyboard = await self._make_mailing_choice(message.chat.id)
                text += MES.Mailin_second_quest
            else:
                text = MES.Error
                keyboard = None
            await self._bot.edit_message_text(
                text,
                message.chat.id,
                message_id=message.message_id,
                reply_markup=keyboard,
            )

        @self._bot.callback_query_handler(func=lambda call: call.data == BTN_CANCEL)
        @except_log
        async def editing_cancel_edit(call):
            """
            Обработка команды /mailing и /timezone - ничего не менять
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

        @self._bot.message_handler()
        @except_log
        async def over_parse(message):
            """
            Обрабка всего прочего:
            - Проверка на текстовый ввод для /timezone и /mailing;
            - Все остальные случаи.
            """
            # Проверка на текстовый ввод для бота
            user_id = message.chat.id
            if type(self._user_inreract.get(user_id)) is dict:
                # Проверка на команду /timezone - записать часовой пояс
                if self._user_inreract[user_id]["type"] in (1, 2):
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
                        res = await self._users.set_user_timezone(
                            user_id, TGNotifier.platform, timezone
                        )
                        user = await self._users.get_user_info(
                            user_id, TGNotifier.platform
                        )
                        text = MES.TZ_finish
                        text += make_timezone_info(user)
                        await self._bot.send_message(user_id, text)
                        # При старте спросить про рассылку
                        if res and inter_type == 2:
                            text, keyboard = await self._make_mailing_choice(user_id)
                            text = MES.Secon_quest.format(f"/{CMD_MAILING}", text)
                            await self._bot.send_message(
                                user_id, text, reply_markup=keyboard
                            )
                    else:
                        text = MES.TZ_warning
                        await self._bot.send_message(user_id, text)
                # Проверка на команду /mailing - записать время рассылки
                elif self._user_inreract[user_id]["type"] in (3, 4):
                    time = parse_mailing_time(message.text)
                    if time is not None:
                        await self._bot.edit_message_reply_markup(
                            user_id, self._user_inreract[user_id]["msg"], None
                        )
                        if self._user_inreract[user_id]["type"] == 3:
                            edit_func = self._users.set_user_today_time
                        else:
                            edit_func = self._users.set_user_tomorrow_time
                        self._user_inreract.pop(user_id)
                        # Привести Время к UTC из ЧП пользователя
                        user = await self._users.get_user_info(
                            user_id, TGNotifier.platform
                        )
                        time = (time - user["timezone"]) % 24
                        # Записать результаты в БД
                        await edit_func(user_id, TGNotifier.platform, time)
                        text, keyboard = await self._make_mailing_choice(user_id)
                        text += MES.Mailin_second_quest
                        await self._bot.send_message(
                            user_id, text, reply_markup=keyboard
                        )
                    else:
                        text = MES.Mailing_time_warning
                        await self._bot.send_message(user_id, text)
            # Все остальные случаи в личных чатах (не группах)
            elif user_id > 0:
                text = MES.Unknown
                await self._bot.reply_to(message, text)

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
            try:
                await self._bot.send_message(user["id"], user["text"], parse_mode=parse)
            except Exception as e:
                self._logger.info(f"Mailing error for Telegram user {user["id"]}: {e}")
            else:
                self._logger.debug(
                    f"Send mailing to Telegram user {user["id"]}"
                )
            finally:
                limit_count += 1

    @except_log
    async def post_to_channel(self, text: str):
        """
        Опубликовать запись в канале
        """
        parse = "Markdown"
        # Получаем Слово на день и публикуем
        try:
            await self._bot.send_message(self._channel_name, text, parse_mode=parse)
        except Exception as e:
            self._logger.info(f'TG posting error: {e}')
        else:
            self._logger.debug(f'TG channel post OK')

    async def _make_mailing_choice(self, user_id: int):
        """
        Обработка команды /mailing - собрать главное меню для отображения
        """
        text: str
        keyboard = None
        if user := await self._users.get_user_info(user_id, TGNotifier.platform):
            text = (
                MES.Mailing_info
                + make_timezone_info(user)
                + "\n"
                + make_mailing_info(user)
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
                        text=MES.Btn_td_time,
                        callback_data=f"{BTN_ML_TIME_EDIT}{BTN_ML_TODAY}",
                    )
                )
                button_list.append(
                    InlineKeyboardButton(
                        text=MES.Btn_tm_time,
                        callback_data=f"{BTN_ML_TIME_EDIT}{BTN_ML_TOMORROW}",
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
            text = MES.Error
        return text, keyboard
