<div align="center">

<img src="docs/banner.svg" alt="VALORANT TRACKER PRO — Локальный трекер матчей • Игровой оверлей • Аналитика агентов и карт" width="100%">

# Valorant Tracker Pro

**Вся статистика Valorant в одном приложении — от загрузки карты до разбора каждого раунда.**

<a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&amp;logo=python&amp;logoColor=white" alt="Python 3.10+"></a>
<img src="https://img.shields.io/badge/Valorant-FF4655?style=for-the-badge&amp;logo=valorant&amp;logoColor=white" alt="Valorant">
<img src="https://img.shields.io/badge/Tests-22%20passing-20B486?style=for-the-badge" alt="Tests: 22 passing">
<a href="CONTRIBUTING.md"><img src="https://img.shields.io/badge/PRs-Welcome-0F1923?style=for-the-badge" alt="PRs Welcome"></a>

<a href="#возможности">Возможности</a> •
<a href="#скриншоты">Скриншоты</a> •
<a href="#быстрый-старт">Быстрый старт</a> •
<a href="#архитектура-и-структура">Структура проекта</a> •
<a href="#тесты">Тесты</a> •
<a href="#совместная-разработка">Совместная разработка</a>

</div>

---

## Возможности

| | Что умеет приложение |
| :--- | :--- |
| 📊 **Дашборд и профиль** | История матчей, K/D, ACS, процент попаданий в голову, изменение ранга, игровые сессии и диаграмма навыков. |
| 🎯 **Прозрачный игровой оверлей** | Открывается по **Shift+Tab**, **Alt+O** или **F8**. Показывает статистику союзников и соперников при загрузке карты, данные во время матча и итоги игры. |
| 🔍 **Разбор матчей** | Анализ по раундам, сильные стороны и зоны роста, рекомендации после игры, заметки и просмотр локальных записей. |
| 🗺️ **Агенты и карты** | Статистика по агентам, картам и оружию: винрейт, урон, точность и результаты в атаке и защите. |
| 🔒 **Локальное хранение** | Все данные сохраняются в локальной базе SQLite. Оверлей работает как отдельное окно, не внедряется в процесс игры и не вмешивается в Riot Vanguard. |

Подключить аккаунт можно через запущенный Riot Client в Windows или с помощью ключа HenrikDev API. Для знакомства с приложением есть **демонстрационный режим**, которому не нужен аккаунт.

## Скриншоты

> На всех скриншотах показаны демонстрационные данные.

### Дашборд

![Дашборд Valorant Tracker Pro](docs/screenshots/overview.png)

<table>
  <tr>
    <td width="50%" align="center"><a href="docs/screenshots/profile.png"><img src="docs/screenshots/profile.png" alt="Профиль игрока" width="100%"></a><br><b>Профиль игрока</b></td>
    <td width="50%" align="center"><a href="docs/screenshots/review.png"><img src="docs/screenshots/review.png" alt="Разбор матча по раундам" width="100%"></a><br><b>Разбор матчей</b></td>
  </tr>
  <tr>
    <td width="50%" align="center"><a href="docs/screenshots/agents.png"><img src="docs/screenshots/agents.png" alt="Статистика по агентам" width="100%"></a><br><b>Агенты</b></td>
    <td width="50%" align="center"><a href="docs/screenshots/maps.png"><img src="docs/screenshots/maps.png" alt="Статистика по картам" width="100%"></a><br><b>Карты</b></td>
  </tr>
</table>

## Быстрый старт

Нужен **Python 3.10 или новее**. Полная функциональность, включая подключение к Riot Client и оверлей, рассчитана на Windows. Для отдельного окна приложения и оверлея используется Microsoft Edge.

```bash
git clone https://github.com/FURFanTom1331FUR/valorant-tracker-pro.git
cd valorant-tracker-pro
pip install -r requirements.txt
python launcher.pyw
```

В Valorant выберите режим экрана **«оконный без рамки»**, чтобы оверлей отображался поверх игры.

<details>
<summary><b>Запуск в виртуальном окружении и другие способы запуска</b></summary>

Windows (PowerShell):

```powershell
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
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python server.py
```

Откройте адрес, который выведет сервер. По умолчанию это [http://127.0.0.1:18421](http://127.0.0.1:18421). Если порт занят, сервер выберет другой свободный порт.

</details>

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
docs/                 баннер и скриншоты для документации
```

## Тесты

```bash
python -m unittest discover -s tests
```

Если зависимости установлены в виртуальное окружение, используйте его интерпретатор: `.\.venv\Scripts\python.exe` в Windows или `.venv/bin/python` в Linux / macOS. Тесты используют временные базы данных.

## Совместная разработка

Исправления и новые идеи приветствуются! Соавторы репозитория, включая [@ITMorison](https://github.com/ITMorison), могут создавать рабочие ветки прямо в нём, остальные — через форк. Предлагайте изменения через **Pull Request** в ветку `main`.

Подробные шаги — в [CONTRIBUTING.md](CONTRIBUTING.md).

---

<div align="center">
<sub>Проект не связан с Riot Games. Valorant и связанные материалы принадлежат Riot Games.</sub>
</div>
