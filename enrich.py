
import requests
import csv
import io
import re
import time
import os
import html
from collections import Counter

# ---------------- НАСТРОЙКИ (можно менять) ----------------
BASE = 'https://api.hh.ru/vacancies'

FILTER_WORDS = ['аналитик', 'аналитика', 'data']  # подстроки в названии; [] — качать всё
PAUSE   = 0.3     # пауза между запросами, сек
RETRIES = 4       # попыток на одну карточку

with open('token.txt') as f:
    TOKEN = f.read().strip()

HEADERS = {
    'User-Agent':    'vacancy-dashboard/1.0 (portfolio project, contact on request)',
    'Authorization': f'Bearer {TOKEN}',
}

FIELDS = ['id', 'name', 'published_at', 'area',
          'salary_from', 'salary_to', 'salary_currency', 'salary_gross',
          'experience_name', 'employment', 'schedule',
          'employer', 'it_accredited', 'key_skills',
          'description', 'alternate_url']

# ---------------- ЧТЕНИЕ ИСХОДНОГО CSV ----------------

def read_raw_csv(path):
    """Читаем CSV толерантно: сносим хвостовые ';', пропускаем битые строки.
    (файл после Excel-пересохранения может быть испорчен хвостовыми ';')."""
    rows = []
    with open(path, encoding='utf-8-sig') as f:
        for ln in f:
            ln = re.sub(r';+$', '', ln.rstrip('\n'))
            if not ln.strip():
                continue
            try:
                row = next(csv.reader(io.StringIO(ln)))
            except Exception:
                continue
            if len(row) == 18:
                rows.append(row)
    return rows

# ---------------- ФИЛЬТР ПО НАЗВАНИЮ ----------------

def matches(name):
    """True, если хотя бы одно слово из FILTER_WORDS есть в названии."""
    if not FILTER_WORDS:
        return True
    name = (name or '').lower()
    return any(w in name for w in FILTER_WORDS)

# ---------------- ЗАПРОС КАРТОЧКИ ----------------

def fetch_card(vid):
    """Получаем карточку вакансии. Устойчиво к сбоям сети и лимитам:
    до RETRIES попыток, при 404/410 возвращаем None (вакансия удалена — ок)."""
    for attempt in range(RETRIES):
        try:
            resp = requests.get(f'{BASE}/{vid}', headers=HEADERS, timeout=60)
        except (requests.exceptions.RequestException, TimeoutError) as e:
            print(f'  Сбой сети ({type(e).__name__}), попытка {attempt + 1} — ждём 10 сек...')
            time.sleep(10)
            continue
        if resp.status_code in (403, 429):
            print('  Лимит, ждём 20 секунд...')
            time.sleep(20)
            continue
        if resp.status_code in (404, 410):
            return None                      # вакансия удалена — это нормально
        if resp.status_code != 200:
            print('  Ошибка', resp.status_code, resp.text[:150])
            time.sleep(5)
            continue
        return resp.json()
    print('  Не удалось получить карточку, пропускаем')
    return None

# ---------------- ОЧИСТКА ТЕКСТА ----------------

def strip_html(text):
    """Убираем HTML-теги и мнемоники (&quot; и пр.), сжимаем пробелы."""
    text = html.unescape(text or '')
    text = re.sub(r'<[^>]+>', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()

# ---------------- ОСНОВНОЙ ЦИКЛ ----------------

data = read_raw_csv('vacancies_hh.csv')
header, body = data[0], data[1:]

todo = []
for row in body:
    d = dict(zip(header, row))
    if matches(d.get('name')):
        todo.append(d)

print(f'К загрузке карточек: {len(todo)} вакансий (после фильтра по названию)')

# --- что уже скачано при прошлых запусках: не качаем повторно
done = set()
if os.path.exists('vacancies_full.csv'):
    with open('vacancies_full.csv', encoding='utf-8-sig') as f:
        done = {r[0] for r in csv.reader(f) if r}
    todo = [d for d in todo if d['id'] not in done]
    print(f'Уже скачано раньше: {len(done)}, докачиваем {len(todo)}')

new_file = not os.path.exists('vacancies_full.csv')

with open('vacancies_full.csv', 'a', newline='', encoding='utf-8-sig') as f:
    writer = csv.DictWriter(f, fieldnames=FIELDS)
    if new_file:
        writer.writeheader()

    got_salary, n = 0, 0
    for d in todo:
        n += 1
        card = fetch_card(d['id'])
        if card is None:
            continue

        salary = card.get('salary') or {}
        skills = ', '.join(s.get('name', '') for s in (card.get('key_skills') or []))

        writer.writerow({
            'id': d['id'], 'name': d['name'], 'published_at': d['published_at'],
            'area': d['area'],
            'salary_from': salary.get('from'), 'salary_to': salary.get('to'),
            'salary_currency': salary.get('currency'), 'salary_gross': salary.get('gross'),
            'experience_name': d['experience_name'], 'employment': d['employment'],
            'schedule': d['schedule'], 'employer': d['employer'],
            'it_accredited': d['it_accredited'],
            'key_skills': skills,
            'description': strip_html(card.get('description')),
            'alternate_url': d['alternate_url'],
        })

        if salary.get('from') or salary.get('to'):   # честный счётчик
            got_salary += 1

        if n % 100 == 0:
            f.flush()
            print(f'{n}/{len(todo)} обработано, с зарплатой: {got_salary}')

    f.flush()

# ---------------- ИТОГ ----------------

with open('vacancies_full.csv', encoding='utf-8-sig') as f:
    rows = list(csv.DictReader(f))

with_salary = sum(1 for r in rows if r['salary_from'] or r['salary_to'])
with_skills = sum(1 for r in rows if r['key_skills'].strip())

skill_counter = Counter()
for r in rows:
    for s in r['key_skills'].split(','):
        s = s.strip()
        if s:
            skill_counter[s] += 1

print('\n========== ИТОГ ==========')
print(f'Карточек в файле: {len(rows)}')
print(f'С зарплатой: {with_salary} ({with_salary / max(len(rows), 1):.0%})')
print(f'С навыками (key_skills): {with_skills} ({with_skills / max(len(rows), 1):.0%})')
print('\nТоп-10 навыков:')
for name, cnt in skill_counter.most_common(10):
    print(f'  {name}: {cnt}')
print('\nФайл сохранён: vacancies_full.csv')
