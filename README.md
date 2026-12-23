# EVABOT - Week 2 FastAPI

A versioned employee, policy and holiday API for the FDE lab. Uses PostgreSQL
for persistence, SQLModel for database access, Pydantic response contracts,
pagination and JWT bearer authentication.

## Scope

| Method | Endpoint | Authentication | Behavior |
| --- | --- | --- | --- |
| GET | `/` | Public | Preserves the original welcome response |
| GET | `/health` | Public | Checks a database connection; returns 503 when unavailable |
| GET | `/me/profile` | Bearer JWT | Returns only the employee identified by the verified token |
| GET | `/policies` | Bearer JWT | Lists policies active for the employee's country |
| GET | `/holidays` | Bearer JWT | Lists holidays for the employee's country |
| POST | `/dev/token` | Development opt-in | Issues a token for an existing employee; disabled by default |

Policy and holiday routes accept `limit` (1-100) and `offset` (0 or greater).
Holiday queries also accept an optional `year` from 2000 to 2100. Responses
include `X-API-Version: 1` to identify the API version.

## Structure

```text
app\
  api\routes.py             HTTP routes and dependency wiring
  core\config.py            Validated environment settings
  core\security.py          JWT verification and local token creation
  core\http.py              Safe errors, request IDs and request logging
  models\employee.py        SQLModel database table
  models\hr.py              HR catalog tables
  schemas\profile.py        Public Pydantic response contract
  repositories\employees.py Database queries and manager-name join
  services\profiles.py      Own-profile business logic
  db.py                     Engine and request-scoped sessions
  cli.py                    Table creation, synthetic seed and local tokens
  main.py                   Application setup and lifecycle
migrations\                 Alembic schema revisions
alembic.ini                 Alembic configuration
tests\                      API, CLI and optional PostgreSQL integration tests
main.py                     Compatible Uvicorn entry point
```

Request flow: **route -> service -> repository -> PostgreSQL**.
Shared functionality lives in `core`; there is no unnecessary generic utility layer.
Database queries use synchronous routes/dependencies so blocking calls run in
FastAPI's thread pool. Profile retrieval uses one indexed query with a self-join
to return the manager's name instead of their internal ID.

## 1. Install PostgreSQL on Windows

DBeaver is a database client, **not** a PostgreSQL server.

