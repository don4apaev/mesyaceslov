from datetime import date

import domain.constants as CONST
import domain.messages as MES
from domain.calendar import get_creation_year, gregorian_to_julian
from domain.errors import ZeroInDate

Cyril_numbers = {
    0: "",
    1: "а",
    2: "в",
    3: "г",
    4: "д",
    5: "є",
    6: "ѕ",
    7: "з",
    8: "и",
    9: "ѳ",
    10: "і",
    20: "к",
    30: "л",
    40: "м",
    50: "н",
    60: "ѯ",
    70: "ѻ",
    80: "п",
    90: "ч",
    100: "р",
    200: "с",
    300: "т",
    400: "у",
    500: "ф",
    600: "х",
    700: "ѱ",
    800: "ѡ",
    900: "ц",
}

Ort_Mesyacy = {
    1: "января",
    2: "февраля",
    3: "марта",
    4: "апреля",
    5: "мая",
    6: "июня",
    7: "июля",
    8: "августа",
    9: "сентября",
    10: "октября",
    11: "ноября",
    12: "декабря",
}

Slav_Daysname = {
    1: "понедельник",
    2: "вторник",
    3: "среда\N{FROG FACE}",
    4: "четверг",
    5: "пятница",
    6: "суббота",
    7: "воскресенье",
}

Znaki = {
    0: "\N{EIGHT POINTED BLACK STAR}",
    1: "\N{CIRCLED CROSS POMMEE}",
    2: "\N{CROSS POMMEE WITH HALF-CIRCLE BELOW}",
    3: "\N{CROSS POMMEE}",
    4: "\N{NOTCHED LEFT SEMICIRCLE WITH THREE DOTS}",
    5: "\N{NOTCHED RIGHT SEMICIRCLE WITH THREE DOTS}",
    6: "\N{BLACK CIRCLE}",
}


def hours_ending(hour: int) -> str:
    """
    Вернуть окончание для слова "час" в зависимости от числа
    """
    if hour == 1:
        return ""
    elif hour in range(2, 4):
        return "а"
    else:
        return "ов"


def parse_mailing_time(time_str: str) -> int | None:
    """
    Распознать записать время рассылки и проверить вхождение в интервал
    """
    time_num: int
    if time_str.isdigit():
        time_num = int(time_str)
    else:
        return None
    if time_num not in range(24):
        return None
    return time_num


def parse_tz(tz_str: str) -> int | None:
    """
    Распознать часовой пояс и проверить вхождение в интервал
    """
    tz_num: int
    if not tz_str:
        return None
    if tz_str[0] == "-" and tz_str[1:].isdigit():
        tz_num = int(tz_str[1:]) * -1
    elif tz_str[0] == "+" and tz_str[1:].isdigit():
        tz_num = int(tz_str[1:])
    elif tz_str.isdigit():
        tz_num = int(tz_str)
    else:
        return None
    if tz_num not in range(-15, 9):
        return None
    return tz_num


def make_timezone_info(user: dict) -> str:
    """
    Сформировать информацию о часовом поясе пользователя относительно МСК
    """
    # Часовой пояс к МСК
    timezone = user["timezone"] - 3
    if timezone < 0:
        tz = f"{timezone}"
    elif timezone > 0:
        tz = f"+{timezone}"
    else:
        tz = ""
    return MES.TZ_info.format(tz)


def make_mailing_info(user: dict, mailing: dict) -> str:
    """
    Напечатать информацию о настройках рассылки пользователя
    """
    # Получаем статус
    if user["mailing"] != 1:
        text = MES.Mailing_info_off
    else:
        tz = user["timezone"]
        mail_inf = ""
        for cont_type in CONST.CONTENT_TYPES:
            if mailing[cont_type]["hour_utc"] is not None:
                time = (mailing[cont_type]["hour_utc"] + tz) % 24
                mail_inf += MES.Mailing_info_time_on.format(
                    mailing[cont_type]["content_type"],
                    mailing[cont_type]["day_type"],
                    time,
                    hours_ending(time)
                )
            else:
                mail_inf += MES.Mailing_info_time_off.format(
                                mailing[cont_type]["content_type"])
        text = MES.Mailing_info_on.format(mail_inf)
    return text


