from datetime import date, timedelta

from dateutil import easter

CREATION_YEAR = 5508


def get_easter(year: int) -> date:
    return easter.easter(year, easter.EASTER_ORTHODOX)


def _calendar_offset(check_date: date) -> int:
    if check_date > date(1582, 10, 4):
        return check_date.year // 100 - check_date.year // 400 - 2
    else:
        return 0


def julian_to_gregorian(j_date: date) -> date:
    offset = _calendar_offset(j_date)
    return j_date + timedelta(days=offset)


def gregorian_to_julian(g_date: date) -> date:
    offset = _calendar_offset(g_date)
    return g_date - timedelta(days=offset)


def get_creation_year(date_of: date) -> int:
    """
    Вернуть год переданной даты в год от сотворения мира
    """
    sept_new_year = date(day=13, month=9, year=date_of.year)
    creation = CREATION_YEAR
    if date_of > sept_new_year:
        creation += 1
    return date_of.year + creation


def get_fasting_detailed(day_date: date) -> int:
    """
    Узнать, выпадает ли день на многодневный или однодневный пост.
    """
    # Получить Пасху
    cur_year = day_date.year
    f_easter = get_easter(cur_year)
    # Определить пост
    if day_date < date(year=cur_year, month=1, day=2):
        # усиленный Рождественский пост
        return 8
    elif day_date > date(year=cur_year, month=1, day=1) and day_date < date(
        year=cur_year, month=1, day=7
    ):
        # предпраздненство Рождества
        return 9
    elif (f_easter - day_date).days in range(42, 49):
        # Великий Пост, первая седмица
        return 1
    elif (f_easter - day_date).days in range(14, 42):
        # Великий Пост, вторая-пятая седмицы
        return 2
    elif (f_easter - day_date).days in range(7, 14):
        # Великий Пост, вербная седмицы
        return 3
    elif (f_easter - day_date).days in range(1, 7):
        # Великий Пост, страстная седмица
        return 4
    elif (day_date - f_easter).days > 56 and day_date < date(
        year=cur_year, month=7, day=13
    ):
        # Апостольский пост
        return 5
    elif day_date > date(year=cur_year, month=8, day=13) and day_date < date(
        year=cur_year, month=8, day=28
    ):
        # Успенский пост
        return 6
    elif day_date > date(year=cur_year, month=11, day=27) and day_date < date(
        year=cur_year, month=12, day=20
    ):
        # Рождественский пост
        return 7
    elif day_date > date(year=cur_year, month=12, day=19):
        # усиленный Рождественский пост
        return 8
    elif day_date == date(year=cur_year, month=1, day=18):
        # Крещенский сочельник
        return 10
    elif day_date == date(year=cur_year, month=9, day=11):
        # Усекновение главы Иоанна Предтечи
        return 11
    elif day_date == date(year=cur_year, month=9, day=27):
        # Воздвижение Креста Господня
        return 12
    elif (f_easter - day_date).days in range(56, 63):
        #  Седьмица о блудном сыне
        return -1
    elif day_date > date(year=cur_year, month=1, day=6) and day_date < date(
        year=cur_year, month=1, day=18
    ):
        # Святки
        return -2
    elif (f_easter - day_date).days in range(63, 70):
        #  Седьмица мытаря и фарисея
        return -3
    elif (f_easter - day_date).days in range(49, 56):
        # Сырная седьмица
        return -4
    elif (day_date - f_easter).days in range(1, 8):
        # Светлая седьмица
        return -5
    elif (day_date - f_easter).days in range(50, 57):
        # Троицкая седьмица
        return -6
    else:
        # Нет поста
        return 0


def get_fasting(day_date: date) -> int:
    fasting = get_fasting_detailed(day_date)
    if fasting in (1, 2, 3, 4):
        # Великий пост
        return 1
    elif fasting == 5:
        # Апостольский пост
        return 2
    elif fasting == 6:
        # Успенский пост
        return 3
    elif fasting in (7, 8, 9):
        # Рождественский пост
        return 4
    elif fasting == 10:
        # Крещенский сочельник
        return 5
    elif fasting == 11:
        # Усекновение главы Иоанна Предтечи
        return 6
    elif fasting == 12:
        # Воздвижение Креста Господня
        return 7
    elif fasting > -2 and day_date.isoweekday() == 3:
        # воспоминание предательства Иудой Христа
        return 8
    elif fasting > -2 and day_date.isoweekday() == 5:
        # память крестных страданий и смерти Спасителя
        return 9
    else:
        return fasting


