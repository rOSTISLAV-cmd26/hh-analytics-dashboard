

import csv
import re
import statistics
from collections import Counter

# ---------------- НАСТРОЙКИ ----------------
KEEP_ROLES = {
    'Аналитик данных', 'BI-аналитик', 'Продуктовый аналитик',
    'Бизнес-аналитик', 'Системный аналитик', '1С-аналитик',
    'Финансовый аналитик', 'HR-аналитик', 'Маркетинг-аналитик',
    'Risk/Антифрод', 'Прочие аналитики',
    'Data Engineer / Data Scientist',
}

ROLE_RULES = [
    ('BI-аналитик', r'\bbi\b|power bi|qlik|tableau|bi-аналит'),
    ('1С-аналитик', r'\b1с\b|\b1c\b'),
    ('Системный аналитик', r'систем\w+ аналитик'),
    ('Бизнес-аналитик', r'бизнес[- ]аналитик|процессн\w+ аналитик|business analyst'),
    ('Продуктовый аналитик', r'продуктов\w+ аналитик|product analyst'),
    ('Аналитик данных', r'аналитик данных|data analyst|дата[- ]аналитик|аналитика данных'),
    ('Data Engineer / Data Scientist', r'data engineer|дата-инженер|дата-сайентист|data scientist'),
    ('Risk/Антифрод', r'риск|антифрод|fraud'),
    ('HR-аналитик', r'hr[- ]аналитик'),
    ('Финансовый аналитик', r'финансов\w+ аналитик|экономист'),
    ('Маркетинг-аналитик', r'маркетолог|маркетинг\w* аналитик|web-аналитик|веб-аналитик'),
]

SKILL_RULES = {
    'SQL':               r'\bsql\b|ms sql|postgresql|mysql|t-sql|pl/sql|clickhouse',
    'Python':            r'python\b|pandas|numpy',
    'Excel':             r'excel|гугл таблиц|google sheets|сводн\w+ таблиц|впр\b|vlookup',
    'Power BI':          r'power ?bi',
    'Tableau':           r'tableau',
    'Qlik':              r'qlik',
    'BI (общий)':        r'\bbi\b|визуализаци\w+ данны|дашборд',
    '1С':                r'\b1с\b|\b1c\b',
    'DWH/ETL':           r'\bdwh\b|хранилищ\w+ данн|\betl\b|\belt\b|витрин\w+ данн',
    'Статистика/A-B':    r'статистик|a/b|а/б|гипотез',
    'ИИ/LLM':            r'\bllm\b|нейросет|машинн\w+ обучен|\bml\b|\bии\b',
    'CRM':               r'crm|битрикс|amocrm',
    'Яндекс.Метрика':    r'метрика|директ',
}

EXPERIENCE_MAP = {
    'Нет опыта': 'нет опыта',
    'От 1 года до 3 лет': '1-3 года',
    'От 3 до 6 лет': '3-6 лет',
    'Более 6 лет': '6+ лет',
}

EXPERIENCE_ORDER = {
    'нет опыта': 1,
    '1-3 года':  2,
    '3-6 лет':   3,
    '6+ лет':    4,
}

# ---------------- КЛАССИФИКАЦИЯ РОЛЕЙ ----------------

def classify(name):
    n = (name or '').lower()
    for role, pat in ROLE_RULES:
        if re.search(pat, n):
            return role
    if 'аналитик' in n or 'аналитика' in n:
        return 'Прочие аналитики'
    return 'Прочее'

# ---------------- ЗАРПЛАТА ИЗ ТЕКСТА ----------------
NUM = r'\d[\d\s\u00a0]{1,9}'
RANGE_PAT = re.compile(r'(?:от\s*)?(' + NUM + r')\s*(?:[-–—]|\sдо\s|\s-\s)\s*'
                       r'(?:от\s*)?(' + NUM + r')\s*(руб|₽|рубл|тыс)', re.IGNORECASE)
FROM_PAT  = re.compile(r'(?:от\s*)?(' + NUM + r')\s*(тыс\w*|руб|₽|рубл)', re.IGNORECASE)
TO_PAT    = re.compile(r'(?:до\s*)('   + NUM + r')\s*(тыс\w*|руб|₽|рубл)', re.IGNORECASE)
KEY_NEAR  = re.compile(r'(?:оклад|зарплат\w*|з\s*/?\s*п|доход|оплата)', re.IGNORECASE)

def norm_num(s):
    return int(re.sub(r'[\s\u00a0]', '', s))