def _arab_to_cyril(number: int) -> str:
    """
    Перевести целочисленное значение арабскими цифрами в кириллическую запись
    """
    # Проверяем на допустимость
    if number < 1:
        raise ZeroInDate("Zero or negative number")
    if number > 999999:
        raise ZeroInDate("Number is too large")
    # Разбиваем на цифры
    cyr_number = ""
    num_tuple = []
    while number:
        num_tuple.append(number % 10)
        number = number // 10
    # Обрабатываем всё, что меньше 1000
    mult = 1
    for digit in num_tuple[:3]:
        if digit * mult == 10:
            cyr_number = cyr_number + Cyril_numbers[digit * mult]
        else:
            cyr_number = Cyril_numbers[digit * mult] + cyr_number
        mult *= 10
    # Обрабатываем всё, что осталось
    mult = 1
    for digit in num_tuple[3:]:
        if digit * mult == 10:
            cyr_number = cyr_number + "҂" + Cyril_numbers[digit * mult]
        else:
            cyr_number = "҂" + Cyril_numbers[digit * mult] + cyr_number
        mult *= 10
    # Добавляем титло
    if len(cyr_number) > 1:
        cyr_number = cyr_number[:-1] + "\u0483" + cyr_number[-1:]
    else:
        cyr_number = cyr_number + "\u0483"
    return cyr_number


def make_saints_post(
        day_type: CONST.Days,
        post_date: date,
        holy: str,
        crowning: str,
        fasting: str,
        f_type: str,
        saints: tuple,
        ) -> str:
    """
    Сформировать пост для рассылки с церковными праздниками
    """
    if day_type == CONST.Days.YESTERDAY:
        slovo = "Вчера "
    elif day_type == CONST.Days.TOMMOROW:
        slovo = "Завтра "
    else:
        slovo = "Сегодня "

    # Формируем дату по старому стилю и записываем её
    old_date = gregorian_to_julian(post_date)
    ciril_day = _arab_to_cyril(old_date.day)
    creation_year = get_creation_year(post_date)
    ciril_creation_year = _arab_to_cyril(creation_year)
    slovo += (
        f"*{ciril_day}* ({old_date.day}) *{Ort_Mesyacy[old_date.month]} {ciril_creation_year}* "
        f"({creation_year}) *года от сотворения мира* по старому стилю.\n"
    )

    # Заполняем великие праздники и пост
    if holy:
        slovo += f"\nВеликий праздник - {Znaki[1]} *{holy}*!\n"
    slovo += "\n"
    if fasting and f_type:
        slovo += f"Идёт {fasting}, {f_type}. "
    slovo += f"{crowning.capitalize()}.\n"

    # Отделяем дни поминования от икон
    saint_slovo = ""
    icon_slovo = ""
    for saint in saints:
        s_name, s_sign = saint
        if s_sign == 0:
            icon_slovo += "\n" + Znaki[s_sign] + " " + s_name
        elif s_sign is None:
            saint_slovo += "\n" + Znaki[6] + " " + s_name
        elif s_sign != 1:
            saint_slovo += "\n" + Znaki[s_sign] + " " + s_name
    if len(saint_slovo):
        slovo += "\nДень памяти:" + saint_slovo
    if len(icon_slovo):
        slovo += "\n\nПрославляются иконы Божей Матери:" + icon_slovo

    return slovo


