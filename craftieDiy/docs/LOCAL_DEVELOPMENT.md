# Local development

## Database state and images

There is no SQL dump, backup, or catalog seed file in this repository. The two
SQL files under `backend/migrations` are schema changes, not data backups.
Product and category image URLs are stored in the database; no Cloudinary
product URLs are embedded in the source tree. The optional sample catalog seed
therefore leaves image URLs empty rather than replacing them with dummy URLs.
If you still have an external database export, restore it before running the
sample seed.

The models are registered by `backend/app.py`. `flask --app app init-db` calls
SQLAlchemy `create_all()` to create missing tables from the current models; it
does not drop tables, replace rows, or apply schema changes to existing tables.
The SQL migrations are for older database schemas only and must be applied
once, in filename order, when restoring a schema that predates those columns.
A newly initialized database already includes the current model columns. For a
restored or previously initialized database, also apply
`backend/migrations/20261115_custom_order_status_history.sql` once to backfill
the current status for existing custom orders; it does not fabricate earlier
status changes that were never stored. Apply
`backend/migrations/20261115_order_dispatch_dates.sql` once to add expected
dispatch dates and actual shipped timestamps for normal orders. It backfills
expected dispatch dates from each existing order's UTC creation timestamp
converted to India Standard Time, plus 15 calendar days; it does not invent
shipped timestamps for older orders.

`flask --app app seed-catalog` inserts a small sample catalog only when both
categories and products are empty. If either table already contains rows, it
reports that the seed was skipped and makes no catalog changes.

## One-time setup (PowerShell)

Install MySQL Server 8 and make sure its service is running. Then create the
database using a local MySQL administrator account (the password is prompted,
not stored in this command):

```powershell
Get-Service MySQL80
Start-Service MySQL80
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS craftiediy CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
```

In `backend/.env`, set `DATABASE_URL` to the local MySQL account and database,
for example `mysql+pymysql://<user>:<password>@127.0.0.1:3306/craftiediy`.
Replace both placeholders; URL-encode special characters in the username or
password. Keep `DATABASE_SSL=false` locally. Set `SECRET_KEY` and
`JWT_SECRET_KEY` to separate random values. To create a local admin during
database initialization, also set `ADMIN_EMAIL` and `ADMIN_PASSWORD`.
Development mode rejects non-local database hosts to prevent accidental use of
an old cloud database URL.

If `backend/.env` does not exist, copy `backend/.env.example` to that path and
edit the local settings. Do not overwrite an existing `.env` blindly.

## Start the backend

From the repository root, create and activate a virtual environment, install
the backend requirements, and initialize the schema:

```powershell
cd D:\craftie-diy\craftieDiy\backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
flask --app app init-db
flask --app app seed-catalog
python app.py
```

The API listens on `http://localhost:5000`. `seed-catalog` is optional if you
restored original data.

## Start the frontend

The frontend `.env` should contain:

```dotenv
VITE_API_BASE_URL=http://localhost:5000
```

`crafty/frontend/.env.example` has this local value; copy it to `.env` only if
the local file is missing. In a second PowerShell window:

```powershell
cd D:\craftie-diy\crafty\frontend
npm install
npm run dev
```

Vite runs at `http://localhost:5173`, which is allowed by the Flask CORS
configuration. Restart Vite after changing `.env`.

## Product API smoke checks

With the backend running and sample data initialized, these URLs exercise the
catalog handlers:

```powershell
Invoke-RestMethod http://localhost:5000/api/products
Invoke-RestMethod http://localhost:5000/api/products/
Invoke-RestMethod http://localhost:5000/api/products/bestsellers
Invoke-RestMethod 'http://localhost:5000/api/products/search?q=Handmade'
```

Related products require a real product ID; use
`http://localhost:5000/api/products/1/related` for the first sample product.
`/api/products//related` has no product ID and is not a valid related-products
URL. Database/server errors are logged by Flask and returned to the frontend as
an error instead of an empty catalog.

## Custom order tracking tests

The backend tracking tests use an isolated in-memory SQLite database and do not
modify the configured MySQL database:

```powershell
cd D:\craftie-diy\craftieDiy\backend
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```
