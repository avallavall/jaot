# Use Case: Signup, Email Verification, Login, Token Refresh

> Authentication flow: email signup, verification, login, JWT + refresh tokens.

## Diagram

```mermaid
sequenceDiagram
    participant User as User
    participant Frontend as Frontend (/signup)
    participant API as POST /api/v2/auth/signup
    participant DB as PostgreSQL
    participant Email as Email Service
    participant JWT as JWTService
    
    User->>Frontend: Enter email + password
    Frontend->>API: POST /signup {email, password, name}
    API->>API: validate_email_format()
    API->>DB: SELECT * FROM users WHERE email=?
    DB-->>API: null (does not exist)
    API->>API: hash_password(password) via Argon2id
    API->>DB: CREATE User {id='usr_...', email, password_hash, organization_id='org_...'}
    DB-->>API: user + organization created
    API->>DB: CREATE APIKey (org default key)
    API->>DB: CREATE Workspace (org default workspace)
    API->>JWT: encode_access_token(user_id, org_id)
    JWT-->>API: access_token (JWT)
    API->>JWT: encode_refresh_token(user_id)
    JWT-->>API: refresh_token (opaque)
    API->>DB: INSERT RefreshToken {user_id, token_hash, revoked_at=null}
    API->>Email: send_verify_email_link {email, token}
    Email-->>User: Email with link: /verify?token=...
    API->>Frontend: 201 {access_token, refresh_token, user}
    
    Frontend->>Frontend: Store tokens in httpOnly cookies
    Frontend->>Frontend: Redirect to /verify-email
    
    User->>Email: Click verification link
    Email->>Frontend: Redirects to /verify?code=...
    Frontend->>API: POST /verify-email {code}
    API->>DB: VERIFY email_verification_token(code)
    DB->>DB: UPDATE users SET email_verified=true
    DB-->>API: user verified
    API->>Frontend: 200 {message: "Email verified"}
    
    note over User,API: --- LOGIN FLOW ---
    
    User->>Frontend: Enter email + password
    Frontend->>API: POST /login {email, password}
    API->>DB: SELECT * FROM users WHERE email=?
    DB-->>API: user found
    API->>API: verify_password(input, user.password_hash)
    alt Password OK
        API->>API: reset failed_login_attempts
        API->>JWT: encode tokens
        API->>DB: INSERT RefreshToken
        API->>Frontend: 200 {access_token, refresh_token}
    else Password WRONG
        API->>API: increment failed_login_attempts
        alt attempts >= MAX (5)
            API->>DB: UPDATE users SET locked_until = now() + 15min
        end
        API->>Frontend: 401 "Invalid credentials"
    end
    
    Frontend->>Frontend: Store tokens in httpOnly cookies
    Frontend->>Frontend: Redirect to /dashboard
    
    note over User,API: --- REFRESH TOKEN FLOW ---
    
    Frontend->>API: GET /me {cookies: {refresh_token}}
    alt Access token expired
        API->>API: JWTService.decode(access_token) → exp check
        API->>DB: SELECT * FROM refresh_tokens WHERE token_hash=?
        DB-->>API: RefreshToken (revoked_at IS NULL)
        API->>JWT: encode_new_access_token(user_id, org_id)
        JWT-->>API: new access_token
        API->>Frontend: 200 {user, new_access_token}
    else Access token valid
        API->>Frontend: 200 {user}
    end
```

## Critical Points

### Validation
- **Email format**: RFC 5322 regex
- **Password strength**: minimum 8 characters, complexity (no in-app validation, hash only)
- **Rate limiting**: 5 signup/login per IP per minute (check_rate_limit)

### Security
- **Argon2id**: memory + time params via config (not bcrypt)
- **JWT**: HS256 with JWT_SECRET, exp=1h
- **Refresh tokens**: SHA-256 hash in DB, opaque to the client, never expire (revoke only)
- **Cookies**: httpOnly + Secure (prod), SameSite=Lax
- **Account lockout**: 5 failures → 15 min lock (failed_login_attempts counter)

