from enum import Enum
from datetime import datetime, date, datetime, timedelta
from domain.errors import ZeroInDate
import domain.messages as MES


class Days(Enum):
    YESTERDAY = -1
    TODAY = 0
    TOMMOROW = 1
    ERROR = 2


class PlatformType(Enum):
    VK = 0
    TG = 1


CREATION_YEAR = 5508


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
    if time_num not in range(0, 24):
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


def make_mailing_info(user: dict) -> str:
    """
    Напечатать информацию о настройках рассылки пользователя
    """
    # Получаем статус
    if user["mailing"] != 1:
        text = MES.Mailing_info_off
    else:
        tz = user["timezone"]
        if user["today"] is not None:
            time = (user["today"] + tz) % 24
            td = MES.Mailing_info_time_on.format(time, hours_ending(time))
        else:
            td = MES.Mailing_info_time_off
        if user["tomorrow"] is not None:
            time = (user["tomorrow"] + tz) % 24
            tm = MES.Mailing_info_time_on.format(time, hours_ending(time))
        else:
            tm = MES.Mailing_info_time_off
        text = MES.Mailing_info_on.format(td, tm)
    return text


def arab_to_cyril(number: int) -> str:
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
        cyr_number = cyr_number[:-1] + "\u0483" + cyr_number[-1:] + "."
    else:
        cyr_number = cyr_number + "\u0483" + "."
    return cyr_number


def get_creation_year(date_of: date) -> int:
    """
    Вернуть год переданной даты в год от сотворения мира
    """
    sept_new_year = datetime(day=13, month=9, year=date_of.year).date()
    creation = CREATION_YEAR
    if date_of > sept_new_year:
        creation += 1
    return date_of.year + creation


def make_morning_post(
        post_date: date,
        holy: str,
        fasting: str,
        f_type: str,
        saints: tuple
        ) -> str:
    """
    Сформировать пост для утренней рассылки
    """
    slovo = "Сегодня "
    # Пишем гражданские праздники, дни городов

    # Формируем дату по старому стилю и записываем её
    old_date = post_date - timedelta(days=(post_date.year // 100 - post_date.year // 400 - 2))
    ciril_day = arab_to_cyril(old_date.day)
    creation_year = get_creation_year(post_date)
    ciril_creation_year = arab_to_cyril(creation_year)
    slovo += (
        f"*{ciril_day}* ({old_date.day}) *{Ort_Mesyacy[old_date.month]} {ciril_creation_year}* "
        f"({creation_year}) *года от сотворения мира* по старому стилю.\n"
    )

    # Заполняем великие праздники и пост
    if holy:
        slovo += f"\nВеликий праздник - {Znaki[1]} *{holy}*!\n"
    if fasting and f_type:
        slovo += f"\nИдёт {fasting}, {f_type}.\n"

    # Отделяем дни поминования от икон
    saint_slovo = ""
    icon_slovo = ""
    for saint in saints:
        _, s_name, s_sign = saint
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

    # Заполняем мусульманские праздники

    return slovo


def make_evening_post(
        post_date: date,
        day_name: str,
        work: str,
        fasting: str,
        crowning: str,
        holy: str,
        sign: str
        ) -> str:
    """
    Сформировать пост для вечерней рассылки
    """
    slovo = f"Завтра *{day_name}*. "
    if post_date.isoweekday() == 3:
        slovo += "\N{FROG FACE} "

    # Заполняем рабочесть, пост, венчание и великие праздники
    slovo += f"{work} день, "
    if fasting:
        slovo += f"идёт {fasting}, "
    else:
        slovo += "поста нет, "
    slovo += f"{crowning}."
    if holy:
        slovo += f"\nВеликий праздник - *{holy}*!"

    # Записываем приметы
    slovo += "\n\n" + sign

    return slovo


def make_query_answer(
        query_date: date,
        day_name: str,
        work: str,
        fasting: str,
        crowning: str,
        holy: str,
        saints: tuple,
        sign: str
        ) -> str:
    """
    Сформировать сообщение с праздниками и приметами за дату
    """
    slovo = (
        f"{query_date.day} {Ort_Mesyacy[query_date.month]} {query_date.year} года "
    )
    # Пишем гражданские праздники, дни городов

    # Формируем дату по старому стилю и записываем её
    old_date = query_date - timedelta(days=(query_date.year // 100 - query_date.year // 400 - 2))
    ciril_day = arab_to_cyril(old_date.day)
    creation_year = get_creation_year(query_date)
    ciril_creation_year = arab_to_cyril(creation_year)
    slovo += (
        f"*{ciril_day}* ({old_date.day}) *{Ort_Mesyacy[old_date.month]} {ciril_creation_year}* "
        f"({creation_year}) *года от сотворения мира* по старому стилю"
    )
    if holy:
        slovo += f" Великий праздник - *{holy}*!"
    else:
        slovo += "."

    # Заполняем рабочесть, пост, венчание и великие праздники
    slovo += f"\n\n{work} день, "
    if fasting:
        slovo += f"идёт {fasting}, "
    else:
        slovo += "поста нет, "
    slovo += f"{crowning}."

    # Отделяем дни поминования от икон
    saint_slovo = ""
    icon_slovo = ""
    for saint in saints:
        _, s_name, s_sign = saint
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

    # Заполняем мусульманские праздники

    # Записываем приметы

    slovo += f"\n\n*{day_name}*. "
    slovo += "\n\n" + sign

    return slovo