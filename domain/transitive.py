from datetime import date, timedelta

from domain.calendar import get_easter, gregorian_to_julian, julian_to_gregorian


def _weekday_after(
    year: int, month: int, day: int, isoweekday: int,
    stay_on: bool = False, move_by: int = 0,
) -> date:
    """
    Return `isoweekday` date after `count_data`.
    if `stay_on` and `count_data` is `isoweekday` - return it ;
    if `move_by` and `count_data` is `isoweekday` -
        return `count_data` + `move_by`.
    """
    count_data = julian_to_gregorian(date(year, month, day))
    if count_data.isoweekday() == isoweekday:
        if move_by:
            return count_data + timedelta(days=move_by)
        if stay_on:
            return count_data
    offset = (isoweekday - count_data.isoweekday()) % 7
    if offset == 0:
        offset = 7
    return count_data + timedelta(days=offset)


def _sunday_before(
    year: int, month: int, day: int, stay_on: bool = False
) -> date:
    """
    Return sunday date before `count_data`.
    if `stay_on` and `count_data` is sunday - return it.
    """
    count_data = julian_to_gregorian(date(year, month, day))
    offset = count_data.isoweekday() % 7
    if offset == 0:
        if stay_on:
            # count_data.isoweekday() == sunday
            return count_data
        offset = 7
    return count_data - timedelta(days=offset)


def _nearest_sunday(year: int, month: int, day: int) -> date:
    """
    Return nearest sunday date to `count_data`.
    if `count_data` is sunday - return it;
    if is in (monday-wednesday) - return sunday before;
    if is in (thursday-saturday) - return after.
    """
    count_data = julian_to_gregorian(date(year, month, day))
    wd = count_data.isoweekday()
    if wd == 7:
        return count_data
    elif wd <= 3:
        return count_data - timedelta(days=wd)
    else:
        return count_data + timedelta(days=7 - wd)

def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """
    Return N iso-weekday) of month.
    """
    if n == 0:
        raise ValueError("For \"nth_weekday\" rule \"n\" mast be not 0")
    if n > 0:
        first = date(year, month, 1)
        offset = (weekday - first.isoweekday()) % 7
        return first + timedelta(days=offset + (n - 1) * 7)
    else:
        # Начинаем с последнего дня месяца
        if month == 12:
            last = date(year, 12, 31)
        else:
            last = date(year, month + 1, 1) - timedelta(days=1)
        offset = (last.isoweekday() - weekday) % 7
        return last - timedelta(days=offset + 7 * abs(n + 1))

def apply_rule(rule_name: str, params: dict, year: int) -> date:
    """
    Вычислить григорианскую дату по правилу и параметрам.
    """
    if rule_name == "easter_offset":
        rule_g_date = get_easter(year) + timedelta(days=params["offset"])
    elif rule_name == "weekday_after":
        rule_g_date = _weekday_after(
            year,
            isoweekday=params["weekday"],
            month=params["month"],
            day=params["day"],
            stay_on=params.get("stay_on", False),
            move_by=params.get("move_by", 0),
        )
    elif rule_name == "nearest_sunday":
        rule_g_date = _nearest_sunday(
            year,
            month=params["month"],
            day=params["day"],
        )
    elif rule_name == "sunday_before":
        rule_g_date = _sunday_before(
            year,
            month=params["month"],
            day=params["day"],
            stay_on=params.get("stay_on", False),
        )
    elif rule_name == "leap_year":
        if year % 4 == 0:
            rule_g_date = julian_to_gregorian(date(year, 2, 29))
        else:
            rule_g_date = julian_to_gregorian(date(year, 2, 28))
    elif rule_name == "nth_weekday":
        rule_g_date = _nth_weekday(
            year,
            month=params["month"],
            weekday=params["weekday"],
            n=params["n"],
        )
    elif rule_name == "day_offset":
        rule_g_date = date(year, 1, 1) + timedelta(days=params["offset"]-1)
    else:
        raise ValueError(f"Unknown rule: {rule_name}")
    return rule_g_date


def update_transitive_dates(year: int, events: list[dict], in_julian: bool) -> list[tuple[int, date]]:
    """
    events: [{"id":int, "rule_name":str, "params":dict}]
    return: [(id[int], j_date[date])]
    """
    result = []
    for ev in events:
        date = apply_rule(ev["rule_name"], ev["params"], year)
        if in_julian: date = gregorian_to_julian(date)
        result.append((ev["id"], date))
    return result
