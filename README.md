# Rental & Booking System API

REST API для платформы поиска, аренды и бронирования жилой недвижимости в Германии, разработанное на **Django 6** и **Django REST Framework** с интеграцией **LangChain** для автоматического анализа тональности отзывов.

- **Production API & Swagger UI:** `https://rental-system.fox-serverlab.dedyn.io/api/v1/docs/`
- **ReDoc:** `https://rental-system.fox-serverlab.dedyn.io/api/v1/redoc/`
- **Django Admin:** `https://rental-system.fox-serverlab.dedyn.io/admin/`

---

## Архитектура и ключевые возможности

Проект построен по многослойной архитектуре с разделением ответственности на **Models -> Repositories -> Services -> Serializers -> ViewSets**:

1. **Пользователи и безопасность (`apps/accounts`):**
   - Кастомная модель `User` (вход по `email`, регистронезависимая нормализация).
   - Ролевая модель на базе групп Django (`Tenant`, `Landlord`) с возможностью одновременного наличия обеих ролей.
   - JWT-аутентификация (`SimpleJWT`) с ротацией refresh-токенов, чёрным списком (`token_blacklist`), отзывом всех сессий (`logout-all`) и подтверждением текущего пароля при смене `email`.
   - Защита от перебора паролей (`ScopedRateThrottle`).

2. **Объявления и аналитика активности (`apps/listings`):**
   - CRUD-управление объектами недвижимости (доступно только пользователям с ролью `Landlord` и владельцам объекта).
   - Многопараметрическая фильтрация (`django-filter`) по цене, федеральной земле Германии, городу, району, количеству комнат, вместимости и типу жилья.
   - Корректный регистронезависимый поиск по Unicode (немецкие умлауты `ä, ö, ü, ß` и кириллица) как в MySQL (`utf8mb4`), так и в SQLite.
   - Расчёт популярности (`views_count`, `reviews_count`, `average_rating`) через подзапросы (`Subquery`) без декартова произведения при `JOIN`, с защитой от накрутки (учёт только уникальных просмотров авторизованных пользователей и исключение самопросмотров владельца).

3. **Бронирования (`apps/bookings`):**
   - Транзакционная защита от двойного бронирования (`select_for_update()` + проверка пересечения дат) с разрешением стыковки «день в день» (`check_in == prev.check_out`).
   - Конечный автомат статусов (`Pending`, `Confirmed`, `Rejected`, `Canceled`, `Completed`, `Expired`) с автоматическим истечением неподтверждённых заявок через 48 часов и лимитом на спам-заявки.
   - Фиксация цены за ночь (`price_per_night`) на момент создания заявки.

4. **Отзывы и ИИ-анализ тональности (`apps/reviews`, `apps/analytics`):**
   - Публикация и редактирование отзывов исключительно по завершённым бронированиям (`Completed`) в течение 30 дней после выезда; поддержка повторного отзыва после мягкого удаления (`SoftDeleteModel`).
   - Цепочка **LangChain** со структурированным выводом (`Pydantic`) и многоуровневым резервированием провайдеров (**Gemini -> Groq -> Rule-based fallback**) для классификации тональности (`POSITIVE`, `NEUTRAL`, `NEGATIVE`) и автоматической отправки персонализированного ответа на языке гостя через фоновые задачи (`django.tasks` + `transaction.on_commit`).

---

## Технологический стек

- **Backend:** Python 3.14, Django 6.0, Django REST Framework, `django-filter`, `drf-spectacular` (OpenAPI 3.0)
- **Auth:** `djangorestframework-simplejwt` (JWT Rotation + Blacklist)
- **AI / LLM:** `langchain-core`, `langchain-google-genai`, `langchain-openai` (Groq API), `pydantic`
- **Database:** MySQL 8.4 (Docker / AWS EC2), SQLite (локальная разработка)
- **Infrastructure:** Docker, Docker Compose, Gunicorn, WhiteNoise, Nginx, Certbot (Let's Encrypt HTTPS), phpMyAdmin, AWS EC2 (Amazon Linux 2023)

---

## Быстрый старт (локально через `uv`)

```bash
# 1. Клонирование репозитория и установка зависимостей
git clone https://github.com/VladP-Git/rental_system
cd rental_system
uv sync

# 2. Создание файла окружения
cp .env.example .env

# 3. Применение миграций и наполнение тестовыми данными
uv run python manage.py migrate
uv run python manage.py seed_data --clear

# 4. Запуск сервера разработки
uv run python manage.py runserver
```

### Запуск автоматизированных тестов
```bash
uv run python manage.py test
```

---

## Развёртывание в Docker (MySQL 8.4 + Nginx + phpMyAdmin)

```bash
# 1. Заполните .env (укажите DB_NAME, DB_USER, DB_PASSWORD, DB_ROOT_PASSWORD)
cp .env.example .env

# 2. Сборка и запуск контейнеров
docker compose up -d --build

# 3. Создание администратора и генерация тестовых данных
docker compose exec web uv run python manage.py createsuperuser
docker compose exec web uv run python manage.py seed_data --clear
```

После запуска сервисы доступны по адресам:
- API & Swagger UI: `http://localhost/api/v1/docs/`
- Django Admin: `http://localhost/admin/`
- phpMyAdmin: `http://localhost:8081/`

---

## Тестовые учётные записи (после `seed_data`)

- **Арендодатель:** `landlord1@rentalsystem.de` / `TestPass123!`
- **Арендатор (также имеет роль Landlord):** `tenant1@rentalsystem.de` / `TestPass123!`