def parse_salary(text):
    """(min, max, gross) в руб/мес из текста описания, иначе (None, None, False)."""
    for seg in re.split(r'(?<=[.!?;])\s|\n', text):
        if not KEY_NEAR.search(seg):
            continue
        m = RANGE_PAT.search(seg)
        if m:
            lo, hi, unit = norm_num(m.group(1)), norm_num(m.group(2)), m.group(3)
            if unit.lower().startswith('тыс'):
                lo, hi = lo * 1000, hi * 1000
            if 20000 <= lo <= 1_000_000 and lo <= hi <= 2_000_000:
                return lo, hi, bool(re.search(r'\(?\s*gross', seg, re.IGNORECASE))
        m = FROM_PAT.search(seg)
        if m:
            v, unit = norm_num(m.group(1)), m.group(2)
            if unit.lower().startswith('тыс'):
                v *= 1000
            if 20000 <= v <= 1_000_000:
                return v, None, bool(re.search(r'\(?\s*gross', seg, re.IGNORECASE))
        m = TO_PAT.search(seg)
        if m:
            v, unit = norm_num(m.group(1)), m.group(2)
            if unit.lower().startswith('тыс'):
                v *= 1000
            if 20000 <= v <= 1_000_000:
                return None, v, False
    return None, None, False

# ---------------- НАВЫКИ ----------------

def extract_skills(row):
    text = ((row.get('key_skills') or '') + ' ' + (row.get('description') or '')).lower()
    return [s for s, pat in SKILL_RULES.items() if re.search(pat, text)]

# ---------------- СБОРКА ----------------

with open('vacancies_full.csv', encoding='utf-8-sig') as f:
    rows = list(csv.DictReader(f))

SKILL_COLS = sorted(SKILL_RULES)
out_fields = (['id', 'name', 'role', 'published_date', 'area', 'experience',
               'experience_order',
               'employer', 'it_accredited', 'salary_min', 'salary_max',
               'salary_mid', 'salary_type', 'salary_source', 'skills_found'] + SKILL_COLS)

out, dropped = [], 0
for r in rows:
    role = classify(r['name'])
    if role not in KEEP_ROLES:
        dropped += 1
        continue

    lo, hi, gross = parse_salary(r['description'])
    src = 'text' if (lo or hi) else ''
    if not src and (r['salary_from'] or r['salary_to']):
        try:
            lo2 = int(float(r['salary_from'])) if r['salary_from'] else None
            hi2 = int(float(r['salary_to']))   if r['salary_to']   else None
        except ValueError:
            lo2 = hi2 = None
        if lo2 or hi2:
            lo, hi, src = lo2, hi2, 'api'
            gross = (r['salary_gross'] or '').strip().lower() == 'true'

    if lo and hi:
        mid = (lo + hi) / 2
    elif lo:
        mid = lo * 1.1
    elif hi:
        mid = hi * 0.9
    else:
        mid = None

    exp = EXPERIENCE_MAP.get(r['experience_name'], r['experience_name'])

    skills = extract_skills(r)
    out.append({
        'id': r['id'], 'name': r['name'], 'role': role,
        'published_date': (r['published_at'] or '')[:10],
        'area': r['area'],
        'experience': exp,
        'experience_order': EXPERIENCE_ORDER.get(exp, 99),
        'employer': r['employer'],
        'it_accredited': r['it_accredited'],
        'salary_min': lo if lo else '', 'salary_max': hi if hi else '',
        'salary_mid': int(mid) if mid else '',
        'salary_type': 'gross' if gross else ('net' if src else ''),
        'salary_source': src,
        'skills_found': ', '.join(skills),
        **{s: 1 if s in skills else 0 for s in SKILL_COLS},
    })

with open('vacancies_clean.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=out_fields)
    w.writeheader()
    w.writerows(out)

# ---------------- ИТОГ ----------------
roles = Counter(o['role'] for o in out)
exp_c = Counter(o['experience'] for o in out)
sal = [o for o in out if o['salary_source']]
mids = [o['salary_mid'] for o in sal if o['salary_mid']]
sk = Counter()
for o in out:
    for s in o['skills_found'].split(', '):
        if s: sk[s] += 1
acc = sum(1 for o in out if o['it_accredited'].strip().lower() == 'true')

print('========== ИТОГ ==========')
print(f'Строк на выходе: {len(out)} (отброшено не-аналитических: {dropped})')
print('\nРоли:')
for k, v in roles.most_common():
    print(f'  {k}: {v}')
print('\nОпыт:')
for k, v in exp_c.most_common():
    print(f'  {k}: {v}')
print(f'\nАккредитованные ИТ-компании: {acc} ({acc / len(out):.0%})')
print(f'\nЗарплата в тексте: {len(sal)} вакансий ({len(sal) / len(out):.0%})')
if mids:
    print(f'  медиана середины вилки: {int(statistics.median(mids))} руб/мес')
print('\nТоп навыков:')
for k, v in sk.most_common(15):
    print(f'  {k}: {v} ({v / len(out):.0%})')
print('\nФайл сохранён: vacancies_clean.csv')
