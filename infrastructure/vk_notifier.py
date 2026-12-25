#TODO
#Учесть, что может быть 2 рассылки пользователям и создать общую очередь limit_count

import re
from asyncio import sleep
from logging import Logger

from aiohttp import ClientError as aiohttpErrors
from vkbottle import API, Callback, GroupEventType, Keyboard, Text, VKAPIError
from vkbottle.bot import Bot, MessageEvent, rules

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
CMD_WALL_TIMEZONE = "пояс"
CMD_WALL_SIGN = "приметы"
CMD_WALL_HOLY = "церковные"
CMD_WALL_CIVIL = "гражданские"
CMD_WALL_TYPE = {
    CMD_WALL_SIGN: CONST.CONTENT_SIGN,
    CMD_WALL_HOLY: CONST.CONTENT_HOLY,
    CMD_WALL_CIVIL: CONST.CONTENT_CIVIL,
}
CMD_WALL_TODAY = "cегодня"
CMD_WALL_TOMORROW = "завтра"
CMD_WALL_DAY = {
    CMD_WALL_TODAY: CONST.DAY_TODAY,
    CMD_WALL_TOMORROW: CONST.DAY_TOMORROW,
}
CMD_WALL_STOP = "стоп"
CMD_TODAY = "Сегодня"
CMD_TOMORROW = "Завтра"
CMD_YESTERDAY = "Вчера"
CMD_TIMEZONE = "Часовой пояс"
CMD_MAILING = "Рассылка"
BTN_CANCEL = "editing_cancel"
BTN_TZ_CHANGE = "TZ_change"
BTN_ML_TIME_BACK = "MLNG_back"
BTN_ML_TURN_TO = "MLNG_turn"
BTN_ML_TIME_EDIT = "MLNG_edit"
BTN_ML_TYPE_SIGN = CONST.CONTENT_SIGN
BTN_ML_TYPE_HOLY = CONST.CONTENT_HOLY
BTN_ML_TYPE_CIVIL = CONST.CONTENT_CIVIL
BTN_ML_TYPE = {
    BTN_ML_TYPE_SIGN: MES.Mailing_type_sign,
    BTN_ML_TYPE_HOLY: MES.Mailing_type_holy,
    BTN_ML_TYPE_CIVIL: MES.Mailing_type_civil, 
}
BTN_ML_TODAY = CONST.DAY_TODAY
BTN_ML_TOMORROW = CONST.DAY_TOMORROW
BTN_ML_DAY = {
    BTN_ML_TODAY: MES.Mailing_time_now,
    BTN_ML_TOMORROW: MES.Mailing_time_next,
}
BTN_ML_DAY_SET = "MLNG_day"
BTN_ML_TIME_SET = "MLNG_time"
BTN_ON = "on"
BTN_OFF = "off"

