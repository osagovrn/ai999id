# Деплой AI-ИД на ai999id.ru (Beget + GitHub)

## Быстрая публикация: GitHub Pages (статическая витрина)

Сейчас сайт доступен как статическая витрина на GitHub Pages: репозиторий `osagovrn/ai999id`, ветка `main`, workflow `.github/workflows/pages.yml` собирает `dist` с `VITE_STATIC_DEMO=1`. Работают главная, объект, аудит, методика, архив (просмотр), услуги/заявка и политика. Онлайн-сборка PDF/OCR требует Python-сервера и пока отключена — на страницах показывается баннер демо-режима.

DNS в Beget для GitHub Pages (apex `ai999id.ru` + `www`):

| Тип | Имя | Значение |
|---|---|---|
| A | @ | 185.199.108.153 |
| A | @ | 185.199.109.153 |
| A | @ | 185.199.110.153 |
| A | @ | 185.199.111.153 |
| AAAA | @ | 2606:50c0:8000::153 |
| AAAA | @ | 2606:50c0:8001::153 |
| AAAA | @ | 2606:50c0:8002::153 |
| AAAA | @ | 2606:50c0:8003::153 |
| CNAME | www | osagovrn.github.io |

Записи MX `10 mx1.beget.com`, `20 mx2.beget.com`, TXT `v=spf1 redirect=beget.com` и служебные `autoconfig`/`autodiscover` сохраняются. Старые A-записи на `87.236.19.26` (парковка Beget) удаляются. Custom domain в GitHub Pages — `ai999id.ru`; после выпуска сертификата включается Enforce HTTPS, `www` автоматически перенаправляется на apex. Полная версия с OCR/PDF разворачивается по Docker-инструкции ниже.

## Коротко об архитектуре

- **Домен и DNS** — в панели Beget: `ai999id.ru` указывает на сервер, где работает сайт.
- **Код** — в GitHub-репозитории. GitHub Actions собирает фронтенд, проверяет синтаксис Python и публикует Docker-образ в GHCR.
- **Сайт целиком** (React + FastAPI + Tesseract/EasyOCR/PDF) работает в Docker на сервере: `app` + `caddy` (HTTPS). Наружу открыты только 80/443, порт 8787 — внутри сети Docker.

**Важно про GitHub Pages.** GitHub Pages умеет отдавать только статику. Наш сайт — не только React: сборка актов, OCR, замена штампов, сертификаты, PDF/ZIP и `/api/projects` работают на Python-сервере. Если выложить только `dist` на GitHub Pages, сайт откроется, но кнопки сборки и данные объектов работать не будут. Поэтому GitHub используется как репозиторий и CI/CD, а запуск — на сервере (Beget VPS или любой Docker-хост). При желании позже можно сделать отдельный статический лендинг на Pages с ссылкой на рабочую версию.

## Что уже лежит в проекте

| Файл | Назначение |
|---|---|
| `Dockerfile` | Двухэтапная сборка: Node 22 собирает `dist`, Python 3.12 + Tesseract + EasyOCR + CPU-torch запускает FastAPI от non-root |
| `docker-compose.yml` | `app` + `caddy`, тома `runtime` (сборки) и `data` (демо-PDF), healthcheck |
| `Caddyfile` | Автоматический HTTPS для `ai999id.ru`, редирект с `www`, HSTS, лимит загрузки 80 МБ, закрытие `/api/docs` |
| `requirements.txt` | Зафиксированные Python-зависимости |
| `scripts/download_ocr_models.py` | Скачивание моделей EasyOCR на этапе сборки образа |
| `.env.example` | Шаблон переменных окружения |
| `.github/workflows/ci.yml` | Сборка фронтенда и проверка синтаксиса Python при push/PR |
| `.github/workflows/docker-publish.yml` | Сборка и публикация образа в GHCR при push в `main` |
| `public/CNAME` | `ai999id.ru` — пригодится, если когда-нибудь понадобится GitHub Pages |

**Два больших демо-PDF** (`data/school/school-id-full.pdf` ~182 МБ и `data/school/school-tom2-schemes.pdf` ~180 МБ) в git не входят: GitHub отклоняет файлы больше 100 МБ. Они нужны только для кнопок скачивания готовых томов и сводного PDF. Их кладут в `data/school/` на сервере (см. ниже). Остальные функции (загрузка своих файлов, OCR, сборки ТОМ 1–3) работают без них.

## Шаг 1. GitHub

```bash
cd id-site
git init
git add .
git commit -m "AI-ИД: сайт и Docker-деплой на ai999id.ru"
git branch -M main
git remote add origin https://github.com/ВАШ_ЛОГИН/ai999id.git
git push -u origin main
```

Проверьте, что большие PDF не попали в индекс: `git status --short` не должен показывать `data/school/school-id-full.pdf` и `school-tom2-schemes.pdf` (они в `.gitignore`).

После первого push откройте в GitHub **Actions**: должен отработать `CI`, и `Publish Docker image` — собрать образ. Образ появится в **Packages** репозитория: `ghcr.io/ваш-логин/имя-репозитория:latest`. Если пакет приватный, на сервере нужен `docker login ghcr.io`.

## Шаг 2. DNS в панели Beget

В разделе управления доменом `ai999id.ru` (DNS-зона):

- `A` для `@` → публичный IPv4 вашего сервера (Beget VPS или другой хост);
- `A` для `www` → тот же IP (или `CNAME www → ai999id.ru`);
- уберите старую парковку/редиректы Beget, если они есть;
- если используется IPv6, добавьте `AAAA` на адрес сервера.

