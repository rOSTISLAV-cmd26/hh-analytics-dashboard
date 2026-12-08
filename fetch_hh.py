
import requests
import csv
import time
import os
from datetime import date, timedelta

# ---------------- НАСТРОЙКИ ----------------
SEARCH_QUERY = 'аналитик данных'
AREA         = 113      # вся Россия
DAYS_BACK    = 35       # реальный горизонт поиска hh
PER_PAGE     = 100

BASE_URL = 'https://api.hh.ru/vacancies'
CSV_FILE = 'vacancies_hh.csv'

with open('token.txt') as f:
    TOKEN = f.read().strip()

HEADERS = {
    'User-Agent':    'vacancy-dashboard/1.0 (portfolio project, contact on request)',
    'Authorization': f'Bearer {TOKEN}',
}

FIELDS = ['id', 'name', 'published_at', 'area', 'area_id',
          'salary_from', 'salary_to', 'salary_currency', 'salary_gross',
          'experience_id', 'experience_name', 'employment', 'schedule',
          'employer', 'employer_id', 'it_accredited', 'snippet', 'alternate_url']

# ---------------- ЗАПРОС СТРАНИЦЫ ----------------

def fetch_page(day, page):
    """Запрос страницы поиска. До 4 попыток при сбоях сети и лимитах."""
    params = {
        'text': SEARCH_QUERY,
        'area': AREA,
        'date_from': f'{day.isoformat()}T00:00:00',
        'date_to':   f'{day.isoformat()}T23:59:59',
        'per_page': PER_PAGE,
        'page': page,
    }
    for attempt in range(4):
        try:
            resp = requests.get(BASE_URL, params=params, headers=HEADERS, timeout=60)
        except (requests.exceptions.RequestException, TimeoutError) as e:
            print(f'  Сбой сети ({type(e).__name__}), попытка {attempt + 1} — ждём 10 сек...')
            time.sleep(10)
            continue
        if resp.status_code in (403, 429):
            print('  Лимит запросов, ждём 15 секунд...')
            print('  Причина от API:', resp.text[:200])
            time.sleep(15)
            continue
        if resp.status_code != 200:
            print('  Ошибка', resp.status_code, 'Ответ API:', resp.text[:300])
            time.sleep(5)
            continue
        return resp.json()
    print('  День пропущен после 4 попыток')
    return {'items': [], 'found': 0, 'pages': 1}

# ---------------- ЧТО УЖЕ СКАЧАНО ----------------

known_ids = set()
file_exists = os.path.exists(CSV_FILE)
if file_exists:
    with open(CSV_FILE, encoding='utf-8-sig') as f:
        known_ids = {row.get('id') for row in csv.DictReader(f)}
    print(f'В файле уже есть {len(known_ids)} вакансий — докачиваем только новые')

print(f'Выгружаем вакансии по запросу "{SEARCH_QUERY}"')
today = date.today()
days = [today - timedelta(days=i) for i in range(DAYS_BACK - 1, -1, -1)]
print(f'Период: {days[0]} — {days[-1]} (по дням), вся Россия')

# ---------------- ОСНОВНОЙ ЦИКЛ ----------------

total_new = 0
with open(CSV_FILE, 'a', newline='', encoding='utf-8-sig') as f:
    writer = csv.DictWriter(f, fieldnames=FIELDS)
    if not file_exists:
        writer.writeheader()

    for day in days:
        page = 0
        while True:
            data = fetch_page(day, page)
            items = data.get('items', [])
            found = data.get('found', 0)
            pages = data.get('pages', 1)
            if page == 0:
                print(f'{day}: страница 1 из {pages}, всего найдено {found}')

            for it in items:
                vid = it['id']
                if vid in known_ids:
                    continue
                known_ids.add(vid)

                salary = it.get('salary') or {}
                exp    = it.get('experience') or {}
                area   = it.get('area') or {}
                emp    = it.get('employer') or {}
                snip   = it.get('snippet') or {}

                writer.writerow({
                    'id': vid,
                    'name': it.get('name', ''),
                    'published_at': it.get('published_at', ''),
                    'area': area.get('name', ''),
                    'area_id': area.get('id', ''),
                    'salary_from': salary.get('from', ''),
                    'salary_to': salary.get('to', ''),
                    'salary_currency': salary.get('currency', ''),
                    'salary_gross': salary.get('gross', ''),
                    'experience_id': exp.get('id', ''),
                    'experience_name': exp.get('name', ''),
                    'employment': (it.get('employment') or {}).get('name', ''),
                    'schedule': (it.get('schedule') or {}).get('name', ''),
                    'employer': emp.get('name', ''),
                    'employer_id': emp.get('id', ''),
                    'it_accredited': emp.get('accredited_it_employer', False),
                    'snippet': ' '.join(filter(None, [
                        snip.get('requirement', ''), snip.get('responsibility', '')])),
                    'alternate_url': it.get('alternate_url', ''),
                })
                total_new += 1

            if page + 1 >= pages:
                break
            page += 1
            time.sleep(0.3)

    f.flush()

# ---------------- ИТОГ ----------------

with open(CSV_FILE, encoding='utf-8-sig') as f:
    total_in_file = sum(1 for _ in csv.reader(f)) - 1

print('\n========== ИТОГ ==========')
print(f'Новых вакансий за этот запуск: {total_new}')
print(f'Всего строк в файле: {total_in_file}')
print(f'Файл сохранён: {CSV_FILE}')