1. Download the Windows installer from the
   [official PostgreSQL website](https://www.postgresql.org/download/windows/).
2. Install a supported PostgreSQL version (for example 17 or 18). Select the
   **PostgreSQL Server** and **Command Line Tools** components. pgAdmin and
   Stack Builder are optional.
3. Keep port `5432` unless another application already uses it. Set a strong
   password for the administrative `postgres` user. Enter it locally; never
   commit it or paste it into chat.
4. Finish installation and confirm the PostgreSQL service is running in Windows
   **Services**. Do not expose port 5432 to the internet.

No PostgreSQL installation or machine-wide configuration has been performed by
this project.

## 2. Create the local database in DBeaver

1. In DBeaver, choose **New Database Connection -> PostgreSQL**.
2. Use host `localhost`, port `5432`, database `postgres`, user `postgres`, and
   the password chosen during installation. Allow DBeaver to download its
   PostgreSQL driver if prompted. Click **Test Connection**, then **Finish**.
3. Under the connection, open **Roles** (sometimes under **Security**). Create a
   login role named `evabot` and enter a separate strong password in the role
   editor. Enable login, but do **not** grant superuser, create-role, or
   create-database privileges.
4. Right-click **Databases -> Create New Database**. Use name `evabot` and
   owner `evabot`. If Databases is hidden, enable **Show all databases** in the
   connection's PostgreSQL settings and reconnect.
5. Create a second DBeaver connection with database `evabot`, user `evabot`, and
   that role's password. Test the connection.

Alternatively, after creating the login role through DBeaver's role editor,
run this as `postgres` against the `postgres` database, with **Auto-commit on**:

```sql
CREATE DATABASE evabot OWNER evabot;
```

PostgreSQL does not permit `CREATE DATABASE` inside a transaction. The database
owner can create the lab's tables; the application does not need superuser
access. For production, use migrations under a separate owner and a more
restricted runtime role.

## 3. Install Python dependencies

Use Python **3.11 or newer**. The project was tested locally with Python 3.14.
From the project directory in PowerShell:

```powershell
# Only create the environment if it does not already exist:
python -m venv .venv

.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

If that environment reports `No module named pip`, run
`.\.venv\Scripts\python.exe -m ensurepip` and retry installation. Activation is
not required for any command below.

## 4. Configure your environment

```powershell
# Only copy if .env does not already exist:
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Edit `.env` locally:

- Set `DATABASE_URL` to
  `postgresql+psycopg://evabot:YOUR_URL_ENCODED_PASSWORD@localhost:5432/evabot`.
  URL-encode special characters in the password, for example `@` becomes `%40`.
- Paste the generated random value into `JWT_SECRET` (minimum 32 characters).
- Keep `JWT_ISSUER=evabot-local` and `JWT_AUDIENCE=evabot-api`.
- Tokens last 30 minutes by default, configurable from 1 to 60 minutes.

Start commands from the project directory so `.env` is found. The real `.env`
is ignored by Git. There are deliberately no usable default credentials.
Missing or invalid settings cause startup to fail rather than bypass security.

## 5. Migrate the database and add synthetic data

Alembic tracks schema changes in `alembic_version`. Make a backup before
migrating an existing database; migration commands modify the database
identified by `DATABASE_URL` in `.env`.

### New, empty database

Apply the migrations, then seed:

```powershell
.\.venv\Scripts\python.exe -m app.cli init-db
.\.venv\Scripts\python.exe -m app.cli seed
```

`init-db` applies pending migrations and can be run again safely.

### Existing database created before Alembic

Back up the database first. For an unversioned database containing either
the original `employees` table alone or all five EVABOT tables, run:

```powershell
.\.venv\Scripts\python.exe -m app.cli adopt-db
```

The command compares the existing tables with the baseline, records the
matching revision, then applies pending migrations without recreating existing
tables. It rejects partial table sets, schema differences, already-versioned
databases, and later migration histories rather than guessing. Alembic's
comparison cannot detect every database feature (for example, all triggers or
check constraints); review customizations separately. If adoption is rejected,
do not use `stamp` to bypass the mismatch: investigate the schema first.

After adoption, run the `seed` command above if synthetic data is needed.
Check the recorded revision with:

```powershell
.\.venv\Scripts\python.exe -m alembic current
```

For future schema changes, update the models, create a revision with
`.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "describe change"`,
review and adjust the generated migration, then run `init-db`. Autogeneration
is a starting point, not a substitute for reviewing data preservation.

The seed command is repeatable and does not overwrite existing employees:

| Employee | Name | Country | Reporting manager |
| --- | --- | --- | --- |
| EMP001 | Alex Morgan | GB | None |
| EMP002 | Priya Shah | IND | Alex Morgan |

All records are fictional and use `example.test` email addresses. No DOB,
salary, government ID, or other confidential fields are stored.

Country-code columns support up to three characters. India uses `IND` across
employees, locations, policies and holidays; the existing UK code remains `GB`.
Migration `0003_country_codes` widens these columns and converts existing `IN`
values to `IND` without changing record IDs or other data. Use `init-db` to apply it
to an already-versioned database. Resource codes such as `IN-HOLIDAY` are unchanged.

In the `evabot` DBeaver connection, refresh **Schemas -> public -> Tables** and run:

```sql
SELECT employee_id, full_name, country_code, manager_id
FROM employees
ORDER BY employee_id;
```

`manager_id` exists only in storage; it is never part of the public profile.

## 6. Run and try the API

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --no-access-log --log-level info --log-config logging.ini
```

Open [Swagger UI](http://127.0.0.1:8000/docs). The server binds to localhost by
default. `--no-access-log` prevents Uvicorn logging raw URLs/query strings;
the application emits safe request summaries instead.

In another PowerShell terminal:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
$token = .\.venv\Scripts\python.exe -m app.cli token --employee-id EMP002
$headers = @{ Authorization = "Bearer $token" }
Invoke-RestMethod http://127.0.0.1:8000/me/profile -Headers $headers
```

For Swagger UI, click **Authorize** and paste just the token, without the
`Bearer ` prefix.

### Generate tokens in Swagger (local development and reviewers)

After configuring your local database and JWT secret, migrating and seeding,
set `ENABLE_DEV_TOKEN_ENDPOINT=true` in your local `.env`. Restart the server
to load the setting. Keep the server bound to `127.0.0.1`.

In Swagger, open **Development only -> POST /dev/token**, click **Try it out**,
and submit:

```json
{"employee_id": "EMP001"}
```

Copy `access_token` from the response into **Authorize**. Use `EMP002` to test
the India employee instead. The response also includes `token_type: "bearer"`
and `expires_in` in seconds. Unknown employees return 404; invalid input returns
422. When disabled, the endpoint returns 404 but remains documented in Swagger.

Reviewers use their own local `.env`, database and generated signing secret;
no shared credentials or code changes are needed. This endpoint requires no
password and lets **any caller impersonate an existing employee**. It is not
real authentication. Never enable it on a deployed or network-shared server.
Set `ENABLE_DEV_TOKEN_ENDPOINT=false` when finished. The CLI remains available.

Expected profile:

```json
{
  "employee_id": "EMP002",
  "full_name": "Priya Shah",
  "email": "priya.shah@example.test",
  "job_title": "Software Engineer",
  "department": "Engineering",
  "country_code": "IND",
  "location": "Bengaluru",
  "reporting_manager": "Alex Morgan"
}
```

The token command is **local lab administration**, not an employee login
endpoint. Anyone with the signing secret and CLI access is trusted to issue
tokens for seeded employees. Do not deploy this mechanism as enterprise
sign-in. For production, use an established identity provider such as Entra ID,
validate its tokens, enforce HTTPS, and keep secrets in a managed secret store.
Never put tokens in URLs or commit/capture them in screenshots.

### Errors and privacy

- Missing, invalid, expired or incorrectly scoped JWT: **401**.
- Verified subject without an employee record: **404**.
- Supplying any query parameters to `/me/profile`, including another employee's
  ID: **422**. Headers such as `X-Employee-ID` cannot override token identity.
- Arbitrary employee-ID profile routes are not exposed: **404**.
- Database failure: **503**, without SQL or connection details.
- Unexpected failure: **500**, with a safe message and a logged exception type.
- Every response includes `X-Request-ID` and `Cache-Control: no-store`.
- Logs contain only generated request IDs, route templates, method, status,
  duration, and safe error categories/types. They exclude tokens, raw URLs,
  query values, database credentials, and profile bodies.

Example:

```json
{
  "error": {
    "code": "unauthorized",
    "message": "A valid bearer token is required"
  },
  "request_id": "generated-uuid"
}
```

## 7. Run tests and lint

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check app tests migrations main.py
.\.venv\Scripts\python.exe -m ruff format --check app tests migrations main.py
```

The default tests use isolated temporary SQLite files, never the configured
application database. They exercise Alembic migrations and adoption, the real
HTTP routes, sessions, repository, manager join, service, seed and token CLI.
They check exact response fields,
own-profile authorization, invalid tokens, safe failure responses, and log privacy.
Pytest enforces **at least 80% application coverage**.

### Optional real PostgreSQL integration test

After installing PostgreSQL, create a **separate database** `evabot_test` owned
by `evabot` in DBeaver. Then set `TEST_DATABASE_URL` in the same PowerShell
terminal used to run pytest. To reuse the local URL without printing its password:

```powershell
$env:TEST_DATABASE_URL = .\.venv\Scripts\python.exe -c "from sqlalchemy.engine import make_url; from app.core.config import get_settings; print(make_url(str(get_settings().database_url)).set(database='evabot_test').render_as_string(hide_password=False))"
.\.venv\Scripts\python.exe -m pytest
Remove-Item Env:\TEST_DATABASE_URL
```

The test creates a uniquely named schema, persists seed data, exercises the
health/profile API against PostgreSQL, and drops only that schema afterwards.
It requires create-schema permission on the test database. Never point it at
production. Without `TEST_DATABASE_URL`, it is explicitly skipped, not reported
as PostgreSQL verification. See [the integration test](tests/test_postgres.py).

## Week 1 submission evidence

- **Code and contracts:** layered API and explicit Pydantic profile schema.
- **Tests:** save the pytest coverage output; real PostgreSQL validation remains
  pending until the server is installed and the integration test is run.
- **Debugging:** see the [debugging log and repeatable exercise](docs/DEBUGGING.md).
- **Git workflow:** create a feature branch, commit the implementation without
  `.env`, push to your own remote, and open a pull request for a human review.
  Run tests and lint before requesting review; merge only after approval.
  Do not claim a reviewed PR until an actual reviewer has reviewed it.
- **Running API:** after local setup, capture `/health`, the authorized profile,
  and a rejected cross-employee request in Swagger without showing a token.

No remote repository, commits, reviewed pull request, or debugging video has
been created automatically.