### Recovery
- If refresh_token revoked (logout): 401 → re-login required
- If refresh_token does not exist: 401 (token expired or invalid)
- Logout: UPDATE refresh_tokens SET revoked_at=now()

## Account self-service (signed in)

- **Change password** — `POST /auth/password` with `current_password` and
  `new_password`. A wrong current password answers 403
  (`auth.wrong_current_password`), not 401, because the web client reads 401 as
  "session expired". Every other refresh token of the user is revoked. The
  current one (read from the `jaot_refresh_token` cookie, whose path is
  `/api/v2/auth`) is kept. Other sessions last at most until their access token
  expires (30 minutes by default). API keys are not sessions and keep working;
  they are revoked on their own. The change locks the user row first, as
  `/auth/refresh` and `/auth/reset-password` do, so a rotation in flight cannot
  leave behind a new token that the revocation misses.
- **Change email** — `POST /auth/email` with `new_email` and `current_password`.
  Nothing changes yet. A token of type `email_change` goes to the new address.
  It carries fingerprints of the current address and password, so it works once
  and dies if the password changes first. It also carries a nonce stored in
  `users.email_change_nonce`: asking again stores a new one, so only the latest
  link works, and using a link clears it. The current address gets a notice.
  Opening the link calls `POST /auth/verify-email`, which switches the address
  and marks it verified (409 `auth.email_taken` if another account took it in
  between).
- **Resend verification** — `POST /auth/resend-verification`. Signed-in only, so
  it reveals nothing about which addresses have accounts. A verified address
  gets `already_verified: true` and no email. Verification tokens now carry an
  address fingerprint (`ef`): a link sent to an address the account no longer
  has verifies nothing. Older tokens without `ef` still work.
- **Rate limits** — `AUTH_ACCOUNT_CHANGE_RATE_LIMIT_PER_MINUTE` / `_PER_DAY`
  (per user, both changes) and `AUTH_ACCOUNT_EMAIL_RATE_LIMIT_PER_HOUR` (per
  user, resend and email-change links; email-change links are also counted per
  new address, so several accounts cannot flood one inbox).

## Admin-created accounts

`POST /admin/users` requires an email address and sends an invitation: a token
of type `invite` (7 days, same password fingerprint as a reset token, so it works
once, plus the fingerprint of the address it went to, so it dies if the address
is corrected) that opens `/reset-password`. `POST /auth/reset-password` accepts it and
marks the address verified. `POST /admin/users/{id}/invitation` sends it again
to an active account that still has no password.

## Session hint cookie

`jaot_session=1` (not httpOnly, path `/`, no secret) is set with the session
cookies on login, signup and refresh, with the refresh cookie's lifetime. It is
removed on logout, account deletion and any refused refresh. The frontend asks
`/auth/me` on page load only when the hint, a stored API key or cached sign-in
info (`jaot_user_info`) is present. Anonymous page views make no auth call. A
page wrapped in `ProtectedRoute` always asks (`ensureSession`) before it
redirects to `/login`, and a successful `/auth/me` on a cookie session sets the
hint when it is missing. That is how a session from before the hint existed is
found.

## Links in the log (DEBUG only)

Every email that carries a link goes through `send_link_email`
(`app/services/email_service.py`). With `DEBUG=True` and the console backend, or
a failed send, the link is logged at INFO. With `DEBUG=False` it is never logged.

## Relevant Files

- `app/api/v2/auth.py:signup()` — signup + org creation + APIKey
- `app/api/v2/auth.py:verify_email()` — consume token, mark verified
- `app/api/v2/auth.py:login()` — authentication + token issuance
- `app/api/v2/auth.py:refresh()` — renew access token
- `app/services/auth/password_service.py:PasswordService` — hash/verify Argon2id
- `app/services/auth/jwt_service.py:JWTService` — encode/decode JWT
- `app/models/user.py:User` — password_hash, email_verified, locked_until
- `app/models/refresh_token.py:RefreshToken` — token_hash, revoked_at
- `app/models/organization.py:Organization` — created at signup