def get_g_holyday(day_date: date) -> int:
    """
    Узнать, выпадает ли день на Пасху, Великие праздники или Посты
    """
    # Получить Пасху
    cur_year = day_date.year
    f_easter = get_easter(cur_year)
    if day_date == f_easter:
        # Пасха
        return 1
    elif day_date == date(year=cur_year, month=1, day=7):
        # Рождество
        return 2
    elif day_date == date(year=cur_year, month=1, day=19):
        # Крещение Господне
        return 3
    elif day_date == date(year=cur_year, month=8, day=19):
        # Преображение Господне
        return 4
    elif day_date == date(year=cur_year, month=9, day=27):
        # Воздвижение Креста Господня
        return 5
    elif (f_easter - day_date).days == 7:
        # Вход Господень в Иерусалим
        return 6
    elif (day_date - f_easter).days == 39:
        # Вознесение Господне
        return 7
    elif (day_date - f_easter).days == 49:
        # Пятидесятница (День Святой Троицы)
        return 8
    elif day_date == date(year=cur_year, month=9, day=21):
        # Рождество Пресвятой Богородицы
        return 9
    elif day_date == date(year=cur_year, month=12, day=4):
        # Введение во Храм Пресвятой Богородицы
        return 10
    elif day_date == date(year=cur_year, month=4, day=7):
        # Благовещение Пресвятой Богородицы
        return 11
    elif day_date == date(year=cur_year, month=2, day=15):
        # Сретение Господне
        return 12
    elif day_date == date(year=cur_year, month=8, day=28):
        # Успение Пресвятой Богородицы
        return 13
    elif day_date == date(year=cur_year, month=10, day=14):
        # Покров Пресвятой Богородицы
        return 14
    elif day_date == date(year=cur_year, month=1, day=14):
        # Обрезание Спасителя по плоти
        return 15
    elif day_date == date(year=cur_year, month=7, day=7):
        # Рождество Иоанна Крестителя
        return 16
    elif day_date == date(year=cur_year, month=7, day=12):
        # Память свв. Апостолов Петра и Павла
        return 17
    elif day_date == date(year=cur_year, month=9, day=11):
        # Усекновение главы Иоанна Крестителя
        return 18
    else:
        # Нет праздников
        return 0


def get_fasting_type(day_date: date) -> int:
    """
    Степени поста:
        0 - без поста
        1 - без мяса
        2 - рыба
        3 - с маслом
        4 - без масла
        5 - сухоядение
        6 - воздержание
    """
    cur_year = day_date.year
    fasting = get_fasting_detailed(day_date)
    holyday = get_g_holyday(day_date)
    f_easter = get_easter(cur_year)
    if fasting == 1:
        if day_date.isoweekday() in (1, 2):
            return 6
        elif day_date.isoweekday() in (3, 4, 5):
            return 5
        else:
            return 3
    elif fasting == 2:
        if holyday == 11:
            return 2
        if day_date.isoweekday() in (1, 3, 5):
            return 5
        elif day_date.isoweekday() in (2, 4):
            return 4
        else:
            return 3
    elif fasting == 3:
        if holyday == 11 or day_date.isoweekday() == 7:
            return 2
        if day_date.isoweekday() in (3, 5):
            return 5
        elif day_date.isoweekday() in (1, 2, 4):
            return 4
        else:
            return 3
    elif fasting == 4:
        if day_date.isoweekday() == 5:
            return 6
        if day_date.isoweekday() == 3:
            return 5
        elif day_date.isoweekday() in (1, 2, 4):
            return 4
        else:
            return 3
    elif fasting == 5:
        if day_date == date(year=cur_year, month=7, day=12):
            if day_date.isoweekday() in (3, 5):
                return 2
            else:
                return 0
        if day_date.isoweekday() in (1, 3, 5):
            return 4
        elif day_date.isoweekday() in (2, 4):
            return 3
        else:
            return 2
    elif fasting == 6:
        if day_date == date(year=cur_year, month=8, day=28):
            if day_date.isoweekday() in (3, 5):
                return 2
            else:
                return 0
        if holyday == 4:
            return 2
        elif day_date.isoweekday() in (1, 3, 5):
            return 5
        elif day_date.isoweekday() in (2, 4):
            return 4
        else:
            return 3
    elif fasting == 7:
        if holyday:
            return 2
        elif day_date.isoweekday() in (1, 3, 5):
            return 3
        else:
            return 2
    elif fasting == 8:
        if holyday:
            return 2
        elif day_date.isoweekday() in (1, 3, 5):
            return 4
        elif day_date.isoweekday() in (2, 4):
            return 3
        else:
            return 2
    elif fasting == 9:
        if day_date.isoweekday() in (1, 3, 5):
            return 5
        elif day_date.isoweekday() in (2, 4):
            return 4
        else:
            return 3
    elif fasting in (10, 11, 12):
        return 3
    elif fasting == -4:
        return 1
    elif fasting < -2:
        return 0
    elif day_date.isoweekday() in (3, 5):
        if holyday or ((day_date - f_easter).days > 7 and 
                       (day_date - f_easter).days < 50):
            # Великие праздники или весенний мясоед
            return 2
        else:
            return 4
    else:
        return 0


def get_crowning(day_date: date) -> int:
    """
    0 - венчание не совершается
    1 - венчание возможно
    2 - венчание не желательно
    """
    if day_date.isoweekday() == 6:
        # На кануне малой пасхи
        return 0
    fasting = get_fasting(day_date)
    eve_fasting = get_fasting(day_date + timedelta(days=1))
    holyday = get_g_holyday(day_date)
    eve_holyday = get_g_holyday(day_date + timedelta(days=1))
    if fasting in range(1, 8):
        # Во время многодневных и строгих однодневных постов
        return 0
    elif eve_fasting in range(6, 10):
        # На кануне однодневных постов
        return 0
    elif fasting in (-2, -4, -5):
        # Святки, Сырная, Светлая седьмицы
        return 0
    elif holyday == 1 or eve_holyday:
        # Пасха или канун великих праздников
        return 0
    elif fasting < 0:
        # Мытаря и фарисея, О блудном сыне, Троицкая седьмица
        return 2
    elif holyday:
        # Во время великих праздников
        return 2
    else:
        return 1
