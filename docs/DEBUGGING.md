# Week 1 debugging log

## Recorded exercise: validly signed token intended for a different API

**Symptom:** an authenticated profile request returns 401 even though a JWT was
provided.

**Hypothesis:** the token audience does not match the receiving API. A valid
signature alone is not sufficient authentication.

**Reproduction performed:** generated an in-memory lab token for fictional
employee `EMP002`, using the application's `create_access_token` function and
audience `different-api`. Called the actual `get_current_employee_id` function
with settings expecting `evabot-api`. No database was required.

**Debugger:** Python's built-in `pdb` was used with a breakpoint at the
`raise unauthorized from None` statement inside `get_current_employee_id`.
The Pylance debugger service was unavailable during this session.

Observed values at that breakpoint:

```text
settings.jwt_audience
'evabot-api'

type of the active exception
'InvalidAudienceError'

unauthorized.status_code
401

Observed safe response status: 401
```

Only the audience, exception type and status were inspected. No token, signing
key, password, or employee profile was printed.

**Root cause:** the token was issued for a different audience. PyJWT correctly
rejected it before repository access.

**Resolution:** issue a fresh token with the same issuer/audience configured on
the API. Do not disable audience, signature, issuer, or expiration validation.
For local setup, use the same `.env` and project directory for the token CLI
and API process. Restart the server after changing settings.

**Regression check:**

```powershell
.\.venv\Scripts\python.exe -m pytest --no-cov -q tests\test_api.py -k "invalid_token_claims and audience"
```

The test passes only when the endpoint rejects the wrong-audience token with
401. Its fixture uses audience `evabot-test-api`, independently of the local
`.env`.

### Repeat with the VS Code debugger

1. Select the project's `.venv` Python interpreter and enable pytest discovery.
2. Set a breakpoint on `raise unauthorized from None` in
   [the authentication dependency](../app/core/security.py).
3. In Test Explorer, debug `test_invalid_token_claims[audience]`.
4. Inspect only `settings.jwt_audience` and `unauthorized.status_code`.
   The test's `claims["aud"]` is `another-api`, while the receiver expects
   `evabot-test-api`. Do not capture the credentials or signing key.
5. Continue and confirm the test passes. Save your own screenshot or recording
   if your assessor requires video evidence.

## Other observed setup issues

| Observation | Evidence / action |
| --- | --- |
| Existing virtual environment had no pip | `python -m pip install` reported `No module named pip`; bootstrapped that environment with `python -m ensurepip`, then installation succeeded |
| No local PostgreSQL server detected | No PostgreSQL service/tools were found and local port 5432 was closed; user chose to install it later using the README |
| Database failure handling | Live Uvicorn smoke check against an intentionally unavailable database returned 503 with `database_unavailable`; logs contained `OperationalError` and a request ID, not SQL or credentials |

The live HTTP smoke check also confirmed `/` and `/docs` return 200,
`/openapi.json` documents HTTP bearer authentication, and `/me/profile` without
credentials returns 401. The temporary server shut down cleanly.

**Not claimed:** a successful connection to a real PostgreSQL server, a
reviewed pull request, or a debugging video. Run the optional PostgreSQL test
after local installation and capture any additional submission evidence yourself.
