# Employee Leave Management System

A Flask REST API and a separate Flask browser client for submitting, tracking, and deciding employee leave requests. The browser sends jQuery AJAX requests only to the client app. The client stores the API JWT in a server-side filesystem session and forwards requests to the API; the JWT is never returned to browser JavaScript.

## Requirements

- Python 3.10 or newer
- A modern browser and network access to the jQuery, Bootstrap, and font CDNs used by the templates

Create a virtual environment and install the declared dependencies from the project root:

```bash
python3 -m venv .venv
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
python -m flask --app run.py init-db
python -m flask --app run.py create-admin
python -m  flask --app run.py create-employee
# Optional: add sample employees and requests (see below).
python -m flask --app run.py seed-demo
python run.py
```

Employees can also create accounts from the sign-in page; administrator accounts can only be created using the CLI. The account commands prompt for a name, email, and a non-empty password with no minimum length. Passwords are hashed before storage; strong passwords are recommended. No evaluation credentials are supplied or committed.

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

### Optional demo data

For local evaluation, after `init-db` and before starting the API, run this from `api_app` with the virtual environment activated and `API_JWT_SECRET` set:

```bash
python -m flask --app run.py seed-demo
```

Enter and confirm a password when prompted. The command creates five fictional employees (`demo.employee1@example.test` through `demo.employee5@example.test`), each with one Pending, one Approved, and one Rejected request. Sign in as any of these employees using the password you entered. Create an Admin separately using `create-admin`.

The command never changes an existing account: it skips matching email addresses, including their requests, and only creates missing demo employees. Running it again does not duplicate data or reset passwords. Use only a development database and stop the API before seeding; the running server's in-memory cache is not shared with the command.

## Data Model

The database has exactly two business tables: `Employee` and `LeaveRequest`. Employee roles are restricted to `Admin` and `Employee`; leave statuses are restricted to `Pending`, `Approved`, and `Rejected`. A leave request references one employee, and the ORM relationship is bidirectional. Unique email, required columns, foreign keys, role/status checks, and the date-range check are enforced. SQLite foreign-key enforcement is enabled.

`flask --app run.py init-db` creates the tables in the configured database. It is an initialization command, not a schema migration system; back up data before making schema changes.

## API Endpoints

All endpoints use JSON. Leave requests require `Authorization: Bearer <access-token>`; tokens expire after one hour.

| Method and path | Access | Behavior |
| --- | --- | --- |
| `POST /api/auth/login` | Public | Verify credentials and issue an API access token |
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

Both applications emit structured JSON logs to standard error and to separate files: `api_app/instance/logs/api.log` and `client_app/instance/logs/client.log`. Each file rotates at approximately 1 MiB, retaining up to three backups, and is ignored by Git. Authentication outcomes, denied actions, leave activity, and unexpected errors are logged without passwords, password hashes, JWTs, cookies, or configured secrets. To watch both files as events occur, run from the project root:

```bash
tail -f api_app/instance/logs/api.log client_app/instance/logs/client.log
```

The files are created when the applications start. Use private log storage and a host-managed logging solution for multi-process deployments; Python's rotating file handler is intended here for the single-process development servers. For systemd deployments, configure journald size and age limits and avoid retaining sensitive request payloads.

## Tests

The tests use Flask test clients and isolated SQLite databases; they do not require either development server to be started. Client integration tests route client requests into the API's actual Flask test client and database.

```bash
source .venv/bin/activate
python -m pytest -v
```

The suite covers API auth, CRUD, validation, ownership, role checks, terminal decisions, cache invalidation, client sessions, CSRF, expired tokens, and employee/admin workflows. Test databases and cache state are recreated per test.

Execution output and screenshots are in `screenshots/`. The AJAX/cache/denial screenshot includes an annotated trace of actual browser responses; the log screenshot renders actual JSON records from an isolated demonstration.

## Evaluation Demonstration

1. Start the API and client in separate terminals and show the two `Employee`/`LeaveRequest` tables in the initialized SQLite database.
2. Sign in as an Employee, submit a request, edit or cancel it while Pending, and show that the list and summary update without reloading the page.
3. Use an Employee token to try another employee's request ID and a decision request; show the API's denial and unchanged stored status.
4. Sign in as Admin, filter requests, approve or reject a Pending request, add a comment, and show the updated result in the Employee history.
5. Sign out and confirm protected pages redirect to sign-in. An expired API token clears the client session and returns a controlled 401 response.
6. Demonstrate the `cached` response field changing on repeat reads and after a mutation; run the cache pytest for repeatable evidence.
7. Show the JSON log output for authentication, a leave action, and a denied action, then run `python -m pytest -v`.

For deployment, use HTTPS, private persistent server-side session storage, managed secrets, a production WSGI server, and an appropriately configured production cache. The built-in Flask development servers and HTTP URLs are for local evaluation only.