DNS может обновиться от нескольких минут до нескольких часов. Проверка: `nslookup ai999id.ru` должен вернуть IP сервера.

## Шаг 3. Сервер (Beget VPS, Ubuntu 24.04)

1. Подключитесь по SSH, установите Docker и Compose:

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2 git
sudo systemctl enable --now docker
```

2. Откройте в firewall только 22, 80, 443 (порт 8787 наружу не нужен):

```bash
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 443/udp
sudo ufw enable
```

3. Разместите проект в `/opt/ai999id`:

```bash
sudo mkdir -p /opt/ai999id && sudo chown "$USER":"$USER" /opt/ai999id
git clone https://github.com/ВАШ_ЛОГИН/ai999id.git /opt/ai999id
cd /opt/ai999id
cp .env.example .env
```

В `.env` задайте:

```env
SITE_URL=https://ai999id.ru
APP_IMAGE=ghcr.io/ваш-логин/ai999id:latest
YANDEX_VERIFICATION=
GOOGLE_VERIFICATION=
# Заявки: письмо из формы открывается в почте посетителя; для автоматической
# отправки заполните Telegram-бота или SMTP Яндекса (пароль приложения).
LEAD_EMAIL_TO=yvwvy@ya.ru
LEAD_SMTP_USER=
LEAD_SMTP_PASSWORD=
LEAD_TELEGRAM_BOT_TOKEN=
LEAD_TELEGRAM_CHAT_ID=
```

4. Положите два больших PDF в `data/school/` (через `scp` с локального компьютера):

```bash
scp data/school/school-id-full.pdf data/school/school-tom2-schemes.pdf \
    пользователь@IP_СЕРВЕРА:/opt/ai999id/data/school/
```

5. Если пакет GHCR приватный — войдите в реестр (токен с правом `read:packages`):

```bash
docker login ghcr.io
```

6. Запуск:

```bash
docker compose pull
docker compose up -d
docker compose ps
docker compose logs -f app
```

Caddy сам получит сертификат Let's Encrypt, когда DNS уже указывает на сервер и открыты 80/443. Проверка: `curl -I https://ai999id.ru` и `curl https://ai999id.ru/api/health`.

### Локальная сборка образа (если не использовать GHCR)

```bash
docker compose up -d --build
```

Первый build долгий: скачиваются torch CPU, EasyOCR и модели (~1,5–2 ГБ), нужны свободные 6–8 ГБ диска и хотя бы 2 ГБ RAM. В `.env` при этом `APP_IMAGE=ai-id-site:local` можно не указывать.

## Шаг 4. Обновления

1. Меняете код локально → `git push origin main`.
2. GitHub Actions пересобирает образ `ghcr.io/...:latest`.
3. На сервере:

```bash
cd /opt/ai999id
docker compose pull
docker compose up -d
```

Откат — вернуть предыдущий тег `:sha-...` в `APP_IMAGE` и снова `up -d`.

## Шаг 5. Поисковики

1. Яндекс.Вебмастер (`https://webmaster.yandex.ru`): добавить `https://ai999id.ru`, подтвердить владение (meta-код в `YANDEX_VERIFICATION` или DNS-запись), отправить `https://ai999id.ru/sitemap.xml`.
2. Google Search Console (`https://search.google.com/search-console`): добавить `https://ai999id.ru`, подтвердить (meta-код в `GOOGLE_VERIFICATION` или DNS), отправить sitemap.
3. После изменения `.env` перезапустить: `docker compose up -d` (compose пересоздаст контейнер с новыми переменными).
4. Проверить: `https://ai999id.ru/robots.txt`, `https://ai999id.ru/sitemap.xml` — адреса должны быть на `ai999id.ru`, а не на `127.0.0.1`.

## Что важно знать про безопасность

- Наружу открыты только Caddy (80/443); `app` доступен лишь внутри Docker-сети.
- Caddy закрывает `/api/docs` и `/api/openapi.json`, ограничивает размер тела запроса 80 МБ, включает HSTS.
- Контейнер работает от непривилегированного пользователя; исходники и секреты не попадают в клиентский код.
- **Авторизации и жёстких лимитов частоты пока нет**: любой посетитель может пользоваться OCR/сборкой. Для публичного демо это допустимо в разумных пределах, но перед большим трафиком стоит добавить rate limit (Caddy-плагин, Cloudflare/WAF или middleware в FastAPI) либо логин для `/api/tom*`.
- Тома `runtime` и `data` — единственные постоянные данные; резервные копии делайте с них и из репозитория.

## Если что-то не работает

| Симптом | Причина и решение |
|---|---|
| Caddy не получает сертификат | DNS ещё не указывает на сервер или закрыты 80/443; проверьте `nslookup ai999id.ru` и `docker compose logs caddy` |
| 502 от Caddy | `app` не поднялся: `docker compose logs app`; часто не хватило RAM при загрузке EasyOCR |
| Кнопки скачивания готовых томов дают 404 | Не загружены два больших PDF в `/opt/ai999id/data/school/` |
| OCR-таблицы пишут «модели EasyOCR не найдены» | Образ собран без моделей или неверный `EASYOCR_MODEL_DIR`; пересоберите образ |
| GHCR `403` / `denied` | Пакет приватный: сделайте его public в Packages или выполните `docker login ghcr.io` с токеном `read:packages` |
| В canonical/sitemap `127.0.0.1` | В `.env` не задан `SITE_URL=https://ai999id.ru` или контейнер не перезапущен |
