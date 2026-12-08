

import requests

client_id = input('Вставь client_id: ').strip()
client_secret = input('Вставь client_secret: ').strip()

resp = requests.post('https://hh.ru/oauth/token', data={
    'grant_type': 'client_credentials',
    'client_id': client_id,
    'client_secret': client_secret,
})

if resp.status_code != 200:
    print('Ошибка:', resp.status_code, resp.text[:300])
else:
    token = resp.json()['access_token']
    with open('token.txt', 'w') as f:
        f.write(token)
    print('Токен получен и сохранён в token.txt ✓')
