from fastapi.testclient import TestClient
from app import main
import traceback

def run():
    client = TestClient(main.app)
    try:
        r = client.post('/login', data={'username':'admin','password':'admin123'})
        print('STATUS', r.status_code)
        print(r.text)
    except Exception:
        print('EXCEPTION TRACEBACK:')
        traceback.print_exc()

if __name__ == '__main__':
    run()
