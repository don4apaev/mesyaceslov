#TODO
#Учесть, что может быть 2 рассылки пользователям и создать общую очередь limit_count

import re
from asyncio import sleep
from logging import Logger

from aiohttp import ClientError as aiohttpErrors
from vkbottle import API, Callback, GroupEventType, Keyboard, Text, VKAPIError
from vkbottle.bot import Bot, MessageEvent, rules

import domain.messages as MES
from application.answer_query import AnswerQuery
from domain.models import (
    Days,
    PlatformType,
    hours_ending,
    make_mailing_info,
    make_timezone_info,
    parse_mailing_time,
    parse_tz,
)
from domain.ports import Notifier, UserRepo
from infrastructure.decorators import except_log
from infrastructure.feedback_cooldown import FeedbackCooldown

CMD_START = ("Начать", "Start")
CMD_HELP = "Помощь"
CMD_MENU = (
    CMD_HELP,
    "Meню",
    "Help",
    "\N{CIRCLED INFORMATION SOURCE}",
)
CMD_STAT = ("стат", "stat")
CMD_TO_ALL = "рассылка: "
CMD_TO_WALL = "опубликовать: "
CMD_WALL = "стена"
CMD_WALL_TIMEZONE = " пояс "
CMD_WALL_TODAY = " cегодня "
CMD_WALL_TOMORROW = " завтра "
CMD_TODAY = "Сегодня"
CMD_TOMORROW = "Завтра"
CMD_YESTERDAY = "Вчера"
CMD_TIMEZONE = "Часовой пояс"
CMD_MAILING = "Рассылка"
BTN_CANCEL = "editing_cancel"
BTN_SIGN = "sign"
BTN_HOLY = "holy"
BTN_TZ_CHANGE = "TZ_change"
BTN_ML_TIME_BACK = "MLNG_back"
BTN_ML_TURN_TO = "MLNG_turn"
BTN_ML_TIME_EDIT = "MLNG_edit"
BTN_ML_TODAY = "today"
BTN_ML_TOMORROW = "tomorrow"
BTN_ML_TIME_SET = "MLNG_time"
BTN_ON = "on"
BTN_OFF = "off"

