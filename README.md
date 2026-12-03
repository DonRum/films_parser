# Кіно Тримісто

Один розклад для кінотеатрів Гданська, Сопота та Гдині. Працює як PWA, тобто без App Store і Google Play: відкриваєш сайт і додаєш на головний екран.

## Як це працює

```
GitHub Actions (кожні 3 год)
  └─ python -m scraper.run   → парсить сайти → movies.json
  └─ web/* + movies.json     → GitHub Pages
Телефон: PWA читає movies.json (офлайн показує останню копію)
```

| Кінотеатр | Місто | Джерело |
|---|---|---|
| Helios Forum, Metropolia | Gdańsk | REST API `restapi.helios.pl` |
| Helios Riviera | Gdynia | REST API `restapi.helios.pl` |
| Kino Spektrum | Sopot | HTML (systembiletowy.pl) |
| Klub Żak | Gdańsk | HTML + розбір тексту «4-6 grudnia o 20:00» |
| Kino Kameralne Cafe | Gdańsk | віджет biletyna.pl |
| Multikino | Gdańsk | через Filmweb (сам сайт закритий захистом Cloudflare) |

Якщо одне джерело падає, інші все одно публікуються, а внизу додатка з'являється напис «Не вдалося оновити: …».

## Встановити на телефон

- **iPhone (Safari):** відкрити сайт → «Поділитися» → «На екран „Додому“».
- **Android (Chrome):** відкрити сайт → ⋮ → «Додати на головний екран» / «Встановити додаток».

## Локально

```bash
pip install -r requirements.txt
python -m pytest -q tests
python -m scraper.run web/movies.json
cd web && python -m http.server 8000
```

## Додати новий кінотеатр

1. Створити `scraper/sources/<name>.py` з функцією `fetch() -> (list[Cinema], list[Movie])`.
2. Зареєструвати його в `SOURCES` у `scraper/run.py`.

Однакові фільми з різних кінотеатрів зливаються за нормалізованою назвою.

## Доступність (VoiceOver / TalkBack)

- Кожен фільм — заголовок рівня 2, кожен кінотеатр у ньому — рівня 3. Ротор «Заголовки» переходить фільм за фільмом.
- Кнопка сеансу зачитується повністю: «18:00, Kino Spektrum, Sala Duża, субтитри, лишилось 5 місць».
- Назви фільмів і кінотеатрів позначені `lang="pl"`, тож їх читає польський голос.
- Зміни (вибір дня, пошук, фільтр) озвучуються одним коротким повідомленням, а список не перечитується.
- Після будь-якої дії фокус лишається на місці. Розмір тексту йде за системним налаштуванням iOS, усі кнопки щонайменше 44 pt.
- Перевірка: axe-core (WCAG 2.1 AA) — 0 порушень у світлій і темній темах.
