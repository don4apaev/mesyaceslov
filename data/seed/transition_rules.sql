INSERT INTO transition_rules (id, name, description) VALUES
    (1, 'easter_offset', 'Пасха + N дней'),
    (2, 'weekday_after', 'Первый weekday после даты (stay_on, move_by)'),
    (3, 'nearest_sunday', 'Ближайшее воскресенье к дате'),
    (4, 'sunday_before', 'Воскресенье до даты (stay_on)'),
    (5, 'leap_year', 'Переходящие в високосный год'),
    (6, 'nth_weekday', 'день недели в N-ую неделю'),
    (7, 'day_offset', 'N дней с начала года');