class VKNotifier(Notifier):
    platform = CONST.PlatformType.VK.value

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
            func=lambda m: re.search("|".join(re.escape(w) for w in CMD_START), m.text, re.IGNORECASE) is not None
        ) (self._welcome_send)
        self._bot.on.message(
            func=lambda m: re.search("|".join(re.escape(w) for w in CMD_MENU), m.text, re.IGNORECASE) is not None
        ) (self._help_send)
        self._bot.on.private_message(text=CMD_STAT) (self._stat_send)
        self._bot.on.private_message(func=lambda m: m.text.startswith(CMD_TO_ALL)) (self._send_from_admin_to_all)
        self._bot.on.private_message(func=lambda m: m.text.startswith(CMD_WALL)) (self._wall_edit)
        self._bot.on.private_message(func=lambda m: m.text.startswith(CMD_TO_WALL)) (self._post_from_admin_to_wall)
        self._bot.on.message(
            func=lambda m: re.search(
                    "|".join(re.escape(w) for w in (
                        CMD_TODAY, CMD_TOMORROW, CMD_YESTERDAY, "\N{CALENDAR}", "\N{CRYSTAL BALL}", "\N{HOURGLASS}",)),
                    m.text, re.IGNORECASE
                ) is not None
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
            rules.FuncRule(lambda m: isinstance(m.payload, dict) and m.payload.get("cmd") == BTN_ML_DAY_SET),
        ) (self._mailing_day_select)
        self._bot.on.raw_event(
            GroupEventType.MESSAGE_EVENT,
            MessageEvent,
            rules.FuncRule(
                lambda m: isinstance(m.payload, dict)
                and m.payload.get("cmd") == BTN_ML_TIME_SET
                and m.payload.get("set") in BTN_ML_DAY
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
        Начало работы с ботом, команда CMD_START: оповещение и опрос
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
            mailing = await self._users.get_user_mailings(
                message.peer_id, VKNotifier.platform
            )
            text = MES.Already + "\n" + make_timezone_info(user)
            text += "\n" + make_mailing_info(user, mailing)
            await message.answer(text)

    @except_log
    async def _help_send(self, message):
        """
        Подсказка, команда CMD_HELP: вывод доступных команд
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
                    CMD_WALL, CMD_WALL_TIMEZONE, CMD_WALL_HOLY,
                    CMD_WALL_SIGN, CMD_WALL_CIVIL, CMD_WALL_TODAY,
                    CMD_WALL_TOMORROW, CMD_WALL_STOP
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
        Обработка команды CMD_TO_ALL: рассылка всем пользователям в БД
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
        обработка команды CMD_WALL: управление публикациями на стене
        """
        text = MES.Unknown
        # Только если пользователь существует и администратор
        if (user := await self._users.get_user_info(
            message.peer_id, VKNotifier.platform
        )) and user["admin"] == True:
            subcmds = message.text.removeprefix(CMD_WALL).split()
            wall = await self._users.get_channel_info(
                    VKNotifier.platform
                )
            if wall is None:
                await self._bot.reply_to(message, MES.Wall_Error)
                return
            print(subcmds)
            if len(subcmds) == 0:
                # Только запрос - вернуть настройки
                text = await self._wall_edit_show(wall)
            elif subcmds[0] == CMD_WALL_TIMEZONE:
                # Редактирование часового пояса
                if len(subcmds) == 2:
                    text = await self._wall_edit_timezone(subcmds[1])
                else:
                    text = MES.Post_tz_form_error.format(len(subcmds), ' '.join(subcmds))
            elif subcmds[0] in CMD_WALL_TYPE:
                # Редактирование времени публикации
                if (len(subcmds) == 2 and subcmds[1] == CMD_WALL_STOP) or \
                (len(subcmds) == 3 and subcmds[1] in CMD_WALL_DAY):
                    text = await self._wall_edit_mailing(wall, subcmds)
                else:
                    text = MES.Post_mail_form_error.format(len(subcmds), ' '.join(subcmds))
            else:
                # Ошибка распознавания
                text = (
                    MES.Post_parse_error.format(' '.join(subcmds)) + '\n\n' +
                    MES.Post_help.format(
                        CMD_WALL, CMD_WALL_TIMEZONE, CMD_WALL_HOLY,
                        CMD_WALL_SIGN, CMD_WALL_CIVIL, CMD_WALL_TODAY,
                        CMD_WALL_TOMORROW, CMD_WALL_STOP
                    )
                )
        await message.reply(text)

    async def _wall_edit_show(self, wall_info: dict) -> str:
        tz = wall_info["timezone"]-3
        tz_suf = ""
        if tz < 0:
            tz_suf = f"{tz}"
        elif tz > 0:
            tz_suf = f"+{tz}"
        text = MES.Post_tz.format(tz_suf)
        mailing = await self._users.get_channel_mailings(VKNotifier.platform)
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
        
    async def _wall_edit_timezone(self, value: str) -> str:
        tz = parse_tz(value)
        if tz is None:
            return MES.Post_tz_val_error.format(value)
        timezone = tz + 3
        await self._users.set_channel_timezone(
            VKNotifier.platform,
            timezone
        )
        tz_suf = ""
        if tz < 0:
            tz_suf = f"{tz}"
        if tz > 0:
            tz_suf = f"+{tz}"
        return MES.Post_tz.format(tz_suf)

    async def _wall_edit_mailing(self, wall_info: dict, cmd_list: list):
        if cmd_list[1] == CMD_WALL_STOP:
            day = None
            db_time = None
        else:
            day = CMD_WALL_DAY[cmd_list[1]]
            time = parse_mailing_time(cmd_list[2])
            if time is None:
                return MES.Post_mail_val_error.format(cmd_list[2])
            db_time = (time - wall_info["timezone"]) % 24

        await self._users.set_channel_mailing_time(
            VKNotifier.platform,
            CMD_WALL_TYPE[cmd_list[0]], day, db_time
        )
        mailing = await self._users.get_channel_mailings(VKNotifier.platform)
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
    async def _post_from_admin_to_wall(self, message):
        """
        Обработка команды CMD_TO_WALL: опубликовать текст в стене
        """
        text = MES.Unknown
        # Только если пользователь существует и администратор
        if (user := await self._users.get_user_info(
            message.peer_id, VKNotifier.platform
        )) and user["admin"] == True:
            text_to_wall = message.text.removeprefix(CMD_TO_WALL)
            self._logger.debug("Try to post to VK Wall: %s", text_to_wall)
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
        Обработка команд CMD_TODAY, CMD_TOMORROW, CMD_YESTERDAY: показать информацию о дне
        """
        user_id = message.peer_id
        user = await self._users.get_user_info(user_id, VKNotifier.platform)
        if user is None:
            user = {"timezone": 0}
        # Получаем запрашиваемый день
        if re.search(CMD_YESTERDAY, message.text, re.IGNORECASE) is not None:
            day = CONST.Days.YESTERDAY
        elif re.search(CMD_TOMORROW, message.text, re.IGNORECASE) is not None:
            day = CONST.Days.TOMMOROW
        else:
            day = CONST.Days.TODAY
        text = await self._answer_query.execute(user, day)
        text = self._strip_text(text)
        # Отправить сообщение
        await message.answer(text)
        self._logger.debug(f"Send Slovo for request of VK user {user_id}")

    @except_log
    async def _timezone_start_choice(self, message):
        """
        Обработка команды CMD_TIMEZONE: спросить, что делаем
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
            text = MES.User_Error.format(CMD_START[0])
        await message.answer(text, keyboard=keyboard)

    @except_log
    async def _timezone_change(self, event):
        """
        Обработка команды CMD_TIMEZONE, кнопка BTN_TZ_CHANGE: - запросить и ожидать ввод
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
        Обработка команды CMD_MAILING - спросить, что делаем
        """
        text, keyboard = await self._make_mailing_choice(message.peer_id)
        if keyboard:
            text += MES.Mailin_first_quest
        await message.answer(text, keyboard=keyboard)

    @except_log
    async def _mailing_turn(self, event):
        """
        Обработка команды CMD_MAILING, кнопки BTN_ML_TURN_TO, set BTN_ON/BTN_OFF:
        переключить и запросить дальнейшие действия
        """
        turn_to = event.payload["set"] == BTN_ON
        if await self._users.set_user_mailing(
            event.peer_id, VKNotifier.platform, turn_to
        ):
            text, keyboard = await self._make_mailing_choice(event.peer_id)
            text += MES.Mailin_second_quest
        else:
            text = MES.User_Error.format(CMD_START[0])
            keyboard = None
        await event.edit_message(text, keyboard=keyboard)

    @except_log
    async def _mailing_edit_choice(self, event):
        """
        Обработка команды CMD_MAILING, кнопка BTN_ML_TIME_EDIT, type BTN_ML_TYPE:
        запросить дальнейшие действия с рассылкой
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
        text += MES.Mailing_type_first_quest.format(BTN_ML_TYPE[event.payload["type"]])

        keyboard = Keyboard(inline=True)
        mailing = await self._users.get_user_mailings(event.peer_id, VKNotifier.platform)
        if mailing[event.payload["type"]]["hour_utc"] is None:
            keyboard.add(
                Callback(
                    MES.Btn_on_time,
                    payload={
                        "cmd": BTN_ML_DAY_SET,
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
                        "cmd": BTN_ML_DAY_SET,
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
        Обработка команды CMD_MAILING, кнопки BTN_ML_TIME_BACK: вернуться к главному меню
        """
        if self._user_inreract.get(event.peer_id):
            self._user_inreract.pop(event.peer_id)
        text, keyboard = await self._make_mailing_choice(event.peer_id)
        text += MES.Mailin_first_quest
        await event.edit_message(text, keyboard=keyboard)

    @except_log
    async def _mailing_day_select(self, event):
        """
        Обработка команды CMD_MAILING, кнопка BTN_ML_DAY_SET:
        запросить и ожидать ввод вермя рассылки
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
        text += MES.Mailing_time_first_quest.format(BTN_ML_TYPE[event.payload["type"]])

        keyboard = Keyboard(inline=True)
        keyboard.add(
            Callback(
                MES.Btn_td_time,
                payload={
                    "cmd": BTN_ML_TIME_SET,
                    "type": event.payload["type"],
                    "set": BTN_ML_TODAY,
                },
            )
        )
        keyboard.row()
        keyboard.add(
            Callback(
                MES.Btn_tm_time,
                payload={
                    "cmd": BTN_ML_TIME_SET,
                    "type": event.payload["type"],
                    "set": BTN_ML_TOMORROW,
                },
            )
        )
        keyboard.row()
        keyboard.add(Callback(MES.Btn_back, payload={"cmd": BTN_ML_TIME_BACK}))

        await event.edit_message(text, keyboard=keyboard)

    @except_log
    async def _mailing_time_change(self, event):
        """
        Обработка команды CMD_MAILING, кнопка BTN_ML_TIME_SET, set BTN_ML_DAY:
        запросить и ожидать ввод вермя рассылки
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
            BTN_ML_TYPE[event.payload["type"]], BTN_ML_DAY[event.payload["set"]]
        )

        keyboard = Keyboard(inline=True)
        keyboard.add(Callback(MES.Btn_back, payload={"cmd": BTN_ML_TIME_BACK}))

        # Запомнить пользователя
        self._user_inreract[event.peer_id] = {
            "type": 3,
            "content": event.payload["type"],
            "day": event.payload["set"],
            "msg": event.conversation_message_id,
        }

        await event.edit_message(text, keyboard=keyboard)

    @except_log
    async def _mailing_off_change(self, event):
        """
        Обработка команды CMD_MAILING, кнопка BTN_ML_TIME_SET, set BTN_OFF, type BTN_ML_TYPE:
        отключить рассылку и запросить дальнейшие действия
        """
        keyboard = None
        if await self._users.set_user_mailing_time(
                event.peer_id,
                VKNotifier.platform,
                event.payload["type"],
                None,
                None
        ):
            text, keyboard = await self._make_mailing_choice(event.peer_id)
            text += MES.Mailin_second_quest
        else:
            text = MES.User_Error.format('/'+CMD_START)
            keyboard = None
        await event.edit_message(text, keyboard=keyboard)

    @except_log
    async def _editing_cancel_edit(self, event):
        """
        Обработка команды BTN_CANCEL:
        ничего не менять, прекратить диалог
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
            if self._user_inreract[user_id].get("type") in (1, 2, 3):
                # Ввод часового пояса (командой или при старте)
                if self._user_inreract[user_id]["type"] in (1, 2):
                    await self._timezone_parse(message, user_id)
                    return
                # Проверка на команду /mailing - записать время рассылки
                elif self._user_inreract[user_id]["type"] == 3:
                    await self._mailing_parse(message, user_id)
                    return
            else:
                self._user_inreract.pop(user_id)
        # В личных чатах (не группах)
        elif user_id < 2000000000:
            # Ответ админа или обратная связь
            admins = await self._users.get_admins(VKNotifier.platform)
            if message.reply_message is not None and user_id in admins:
                await self._handle_admin_reply(message, user_id)
                return
            # Обратная связь (любое текстовое сообщение)
            if admins and message.text:
                await self._handle_feedback(message, user_id, admins)
                return
            # Все остальные случаи
            text = MES.Unknown
            await message.reply(text)

    async def _timezone_parse(self, message, user_id):
        if user := await self._users.get_user_info(user_id, VKNotifier.platform):
            # Распознать число со знаком и проврить вхождение в интервал
            tz_num = parse_tz(message.text)
            if tz_num is not None:
                # Убрать кнопку отмены и очистить хранилище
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
                await self._users.set_user_timezone(
                    user_id, VKNotifier.platform, timezone
                )

                user = await self._users.get_user_info(
                    user_id, VKNotifier.platform
                )
                text = MES.TZ_finish
                text += make_timezone_info(user)
                await message.answer(text)

                # При старте спросить про рассылку
                if inter_type == 2:
                    text, keyboard = await self._make_mailing_choice(user_id)
                    text = MES.Secon_quest.format(
                        "\N{ENVELOPE}" + CMD_MAILING, text
                    )
                    await message.answer(text, keyboard=keyboard)
            else:
                text = MES.TZ_warning
                await message.answer(text)
        else:
            self._user_inreract.pop(user_id)
            await self._bot.api.messages.edit(
                peer_id=user_id,
                message=message.text,
                conversation_message_id=self._user_inreract[user_id]["msg"],
                keyboard=None,
            )
            await message.answer(user_id, MES.User_Error.format('/'+CMD_START))

    async def _mailing_parse(self, message, user_id):
        if user := await self._users.get_user_info(user_id, VKNotifier.platform):
            time = parse_mailing_time(message.text)
            if time is not None:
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
                selected_type = self._user_inreract[user_id]["content"]
                selected_day =  self._user_inreract[user_id]["day"]
                self._user_inreract.pop(user_id)

                # Привести Время к UTC и записать результаты в БД
                time = (time - user["timezone"]) % 24
                if await self._users.set_user_mailing_time(
                    user_id,
                    VKNotifier.platform,
                    selected_type,
                    selected_day,
                    time
                ):
                    text, keyboard = await self._make_mailing_choice(user_id)
                    text += MES.Mailin_second_quest
                else:
                    text, keyboard = (MES.Update_Error, None)
                await message.answer(text, keyboard=keyboard)
            else:
                text = MES.Mailing_time_warning
                await message.answer(text)
        else:
            self._user_inreract.pop(user_id)
            await self._bot.api.messages.edit(
                peer_id=user_id,
                message=message.text,
                conversation_message_id=self._user_inreract[user_id]["msg"],
                keyboard=None,
            )
            await message.answer(user_id, MES.User_Error.format('/'+CMD_START))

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
                    message = MES.Feedback_to_admin.format(f"https://vk.com/id{user_id}") \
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
        if len(text):
            # Получаем Слово на день и публикуем
            text = self._strip_text(text)
            await self._bot.api.wall.post(
                            message=text,
                            from_group=True,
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
            mailing = await self._users.get_user_mailings(user_id, VKNotifier.platform)
            text = (
                MES.Mailing_info
                + make_timezone_info(user)
                + "\n"
                + make_mailing_info(user, mailing)
            )
            keyboard = Keyboard(inline=True)
            if user["mailing"] != 1:
                keyboard.add(
                    Callback(MES.Btn_on, payload={"cmd": BTN_ML_TURN_TO, "set": BTN_ON})
                )
            else:
                keyboard.add(
                    Callback(
                        MES.Btn_sing_type,
                        payload={"cmd": BTN_ML_TIME_EDIT, "type": BTN_ML_TYPE_SIGN},
                    )
                )
                keyboard.row()
                keyboard.add(
                    Callback(
                        MES.Btn_saint_type,
                        payload={"cmd": BTN_ML_TIME_EDIT, "type": BTN_ML_TYPE_HOLY},
                    )
                )
                keyboard.row()
                keyboard.add(
                    Callback(
                        MES.Btn_civil_type,
                        payload={"cmd": BTN_ML_TIME_EDIT, "type": BTN_ML_TYPE_CIVIL},
                    )
                )
                keyboard.row()
                keyboard.add(
                    Callback(MES.Btn_off, payload={"cmd": BTN_ML_TURN_TO, "set": BTN_OFF})
                )
            keyboard.row()
            keyboard.add(Callback(MES.Btn_nothing, payload={"cmd": BTN_CANCEL}))
        else:
            text = MES.User_Error.format(CMD_START[0])
        return text, keyboard

    def _strip_text(self, text: str) -> str:
        if text is None: return ""
        return text.replace("_", "").replace("*", "")