def make_sign_post(
        day_type: CONST.Days,
        day_name: str,
        holy: str,
        sign: str,
        ) -> str:
    """
    Сформировать пост для рассылки с приметами
    """
    if day_type == CONST.Days.YESTERDAY:
        slovo = "Вчера "
    elif day_type == CONST.Days.TOMMOROW:
        slovo = "Завтра "
    else:
        slovo = "Сегодня "
    slovo += f"*{day_name}*."
    # Заполняем великие праздники
    if holy:
        slovo += f"\n\nВеликий праздник - *{holy}*!"

    # Записываем имя дня и приметы
    slovo += "\n\n" + sign

    return slovo


def make_civil_post(
        day_type: CONST.Days,
        post_date: date,
        work: str,
        civils: tuple,
        ) -> str:
    """
    Сформировать пост для рассылки с гражданскими праздниками
    """
    if day_type == CONST.Days.YESTERDAY:
        slovo = "Вчера "
    elif day_type == CONST.Days.TOMMOROW:
        slovo = "Завтра "
    else:
        slovo = "Сегодня "
    # Заполняем рабочесть, и гражданские праздники, если есть
    slovo += f"{Slav_Daysname[post_date.isoweekday()].capitalize()}, {work} день.\n"
    if civils:
        slovo += "\nОтмечаются: "
        for civil in civils:
            c_type, name = civil
            if c_type:
                slovo += "\n" + Znaki[6] + " " + c_type + ": " + name
            else:
                slovo += "\n" + Znaki[6] + " " + name
    else:
        slovo += "\nВ этот день ничего не отмечается."
    
    return slovo
        

def make_query_answer(
        query_date: date,
        day_name: str,
        work: str,
        fasting: str,
        crowning: str,
        holy: str,
        saints: tuple,
        civils: tuple,
        sign: str
        ) -> str:
    """
    Сформировать сообщение с праздниками и приметами за дату
    """
    # Формируем дату по нововму и старому стилю и записываем
    slovo = (
        f"{Slav_Daysname[query_date.isoweekday()].capitalize()}, "
        f"{query_date.day} {Ort_Mesyacy[query_date.month]} {query_date.year} года или "
    )
    old_date = gregorian_to_julian(query_date)
    ciril_day = _arab_to_cyril(old_date.day)
    creation_year = get_creation_year(query_date)
    ciril_creation_year = _arab_to_cyril(creation_year)
    slovo += (
        f"*{ciril_day}* ({old_date.day}) *{Ort_Mesyacy[old_date.month]} {ciril_creation_year}* "
        f"({creation_year}) *года от сотворения мира* по старому стилю"
    )
    if holy:
        slovo += f" Великий праздник - *{holy}*!"
    else:
        slovo += "."

    # Заполняем рабочесть, и гражданские праздники, если есть
    slovo += f"\n\n{work.capitalize()} день."
    if civils:
        for civil in civils:
            c_type, name = civil
            if c_type:
                slovo += "\n" + Znaki[6] + " " + c_type + ": " + name
            else:
                slovo += "\n" + Znaki[6] + " " + name

    # Заполняем пост и венчание
    slovo += "\n\n"
    if fasting:
        slovo += f"Идёт {fasting}, "
    else:
        slovo += "Поста нет, "
    slovo += f"{crowning}.\n"
    # Отделяем дни поминования от икон
    saint_slovo = ""
    icon_slovo = ""
    for saint in saints:
        s_name, s_sign = saint
        if s_sign == 0:
            icon_slovo += "\n" + Znaki[s_sign] + " " + s_name
        elif s_sign is None:
            saint_slovo += "\n" + Znaki[6] + " " + s_name
        elif s_sign != 1:
            saint_slovo += "\n" + Znaki[s_sign] + " " + s_name
    if len(saint_slovo):
        slovo += "\nДень памяти:" + saint_slovo
    if len(icon_slovo):
        slovo += "\n\nПрославляются иконы Божей Матери:" + icon_slovo

    # Записываем приметы
    slovo += f"\n\n*{day_name}*. "
    slovo += "\n\n" + sign

    return slovo