class VKNotifier(Notifier):
    platform = PlatformType.VK.value

    def __init__(self,
            bot_token: str,
            api_token: str,
            group_id: int, 
            users: UserRepo,
            answer_query: AnswerQuery,
            logger: Logger):
        self._bot = Bot(token=bot_token)
        self._api = API(api_token)
        self._group_id = group_id
        self._users = users
        self._answer_query = answer_query
        self._logger = logger  
        self._user_inreract: dict[int, dict] = {}
        self._feedback_cooldown = FeedbackCooldown(60)

        self._bot.on.message(
            func=lambda m: m.text.capitalize().endswith(CMD_START) or m.text.capitalize().startswith(CMD_START)
        ) (self._welcome_send)
        self._bot.on.message(
            func=lambda m: m.text.capitalize().endswith(CMD_MENU) or m.text.capitalize().startswith(CMD_MENU)
        ) (self._help_send)
        self._bot.on.private_message(text=CMD_STAT) (self._stat_send)
        self._bot.on.private_message(func=lambda m: m.text.startswith(CMD_TO_ALL)) (self._send_from_admin_to_all)
        self._bot.on.private_message(func=lambda m: m.text.startswith(CMD_WALL)) (self._wall_edit)
        self._bot.on.private_message(func=lambda m: m.text.startswith(CMD_TO_WALL)) (self._post_from_admin_to_wall)
        self._bot.on.message(
            func=lambda m: m.text.capitalize().endswith((CMD_TODAY, CMD_TOMORROW, CMD_YESTERDAY))
            or m.text.capitalize().startswith(
                (
                    "\N{CALENDAR}",
                    CMD_TODAY,
                    "\N{CRYSTAL BALL}",
                    CMD_TOMORROW,
                    "\N{HOURGLASS}",
                    CMD_YESTERDAY,
                )
            )
        ) (self._slovo_reply_commands)
        self._bot.on.message(
            func=lambda m: m.text.endswith(CMD_TIMEZONE)
            or m.text.startswith(("\N{GLOBE WITH MERIDIANS}", CMD_TIMEZONE))
        ) (self._timezone_start_choice)
        self._bot.on.raw_event(
            GroupEventType.MESSAGE_EVENT,
            MessageEvent,
            rules.PayloadRule({"cmd": BTN_TZ_CHANGE}),
        ) (self._timezone_change)
        self._bot.on.message(
            func=lambda m: m.text.endswith(CMD_MAILING)
            or m.text.startswith(("\N{ENVELOPE}", CMD_MAILING))
        ) (self._mailing_start_choice)
        self._bot.on.raw_event(
            GroupEventType.MESSAGE_EVENT,
            MessageEvent,
            rules.FuncRule(lambda m: isinstance(m.payload, dict) and m.payload.get("cmd") == BTN_ML_TURN_TO),
        ) (self._mailing_turn)
        self._bot.on.raw_event(
            GroupEventType.MESSAGE_EVENT,
            MessageEvent,
            rules.FuncRule(lambda m: isinstance(m.payload, dict) and m.payload.get("cmd") == BTN_ML_TIME_EDIT),
        ) (self._mailing_edit_choice)
        self._bot.on.raw_event(
            GroupEventType.MESSAGE_EVENT,
            MessageEvent,
            rules.PayloadRule({"cmd": BTN_ML_TIME_BACK}),
        ) (self._mailing_return_to_start_choice)
        self._bot.on.raw_event(
            GroupEventType.MESSAGE_EVENT,
            MessageEvent,
            rules.FuncRule(
                lambda m: isinstance(m.payload, dict)
                and m.payload.get("cmd") == BTN_ML_TIME_SET
                and m.payload.get("set") == BTN_ON
            ),
        ) (self._mailing_time_change)
        self._bot.on.raw_event(
            GroupEventType.MESSAGE_EVENT,
            MessageEvent,
            rules.FuncRule(
                lambda m: isinstance(m.payload, dict)
                and m.payload.get("cmd") == BTN_ML_TIME_SET
                and m.payload.get("set") == BTN_OFF
            ),
        ) (self._mailing_off_change)
        self._bot.on.raw_event(
            GroupEventType.MESSAGE_EVENT,
            MessageEvent,
            rules.PayloadRule({"cmd": BTN_CANCEL}),
        ) (self._editing_cancel_edit)
        self._bot.on.message() (self._over_parse)

    @except_log
    async def _welcome_send(self, message):
        """
        Начало работы с ботом: оповещение и опрос
        """
        self._logger.info(f"New VK user {message.peer_id}")
        if await self._users.add_user(message.peer_id, VKNotifier.platform):
            if message.peer_id < 2000000000:
                keyboard = Keyboard(one_time=False)
            else:
                keyboard = Keyboard(one_time=True)
            self._add_menu_buttons(keyboard)
            await message.answer(
                MES.Hello_to.format(CMD_TODAY, CMD_YESTERDAY, CMD_TOMORROW),
                keyboard=keyboard,
            )
            keyboard = Keyboard(inline=True)
            keyboard.add(Callback(MES.Btn_as_is, payload={"cmd": BTN_CANCEL}))
            repl = await message.answer(
                MES.First_quest.format("\N{GLOBE WITH MERIDIANS}" + CMD_TIMEZONE),
                keyboard=keyboard,
            )
            self._user_inreract[message.peer_id] = {
                "type": 2,
                "msg": repl.conversation_message_id,
            }
        else:
            user = await self._users.get_user_info(
                message.peer_id, VKNotifier.platform
            )
            text = MES.Already + "\n" + make_timezone_info(user)
            text += "\n" + make_mailing_info(user)
            await message.answer(text)

    @except_log
    async def _help_send(self, message):
        """
        Подсказка - вывод доступных команд
        """
        if message.peer_id < 2000000000:
            keyboard = Keyboard(one_time=False)
        else:
            keyboard = Keyboard(one_time=True)
        self._add_menu_buttons(keyboard)
        await message.answer(
            MES.Help.format(
                "\N{HOURGLASS}" + CMD_YESTERDAY,
                "\N{CALENDAR}" + CMD_TODAY,
                "\N{CRYSTAL BALL}" + CMD_TOMORROW,
                "\N{ENVELOPE}" + CMD_MAILING,
                "\N{GLOBE WITH MERIDIANS}" + CMD_TIMEZONE,
            ),
            keyboard=keyboard,
        )
        if (user := await self._users.get_user_info(
            message.peer_id, VKNotifier.platform
        )) and user["admin"] == True:
            await message.answer(
                MES.Admin_help.format(
                    " или ".join([f"\"{cmd}\"" for cmd in CMD_STAT]),
                    CMD_TO_ALL, CMD_TO_WALL
                ) + '\n\n' + MES.Post_help.format(
                    CMD_WALL, CMD_WALL_TIMEZONE, 
                    CMD_WALL_TODAY, CMD_WALL_TOMORROW
                )
            )

    @except_log
    async def _stat_send(self, message):
        """
        Статистика по боту
        """
        text = MES.Unknown
        # Только если пользователь существует и администратор
        if (user := await self._users.get_user_info(
            message.peer_id, VKNotifier.platform
        )) and user["admin"] == True:
            all_users = await self._users.get_users(VKNotifier.platform)
            p_count, g_count = [0, 0], [0, 0]
            for u in all_users:
                if u["id"] < 2000000000:
                    counter = p_count
                else:
                    counter = g_count
                counter[0] += 1
                if u["mailing"]:
                    counter[1] += 1
            text = MES.Statistic.format(
                p_count[0], p_count[1], g_count[0], g_count[1]
            )
        await message.reply(text)

    @except_log
    async def _send_from_admin_to_all(self, message):
        """
        Статистика по боту
        """
        text = MES.Unknown
        # Только если пользователь существует и администратор
        if (user := await self._users.get_user_info(
            message.peer_id, VKNotifier.platform
        )) and user["admin"] == True:
            text_to_all = message.text.removeprefix(CMD_TO_ALL)
            all_users = await self._users.get_users(VKNotifier.platform)
            bad = []
            ok = 0
            limit_count = 0
            for u in all_users:
                if limit_count == 20:
                    await sleep(1)
                    limit_count = 0
                try:
                    await self._bot.api.messages.send(
                        peer_ids=u["id"], random_id=0, message=text_to_all
                    )
                except (VKAPIError, aiohttpErrors) as e:
                    bad.append(str(u["id"]))
                    self._logger.info(
                        f"Broadcast error for VK user {u['id']}: {e}"
                    )
                else:
                    ok += 1
                    self._logger.debug(f"Send broadcast to VK user {u['id']}")
                finally:
                    limit_count += 1
            text = MES.Broadcast_ok.format(ok)
            if len(bad):
                text += MES.Broadcast_bad.format(len(bad), ', '.join(bad))
        await message.reply(text)

    @except_log
    async def _wall_edit(self, message):
        """
        Управление публикациями на стене
        """
        text = MES.Unknown
        # Только если пользователь существует и администратор
        if (user := await self._users.get_user_info(
            message.peer_id, VKNotifier.platform
        )) and user["admin"] == True:
            subcmd = message.text.removeprefix(CMD_WALL)
            wall = await self._users.get_channel_info(
                    VKNotifier.platform
                )
            if wall is None:
                await self._bot.reply_to(message, MES.Wall_Error)
                return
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
            elif subcmd.startswith(CMD_WALL_TIMEZONE):
                # Редактирование часового пояса
                val = subcmd.removeprefix(CMD_WALL_TIMEZONE)
                tz = parse_tz(val)
                if tz is None:
                    text = MES.Post_tz_error.format(val)
                else:
                    timezone = tz + 3
                    await self._users.set_channel_timezone(
                        VKNotifier.platform,
                        timezone
                    )
                    if tz < 0:
                        tz_suf = f"{tz}."
                    if tz > 0:
                        tz_suf = f"+{tz}."
                    else:
                        tz_suf = "."
                    text = MES.Post_tz.format(tz_suf)
            elif subcmd.startswith(CMD_WALL_TODAY):
                # Редактирование публикации святых на сегодня
                val = subcmd.removeprefix(CMD_WALL_TODAY)
                time = parse_mailing_time(val)
                if time is None:
                    db_time = time
                else:
                    db_time = (time - wall["timezone"]) % 24
                await self._users.set_channel_today_time(
                    VKNotifier.platform,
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
            elif subcmd.startswith(CMD_WALL_TOMORROW):
                # Редактирование публикации святых на сегодня
                val = subcmd.removeprefix(CMD_WALL_TOMORROW)
                time = parse_mailing_time(val)
                if time is None:
                    db_time = time
                else:
                    db_time = (time - wall["timezone"]) % 24
                await self._users.set_channel_tomorrow_time(
                    VKNotifier.platform,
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
                        CMD_WALL, CMD_WALL_TIMEZONE, 
                        CMD_WALL_TODAY, CMD_WALL_TOMORROW
                    )
                )
        await message.reply(text)

    @except_log
    async def _post_from_admin_to_wall(self, message):
        """
        Управление публикациями на стене
        """
        text = MES.Unknown
        # Только если пользователь существует и администратор
        if (user := await self._users.get_user_info(
            message.peer_id, VKNotifier.platform
        )) and user["admin"] == True:
            # text_to_wall = message.text.removeprefix(CMD_TO_WALL)
            # try:
            #     await self._bot.api.wall.post(
            #         message=text_to_wall,
            #         from_group=1,
            #         owner_id=self._group_id
            #     )
            # except (VKAPIError, aiohttpErrors) as e:
            #     text = MES.Post_error.format(e)
            #     self._logger.info(f'VK wall posting error: {e}')
            # else:
            #     text = MES.Post_success
            #     self._logger.debug(text)
            text = "Пост на стену временно не работает"
        await message.reply(text)

    @except_log
    async def _slovo_reply_commands(self, message):
        """
        Обработка команд Вчера, Сегодня, Завтра - показать кнопки
        """
        text = MES.Day_quest
    #     if message.text.capitalize().find(CMD_YESTERDAY) >= 0:
    #         cmd = CMD_YESTERDAY
    #     elif message.text.capitalize().find(CMD_TOMORROW) >= 0:
    #         cmd = CMD_TOMORROW
    #     else:
    #         cmd = CMD_TODAY
    #     # Назначаем кнопки
    #     keyboard = Keyboard(inline=True)
    #     keyboard.add(Callback(MES.Btn_signs, payload={"cmd": BTN_SIGN, "day": cmd}))
    #     keyboard.row()
    #     keyboard.add(Callback(MES.Btn_saints, payload={"cmd": BTN_HOLY, "day": cmd}))
    #     await message.answer(text, keyboard=keyboard)

    # @self._bot.on.raw_event(
    #     GroupEventType.MESSAGE_EVENT,
    #     MessageEvent,
    #     rules.FuncRule(lambda m: m.payload.get("cmd") in (BTN_SIGN, BTN_HOLY)),
    # )
    # @except_log
    # async def slovo_send_by_request(event):
    #     """
    #     Обработка команд /today, /tomorrow, /yesterday - результат нажатия кнопки
    #     """
    #     # Получаем часовой пояс пользователя
    #     user = await self._users.get_user_info(event.user_id, VKNotifier.platform)
        user_id = message.peer_id
        user = await self._users.get_user_info(user_id, VKNotifier.platform)
        if user is None:
            user = {"timezone": 0}
    #     # Получаем запрашиваемый день
    #     if event.payload["day"] == CMD_YESTERDAY:
    #         day = Days.YESTERDAY
    #     elif event.payload["day"] == CMD_TOMORROW:
    #         day = Days.TOMMOROW
    #     else:
    #         day = Days.TODAY
    #     # Получаем Слово на день
    #     if event.payload["cmd"] == BTN_SIGN:
    #         text_func = self._ms_producer.make_sign
    #     else:
    #         text_func = self._ms_producer.make_holy

        if message.text.capitalize().find(CMD_YESTERDAY) >= 0:
            day = Days.YESTERDAY
        elif message.text.capitalize().find(CMD_TOMORROW) >= 0:
            day = Days.TOMMOROW
        else:
            day = Days.TODAY
        text = await self._answer_query.execute(user, day)
        text = self._strip_text(text)
        # Отредактировать сообщение
        # await event.edit_message(text)
        await message.answer(text)
        self._logger.debug(f"Send Slovo for request of VK user {user_id}")

    @except_log
    async def _timezone_start_choice(self, message):
        """
        Обработка команды /timezone - спросить, что делаем
        """
        keyboard = None
        if user := await self._users.get_user_info(
            message.peer_id, VKNotifier.platform
        ):
            text = MES.TZ_promt
            text += make_timezone_info(user)
            text += MES.TZ_quest
            keyboard = Keyboard(inline=True)
            keyboard.add(Callback(MES.Btn_change, payload={"cmd": BTN_TZ_CHANGE}))
            keyboard.add(Callback(MES.Btn_nothing, payload={"cmd": BTN_CANCEL}))
        else:
            text = MES.Error
        await message.answer(text, keyboard=keyboard)

    @except_log
    async def _timezone_change(self, event):
        """
        Обработка команды /timezone - запросить и ожидать ввод
        """
        message = (
            await self._bot.api.request(
                "messages.getByConversationMessageId",
                {
                    "peer_id": event.peer_id,
                    "conversation_message_ids": event.conversation_message_id,
                },
            )
        )["response"]["items"][0]
        text = message["text"][: message["text"].rindex("\n")]
        text += MES.TZ_quest
        keyboard = Keyboard(inline=True)
        keyboard.add(Callback(MES.Btn_undo, payload={"cmd": BTN_CANCEL}))
        # Запомнить пользователя
        self._user_inreract[event.peer_id] = {
            "type": 1,
            "msg": event.conversation_message_id,
        }
        await event.edit_message(text, keyboard=keyboard)

    @except_log
    async def _mailing_start_choice(self, message):
        """
        Обработка команды /mailing - спросить, что делаем
        """
        text, keyboard = await self._make_mailing_choice(message.peer_id)
        if keyboard:
            text += MES.Mailin_first_quest
        await message.answer(text, keyboard=keyboard)

    @except_log
    async def _mailing_turn(self, event):
        """
        Обработка команды /mailing - переключить и запросить дальнейшие действия
        """
        turn_to = event.payload["set"] == BTN_ON
        if await self._users.set_user_mailing(
            event.peer_id, VKNotifier.platform, turn_to
        ):
            text, keyboard = await self._make_mailing_choice(event.peer_id)
            text += MES.Mailin_second_quest
        else:
            text = MES.Error
            keyboard = None
        await event.edit_message(text, keyboard=keyboard)

    @except_log
    async def _mailing_edit_choice(self, event):
        """event.peer_id
        Обработка команды /mailing - запросить дальнейшие действия с рассылкой
        """
        message = (
            await self._bot.api.request(
                "messages.getByConversationMessageId",
                {
                    "peer_id": event.peer_id,
                    "conversation_message_ids": event.conversation_message_id,
                },
            )
        )["response"]["items"][0]
        text = message["text"][: message["text"].rindex("\n")]
        text += MES.Mailing_time_first_quest.format(
            MES.Mailing_time_next
            if event.payload["type"] == BTN_ML_TOMORROW
            else MES.Mailing_time_now
        )
        keyboard = Keyboard(inline=True)
        user = await self._users.get_user_info(event.peer_id, VKNotifier.platform)
        if user[event.payload["type"]] is None:
            keyboard.add(
                Callback(
                    MES.Btn_on_time,
                    payload={
                        "cmd": BTN_ML_TIME_SET,
                        "type": event.payload["type"],
                        "set": BTN_ON,
                    },
                )
            )
        else:
            keyboard.add(
                Callback(
                    MES.Btn_chn_time,
                    payload={
                        "cmd": BTN_ML_TIME_SET,
                        "type": event.payload["type"],
                        "set": BTN_ON,
                    },
                )
            )
            keyboard.row()
            keyboard.add(
                Callback(
                    MES.Btn_off_time,
                    payload={
                        "cmd": BTN_ML_TIME_SET,
                        "type": event.payload["type"],
                        "set": BTN_OFF,
                    },
                )
            )
        keyboard.row()
        keyboard.add(Callback(MES.Btn_back, payload={"cmd": BTN_ML_TIME_BACK}))
        await event.edit_message(text, keyboard=keyboard)

    @except_log
    async def _mailing_return_to_start_choice(self, event):
        """
        Обработка команды /mailing - вернуться к главному меню
        """
        text, keyboard = await self._make_mailing_choice(event.peer_id)
        text += MES.Mailin_first_quest
        await event.edit_message(text, keyboard=keyboard)

    @except_log
    async def _mailing_time_change(self, event):
        """
        Обработка команды /mailing - запросить и ожидать ввод вермя рассылки
        """
        message = (
            await self._bot.api.request(
                "messages.getByConversationMessageId",
                {
                    "peer_id": event.peer_id,
                    "conversation_message_ids": event.conversation_message_id,
                },
            )
        )["response"]["items"][0]
        text = message["text"][: message["text"].rindex("\n")]
        text += MES.Mailing_time_second_quest.format(
            MES.Mailing_time_next
            if event.payload["type"] == BTN_ML_TOMORROW
            else MES.Mailing_time_now
        )
        keyboard = Keyboard(inline=True)
        keyboard.add(Callback(MES.Btn_undo, payload={"cmd": BTN_CANCEL}))
        # Запомнить пользователя
        if event.payload["type"] == BTN_ML_TOMORROW:
            change_type = 4
        else:
            change_type = 3
        self._user_inreract[event.peer_id] = {
            "type": change_type,
            "msg": event.conversation_message_id,
        }
        await event.edit_message(text, keyboard=keyboard)

    @except_log
    async def _mailing_off_change(self, event):
        """
        Обработка команды /mailing - отключить рассылку и запросить дальнейшие действия
        """
        keyboard = None
        if event.payload["type"] == BTN_ML_TOMORROW:
            edit_func = self._users.set_user_tomorrow_time
        else:
            edit_func = self._users.set_user_today_time
        if await edit_func(event.peer_id, VKNotifier.platform, None):
            text, keyboard = await self._make_mailing_choice(event.peer_id)
            text += MES.Mailin_second_quest
        else:
            text = MES.Error
            keyboard = None
        await event.edit_message(text, keyboard=keyboard)

    @except_log
    async def _editing_cancel_edit(self, event):
        """
        Обработка команды /mailing и /timezone - ничего не менять
        """
        message = (
            await self._bot.api.request(
                "messages.getByConversationMessageId",
                {
                    "peer_id": event.peer_id,
                    "conversation_message_ids": event.conversation_message_id,
                },
            )
        )["response"]["items"][0]
        if type(self._user_inreract.get(event.peer_id)) is dict:
            inter_type = self._user_inreract[event.peer_id]["type"]
            self._user_inreract.pop(event.peer_id)
        else:
            inter_type = None
        # Отредактировать сообщение - удалить часть с вопросом и кнопки
        text = message["text"][: message["text"].rindex("\n")]
        await event.edit_message(text)
        # При старте спросить про рассылку
        if inter_type == 2:
            text, keyboard = await self._make_mailing_choice(event.peer_id)
            text = MES.Secon_quest.format("\N{ENVELOPE}" + CMD_MAILING, text)
            await event.send_message(text, keyboard=keyboard)

    @except_log
    async def _over_parse(self, message):
            """
            Обрабка всего прочего:
            - Проверка на текстовый ввод для /timezone и /mailing;
            - Все остальные случаи.
            """
            # Проверка на текстовый ввод для бота
            user_id = message.peer_id
            if type(self._user_inreract.get(user_id)) is dict:
                # Проверка на команду /timezone - записать часовой пояс
                if self._user_inreract[user_id]["type"] in (1, 2):
                    await self._timezone_parse(message, user_id)
                # Проверка на команду /mailing - записать время рассылки
                elif self._user_inreract[user_id]["type"] in (3, 4):
                    await self._mailing_parse(message, user_id)
                return
            # Ответ админа или обратная связь
            admins = await self._users.get_admins(VKNotifier.platform)
            if message.reply_message is not None and user_id in admins:
                await self._handle_admin_reply(message, user_id)
                return
            # Обратная связь (любое текстовое сообщение)
            if admins and message.text:
                await self._handle_feedback(message, user_id, admins)
                return
            # Все остальные случаи в личных чатах (не группах)
            elif user_id < 2000000000:
                text = MES.Unknown
                await message.reply(text)

    async def _timezone_parse(self, message, user_id):
        # Распознать число со знаком и проврить вхождение в интервал
        tz_num = parse_tz(message.text)
        if tz_num is not None:
            # Убрать кнопку отмены и очистить хранилище
            if message.peer_id < 2000000000:
                prev_m = (
                    await self._bot.api.request(
                        "messages.getByConversationMessageId",
                        {
                            "peer_id": user_id,
                            "conversation_message_ids": self._user_inreract[
                                user_id
                            ]["msg"],
                        },
                    )
                )["response"]["items"][0]
                await self._bot.api.messages.edit(
                    peer_id=user_id,
                    message=prev_m["text"],
                    message_id=prev_m["id"],
                    keyboard=None,
                )
            inter_type = self._user_inreract[user_id]["type"]
            self._user_inreract.pop(user_id)
            # Привести ЧП к UTC из МСК и записать результаты в БД
            timezone = tz_num + 3
            res = await self._users.set_user_timezone(
                user_id, VKNotifier.platform, timezone
            )
            user = await self._users.get_user_info(
                user_id, VKNotifier.platform
            )
            if user is None:
                await self._bot.send_message(user_id, MES.Error)
            text = MES.TZ_finish
            text += make_timezone_info(user)
            await message.answer(text)
            # При старте спросить про рассылку
            if res and inter_type == 2:
                text, keyboard = await self._make_mailing_choice(user_id)
                text = MES.Secon_quest.format(
                    "\N{ENVELOPE}" + CMD_MAILING, text
                )
                await message.answer(text, keyboard=keyboard)
        else:
            text = MES.TZ_warning
            await message.answer(text)

    async def _mailing_parse(self, message, user_id):
        time = parse_mailing_time(message.text)
        if time is not None:
            if message.peer_id < 2000000000:
                prev_m = (
                    await self._bot.api.request(
                        "messages.getByConversationMessageId",
                        {
                            "peer_id": user_id,
                            "conversation_message_ids": self._user_inreract[
                                user_id
                            ]["msg"],
                        },
                    )
                )["response"]["items"][0]
                await self._bot.api.messages.edit(
                    peer_id=user_id,
                    message=prev_m["text"],
                    message_id=prev_m["id"],
                    keyboard=None,
                )
            if self._user_inreract[user_id]["type"] == 3:
                edit_func = self._users.set_user_today_time
            else:
                edit_func = self._users.set_user_tomorrow_time
            self._user_inreract.pop(user_id)
            # Привести Время к UTC из ЧП пользователя
            user = await self._users.get_user_info(
                user_id, VKNotifier.platform
            )
            if user is None:
                await self._bot.send_message(user_id, MES.Error)
            time = (time - user["timezone"]) % 24
            # Записать результаты в БД
            await edit_func(user_id, VKNotifier.platform, time)
            text, keyboard = await self._make_mailing_choice(user_id)
            text += MES.Mailin_second_quest
            await message.answer(text, keyboard=keyboard)
        else:
            text = MES.Mailing_time_warning
            await message.answer(text)

    async def _handle_admin_reply(self, message, user_id):
        """
        Если админ отвечает на пересланное — отправить пользователю
        """
        replied = message.reply_message
        if replied is None or replied.text is None or\
        not replied.text.startswith(MES.FEEDBACK_MARKER):
            await message.reply(MES.Feedback_answer_unknown)
            return
        if (m := re.search(r"chat_id:\s*https://vk\.com/id(-?\d+)", replied.text)) is None:
            await message.reply(MES.Feedback_answer_unknown)
            return
        target_chat = int(m.group(1))
        try:
            await self._bot.api.messages.send(
                peer_id=target_chat,
                message=f"Ответ администратора:\n{message.text}",
                random_id=0
            )
        except (VKAPIError, aiohttpErrors) as e:
            self._logger.info(f"Admin reply error to {target_chat}: {e}")
            await message.reply(MES.Feedback_answer_fail)
        else:
            await message.reply(MES.Feedback_answer_ok)

    async def _handle_feedback(self, message, user_id, admins):
        """
        Переслать сообщение пользователя/группы всем админам.
        """
        ok, remaining = self._feedback_cooldown.check_and_update(user_id)
        if not ok:
            await message.reply(MES.Feedback_cooldown.format(remaining))
            return

        sent = 0
        for admin_id in admins:
            try:
                await self._bot.api.messages.send(
                    peer_ids = admin_id,
                    message = MES.Feedback_to_admin.format(f"https://vk.com/id{user_id}", 
                                        '👥 из группы' if user_id > 2000000000 else '📩 из лички') \
                            + f":\n\n{message.text}",
                    random_id=0
                )
            except (VKAPIError, aiohttpErrors) as e:
                self._logger.info(f"Feedback forward error to {admin_id}: {e}")
                continue
            sent += 1

        if sent:
            await message.reply(MES.Feedback_ok)
        else:
            await message.reply(MES.Feedback_fail)

    def poll(self):
        """
        Вернуть асинхронную функцию бесконечного опроса бота
        """
        async def run_polling():
            async for event in self._bot.polling.listen():
                for update in event["updates"]:
                    await self._bot.router.route(update, self._bot.polling.api)

        return run_polling()

    @except_log
    async def send_mailing(self, users: tuple[dict]):
        """
        Отправить сообщение с рассылкой
        """
        
        # Получаем Слово на день и отправить сообщение
        limit_count = 0
        for user in users:
            if limit_count == 20:
                await sleep(1)
                limit_count = 0
            try:
                await self._bot.api.messages.send(
                    peer_ids=user["id"], random_id=0, message=self._strip_text(user["text"])
                )
            except (VKAPIError, aiohttpErrors) as e:
                self._logger.info(f"Mailing error for VK user {user['id']}: {e}")
            else:
                self._logger.debug(
                    f"Send mailing to VK user {user['id']}"
                )
            finally:
                limit_count += 1

    @except_log
    async def post_to_channel(self, text: str):
        """
        Опубликовать запись на стене
        """
        if False:#len(text):
            # Получаем Слово на день и публикуем
            text = self._strip_text(text)
            await self._bot.api.wall.post(
                            message=text,
                            from_group=1,
                            owner_id=self._group_id
                        )
            self._logger.debug('VK wall post OK')

    def _add_menu_buttons(self, keyboard):
        keyboard.add(Text("\N{HOURGLASS}" + CMD_YESTERDAY))
        keyboard.add(Text("\N{CALENDAR}" + CMD_TODAY))
        keyboard.add(Text("\N{CRYSTAL BALL}" + CMD_TOMORROW))
        keyboard.row()
        keyboard.add(Text("\N{GLOBE WITH MERIDIANS}" + CMD_TIMEZONE))
        keyboard.row()
        keyboard.add(Text("\N{ENVELOPE}" + CMD_MAILING))
        keyboard.row()
        keyboard.add(Text("\N{CIRCLED INFORMATION SOURCE}" + CMD_HELP))

    async def _make_mailing_choice(self, user_id: int):
        """
        Обработка команды /mailing - собрать главное меню для отображения
        """
        text: str
        keyboard = None
        if user := await self._users.get_user_info(user_id, VKNotifier.platform):
            text = (
                MES.Mailing_info
                + make_timezone_info(user)
                + "\n"
                + make_mailing_info(user)
            )
            keyboard = Keyboard(inline=True)
            if user["mailing"] != 1:
                keyboard.add(
                    Callback(MES.Btn_on, payload={"cmd": BTN_ML_TURN_TO, "set": BTN_ON})
                )
            else:
                keyboard.add(
                    Callback(
                        MES.Btn_td_time,
                        payload={"cmd": BTN_ML_TIME_EDIT, "type": BTN_ML_TODAY},
                    )
                )
                keyboard.row()
                keyboard.add(
                    Callback(
                        MES.Btn_tm_time,
                        payload={"cmd": BTN_ML_TIME_EDIT, "type": BTN_ML_TOMORROW},
                    )
                )
                keyboard.row()
                keyboard.add(
                    Callback(MES.Btn_off, payload={"cmd": BTN_ML_TURN_TO, "set": BTN_OFF})
                )
            keyboard.row()
            keyboard.add(Callback(MES.Btn_nothing, payload={"cmd": BTN_CANCEL}))
        else:
            text = MES.Error
        return text, keyboard

    def _strip_text(self, text: str) -> str:
        if text is None: return ""
        return text.replace("_", "").replace("*", "")
