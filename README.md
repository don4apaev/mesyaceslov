# Месяцеслов

Проект реализует бота для Telegram и VK, который ежедневно выполняет рассылку по подписавшимся пользователям, а так же делает размещение в группе/канале с информацией о дне согласно месяцеслову.

Источники:
- Некрылова, А.Ф. Русский традиционный календарь на каждый день и для каждого дома. - СПб.: Азбука-классика, 2007.

## Установка

Приложение предполагает исполнение в виртуальной среде uv:

```console
# apt install git
# apt install pipx
# adduser --system --group --disabled-password mesyaceslov
# mkdir -p /opt/mesyaceslov/.local/
# chown -R mesyaceslov:mesyaceslov /opt/mesyaceslov/
# sudo -u mesyaceslov -s

$ cd /opt/mesyaceslov
$ git clone https://github.com/don4apaev/mesyaceslov.git .
$ env PIPX_HOME=/opt/mesyaceslov/.local/ PIPX_BIN_DIR=/opt/mesyaceslov/.local/bin pipx install uv
$ mkdir -p .cache/uv
$ env UV_CACHE_DIR=.cache/uv/ .local/bin/uv sync
```

## Запуск

Приложение использует информацию из переменных окружения:
- `VK_BOT_MS_TOKEN` - токен бота для VK;
- `VK_API_MS_TOKEN` и `VK_MS_GROUP_ID` - токен и ID группы в VK;
- `TG_MS_TOKEN` - токен бота в Telegram (он же используется для управления каналом);
- `TG_MS_CHANNEL` - имя канала в Telegram.

При первом запуске создаются файлы баз данных пользователей `users.db` и праздников `mesyaceslov.db`.
В таблице `users` в базе `users.db` надо вручную указать админа, выставив ему поле `admin` в `True`.
Для настройки времени публикации в группе\канале используется запись с `id` 0, и соответствующим `type`. Эти записи создаются только при наличии соответсвующих переменных окружения.

```
$ env TG_MS_TOKEN="1:some_token" TG_MS_CHANNEL="@channel_name" VK_BOT_MS_TOKEN="some_token_2" VK_API_MS_TOKEN="some_token_3" VK_MS_GROUP_ID=1 UV_CACHE_DIR=.cache/ .local/bin/uv run python -m entrypoints.main
```