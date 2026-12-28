# Участие в разработке

Это руководство для [@ITMorison](https://github.com/ITMorison) и всех, кто хочет улучшать Valorant Tracker Pro.

## 1. Клонирование и подготовка

Соавторы с правами на запись могут клонировать основной репозиторий. Остальным участникам сначала нужно сделать **Fork** и клонировать свою копию.

```bash
git clone https://github.com/FURFanTom1331FUR/valorant-tracker-pro.git
cd valorant-tracker-pro
python -m venv .venv
```

Активируйте окружение и установите зависимости.

Windows (PowerShell):

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Linux / macOS:

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## 2. Создание ветки

Обновите `main` и создайте отдельную ветку для каждого изменения. Не отправляйте изменения напрямую в `main`.

```bash
git checkout main
git pull
git checkout -b feature/my-change
```

Для исправлений используйте префикс `fix/`, для документации — `docs/`.

## 3. Проверка изменений

Запустите приложение и проверьте работу в демонстрационном режиме:

```bash
python launcher.pyw
```

На Linux / macOS запустите `python server.py` и откройте интерфейс в браузере.

Перед коммитом запустите тесты:

```bash
python -m unittest discover -s tests
```

Если меняете интерфейс, добавьте к Pull Request скриншот с демонстрационными данными.

## 4. Коммит и Pull Request

Проверьте список файлов и добавьте только нужные изменения:

```bash
git status
git diff
git add path/to/changed-file
git commit -m "Add my change"
git push -u origin feature/my-change
```

На GitHub откройте **Pull Request** в ветку `main` репозитория `FURFanTom1331FUR/valorant-tracker-pro`. Опишите, что изменилось, зачем это нужно и как вы проверили изменения. После проверки и согласования изменения будут объединены с `main`.

## Приватность

**Никогда не добавляйте в коммиты папку `data/`, базу `tracker.db` и другие файлы баз данных.** Они исключены через `.gitignore` — не обходите эти правила и не используйте `git add -f` для таких файлов.

Также не публикуйте API-ключи, токены, cookies, профили браузера, реальные Riot ID и другие личные данные. Для тестов, скриншотов и примеров используйте демонстрационные или обезличенные данные.
