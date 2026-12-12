# Employee Leave Management System

[![Tests](https://github.com/SharmaKabir/five-graded/actions/workflows/tests.yml/badge.svg)](https://github.com/SharmaKabir/five-graded/actions/workflows/tests.yml)

A Flask REST API and a separate Flask browser client for submitting, tracking, and deciding employee leave requests. The browser sends jQuery AJAX requests only to the client app. The client stores the API JWT in a server-side filesystem session and forwards requests to the API; the JWT is never returned to browser JavaScript.

## Requirements

- Python 3.10 or newer
- The existing project virtual environment (`.venv`)
- A modern browser and network access to the jQuery, Bootstrap, and font CDNs used by the templates

Install the declared dependencies from the project root:

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Configuration and Setup

Set a distinct, strong random secret for each application. Do not commit these values or put them in browser code.

In the API terminal:

```bash
source .venv/bin/activate
cd api_app
export API_JWT_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
python run.py
```

The API creates missing tables automatically when it starts. Open `http://127.0.0.1:5000/setup` in the browser client on first run to create one administrator account and one employee account. This setup page is available only while the database has no accounts; after setup, new public signups are restricted to employee accounts. Passwords are hashed before storage; strong passwords are recommended. No evaluation credentials are supplied or committed.

The API listens on `http://127.0.0.1:5001`. SQLite is the default database. `API_DATABASE_URI` may override it. The database and session files are local development data and are ignored by Git.

In a second terminal, from the project root:

```bash
source .venv/bin/activate
export CLIENT_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export API_BASE_URL="http://127.0.0.1:5001"
cd client_app
python run.py
```

Open `http://127.0.0.1:5000`. The browser-facing client and REST API are independently runnable. For HTTPS deployments, set `CLIENT_COOKIE_SECURE=1`; it remains disabled for local HTTP development. Configure `CLIENT_SESSION_DIR` to a private, persistent directory when deploying the client.

## Data Model

The database has exactly two business tables: `Employee` and `LeaveRequest`. Employee roles are restricted to `Admin` and `Employee`; leave statuses are restricted to `Pending`, `Approved`, and `Rejected`. A leave request references one employee, and the ORM relationship is bidirectional. Unique email, required columns, foreign keys, role/status checks, and the date-range check are enforced. SQLite foreign-key enforcement is enabled.

The API creates the tables in the configured database at startup. `flask --app run.py init-db` remains available for explicitly initializing an empty database, but it is not a schema migration system; back up data before making schema changes.

## API Endpoints

All endpoints use JSON. Leave requests require `Authorization: Bearer <access-token>`; tokens expire after one hour.

| Method and path | Access | Behavior |
| --- | --- | --- |
| `POST /api/auth/login` | Public | Verify credentials and issue an API access token |
| `POST /api/auth/setup` | First run only | Create the first Admin and Employee accounts; returns 409 after setup is complete |
| `POST /api/auth/signup` | Public | Create an employee account |
| `GET /api/auth/me` | Authenticated | Return the current user identity and role |
| `GET /api/leaves` | Employee / Admin | Employees see only their own records; Admins see all records. Supports status, employee ID, and date filters. |
| `POST /api/leaves` | Employee | Create a Pending request for the authenticated employee |
| `GET /api/leaves/{id}` | Owner / Admin | Read one request; another employee receives 404 |
| `PUT` or `PATCH /api/leaves/{id}` | Owner | Edit editable fields while Pending; status and admin comment are never employee-editable |
| `DELETE /api/leaves/{id}` | Owner | Cancel a Pending request |
| `PATCH /api/leaves/{id}/decision` | Admin | Approve or reject a Pending request, optionally with an admin comment |

An employee cannot make decisions. An Admin cannot alter a terminal decision. Validation and permissions are enforced by the API, independent of client-side controls. Expected validation, authentication, and authorization failures use JSON responses and appropriate 4xx status codes.

## Caching and Logging

The API caches leave-list reads for 30 seconds. Cache keys include the authenticated user, role, and normalized filters; employees cannot receive another employee's cached data. Create, update, cancel, approve, and reject operations clear the cache. The list response includes a `cached` boolean for the local demonstration. Run `python -m pytest -q api_app/tests/test_cache.py` to verify a repeat read is cached and a create returns fresh data.

Both applications emit structured JSON logs to standard error. Authentication outcomes, denied actions, leave activity, and unexpected errors are logged without passwords, password hashes, JWTs, cookies, or configured secrets. There are no application log files to rotate locally; retain output according to the host's log policy. For systemd deployments, configure journald size and age limits (for example, `SystemMaxUse` and `MaxRetentionSec`) and avoid retaining sensitive request payloads.

## Tests

The tests use Flask test clients and isolated SQLite databases; they do not require either development server to be started. Client integration tests route client requests into the API's actual Flask test client and database.

```bash
source .venv/bin/activate
python -m pytest -v
```

The suite covers API auth, first-run setup, CRUD, validation, ownership, role checks, terminal decisions, cache invalidation, client sessions, CSRF, expired tokens, and employee/admin workflows. Test databases and cache state are recreated per test.

## Evaluation Demonstration

1. Start the API and client in separate terminals and show the two `Employee`/`LeaveRequest` tables in the initialized SQLite database.
2. Sign in as an Employee, submit a request, edit or cancel it while Pending, and show that the list and summary update without reloading the page.
3. Use an Employee token to try another employee's request ID and a decision request; show the API's denial and unchanged stored status.
4. Sign in as Admin, filter requests, approve or reject a Pending request, add a comment, and show the updated result in the Employee history.
5. Sign out and confirm protected pages redirect to sign-in. An expired API token clears the client session and returns a controlled 401 response.
6. Demonstrate the `cached` response field changing on repeat reads and after a mutation; run the cache pytest for repeatable evidence.
7. Show the JSON log output for authentication, a leave action, and a denied action, then run `python -m pytest -v`.

For deployment, use HTTPS, private persistent server-side session storage, managed secrets, a production WSGI server, and an appropriately configured production cache. The built-in Flask development servers and HTTP URLs are for local evaluation only.