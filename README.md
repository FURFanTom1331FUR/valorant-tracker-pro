# Valorant Tracker Pro

Локальное приложение для отслеживания матчей и статистики в Valorant с игровым оверлеем. Сервер написан на Python, интерфейс — на HTML, CSS и JavaScript. Данные хранятся на компьютере пользователя в SQLite.

## Возможности

- Подключение аккаунта через запущенный Riot Client в Windows или через ключ HenrikDev API.
- История матчей, статистика по агентам, картам и оружию, изменение ранга и учёт игровых сессий.
- Профиль игрока: любимые агенты, сильные стороны и диаграмма навыков.
- Просмотр статистики союзников и соперников.
- Разбор матчей по раундам, заметки и рекомендации после победы или поражения.
- Внешний оверлей Windows, открываемый горячими клавишами **Shift+Tab**, **Alt+O** или **F8**. Показывает статистику игроков при загрузке карты, данные во время матча и итоги игры. Используйте режим игры «оконный без рамки».
- Демонстрационный режим для знакомства с приложением без подключения аккаунта.

Оверлей работает как отдельное окно и не внедряется в процесс игры.

## Установка и запуск

Нужен **Python 3.10 или новее**. Полная функциональность, включая подключение к Riot Client и оверлей, рассчитана на Windows. Для отдельного окна приложения и оверлея используется Microsoft Edge.

Windows (PowerShell):

```powershell
git clone https://github.com/FURFanTom1331FUR/valorant-tracker-pro.git
cd valorant-tracker-pro
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe launcher.pyw
```

Запуск без консоли: `.\.venv\Scripts\pythonw.exe launcher.pyw`.

Запуск только сервера (интерфейс открывается в браузере):

```powershell
.\.venv\Scripts\python.exe server.py
```

Linux / macOS — сервер и интерфейс в браузере:

```bash
git clone https://github.com/FURFanTom1331FUR/valorant-tracker-pro.git
cd valorant-tracker-pro
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python server.py
```

Откройте адрес, который выведет сервер. По умолчанию это [http://127.0.0.1:18421](http://127.0.0.1:18421). Если порт занят, сервер выберет другой свободный порт.

При первом запуске создаётся база `data/tracker.db` с демонстрационными данными. Чтобы загрузить свою статистику, откройте **Настройки** и нажмите **«Подключить и синхронизировать»** (Riot Client или Valorant должен быть запущен) либо укажите свой Riot ID, регион и ключ HenrikDev API.

## Архитектура и структура

Локальный HTTP-сервер отдаёт статические файлы и JSON API. Интерфейс обращается к этому API, а сервер получает данные из Riot Client или HenrikDev API и сохраняет их в SQLite.

```text
launcher.pyw          запуск приложения в отдельном окне Windows
server.py             локальный HTTP-сервер и API
db.py                 база SQLite, настройки и демонстрационные данные
riot_local_client.py  подключение к Riot Client и получение данных аккаунта
api_client.py         клиент HenrikDev API
stats.py              расчёт статистики и обработка данных матчей
match_coach.py        анализ навыков, раундов и рекомендации после матча
process_monitor.py    отслеживание процесса Valorant и игровых сессий
overlay.py            управление оверлеем и горячими клавишами Windows
valorant_assets.py    загрузка и хранение изображений игры с valorant-api.com
make_icon.py          генерация иконки приложения
static/               интерфейс: index.html, app.js, v6.js, fx.js, styles.css
static/overlay.*      страница, стили и логика оверлея
static/assets/        изображения агентов, карт, рангов и оружия
static/icons/         иконки интерфейса
tests/                автоматические тесты unittest
```

## Тесты

Windows:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Linux / macOS:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Тесты используют временные базы данных.

## Совместная разработка

1. Сделайте форк репозитория и клонируйте его. Если у вас есть права на запись в основной репозиторий, можно создать ветку прямо в нём.
2. Создайте отдельную ветку от актуальной `main`:
   ```bash
   git checkout main
   git pull
   git checkout -b feature/my-change
   ```
3. Внесите изменения и запустите тесты.
4. Проверьте список файлов через `git status`, затем сохраните и отправьте изменения:
   ```bash
   git add .
   git commit -m "Add my change"
   git push -u origin feature/my-change
   ```
5. На GitHub откройте **Pull Request** в ветку `main` репозитория `FURFanTom1331FUR/valorant-tracker-pro`. Опишите, что изменилось и как вы это проверили.

Не добавляйте в коммиты базу данных, API-ключи, токены, cookies и другие личные данные. Папка `data/` и профили браузера исключены через `.gitignore`.

---

Проект не связан с Riot Games. Valorant и связанные материалы принадлежат Riot Games.
