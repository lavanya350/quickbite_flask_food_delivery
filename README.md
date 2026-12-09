# QuickBite — Flask Food Delivery Demo

A beginner-friendly Flask + SQLite food ordering project. It includes registration/login, customer ordering, COD checkout, order history, and an admin dashboard.

## Features
- Password hashing, Flask sessions, CSRF protection, and duplicate-email prevention.
- Restaurant and food menus, search, cart, quantity updates, and server-calculated totals.
- COD checkout, order history, and order status tracking.
- Admin CRUD for restaurants and food items, availability controls, and order status management.
- SQLite database (`users.db`) and tables are created automatically.
- Two sample restaurants and four sample menu items are inserted on first run.

## Requirements
Python 3.9 or newer.

## Install and run

### Windows (PowerShell)
```powershell
cd food_delivery_flask
py -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:SECRET_KEY="replace-with-a-long-random-secret"
$env:ADMIN_EMAIL="admin@example.com"
$env:ADMIN_PASSWORD="ChangeThisAdminPassword123!"
python app.py
```

### macOS / Linux
```bash
cd food_delivery_flask
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
export SECRET_KEY="replace-with-a-long-random-secret"
export ADMIN_EMAIL="admin@example.com"
export ADMIN_PASSWORD="ChangeThisAdminPassword123!"
python app.py
```

Open http://127.0.0.1:5000

The admin account is created on first database initialization if `ADMIN_EMAIL` and `ADMIN_PASSWORD` are set. If you start without them, register a normal account; to make it an admin for local testing, use SQLite and run:
```sql
UPDATE users SET role='admin' WHERE email='your-email@example.com';
```
Do not expose the SQLite database or use a guessable secret key in production.

## Notes
- `users.db` is created beside `app.py` automatically.
- The app uses Flask's built-in development server. For deployment, use a production WSGI server, HTTPS, a strong environment-provided `SECRET_KEY`, and set `COOKIE_SECURE=1`.
- Food image fields accept image URLs; sample content uses remote Unsplash images, so those images require an internet connection.
- This is a learning/demo project, not a production-ready delivery platform. It does not include real payments, delivery partner tracking, email verification, password reset, or rate limiting.
