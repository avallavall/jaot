# Use Case: Signup, Email Verification, Login, Token Refresh

> Authentication flow: email signup, verification, login, JWT + refresh tokens.

## Diagram

```mermaid
sequenceDiagram
    participant User as User
    participant Frontend as Frontend (/signup, /login)
    participant API as API /api/v2/auth
    participant DB as PostgreSQL
    participant Email as Email Service
    participant JWT as JWTService

    User->>Frontend: Enter name, organization, email + password
    Frontend->>API: POST /auth/signup/email {email, name, organization_name, password, confirm_password, tos_accepted}
    API->>API: rate limit per address, REGISTRATION_ENABLED (503 when closed and there is no invite)
    API->>DB: SELECT * FROM users WHERE email=?
    alt Email exists
        API->>Frontend: 400 "Email already registered"
    end
    API->>API: hash_password(password) via Argon2id
    API->>DB: CREATE Organization {id='org_...'} + User {id='usr_...', email, password_hash}
    API->>JWT: create access token (user_id, org_id) + refresh token (jti)
    API->>DB: INSERT RefreshToken {user_id, jti, expires_at}
    API->>Email: verification link (token of type 'verify')
    Email-->>User: Email with link: /verify-email?token=...
    API->>Frontend: 201 {user_id, organization_id, email_verified: false} + session cookies

    Frontend->>Frontend: Redirect to the page asked for, or /studio (a banner asks to verify the address)

    User->>Email: Click verification link
    Email->>Frontend: Opens /verify-email?token=...
    Frontend->>API: POST /auth/verify-email {token}
    API->>JWT: decode token, check type and address fingerprint
    API->>DB: UPDATE users SET email_verified=true, email_verified_at
    API->>Frontend: 200 {message: "Email verified successfully"}

    note over User,API: --- LOGIN FLOW ---

    User->>Frontend: Enter email + password
    Frontend->>API: POST /auth/login/email {email, password, remember_me}
    API->>DB: SELECT * FROM users WHERE email=?
    alt Account locked
        API->>Frontend: 423 "Account temporarily locked"
    end
    API->>API: verify_password(input, user.password_hash)
    alt Password OK
        API->>API: reset failed_login_attempts
        API->>JWT: create access + refresh tokens
        API->>DB: INSERT RefreshToken {user_id, jti, expires_at}
        API->>Frontend: 200 {user, organization} + session cookies
    else Password WRONG
        API->>DB: increment failed_login_attempts
        alt attempts >= MAX (5)
            API->>DB: UPDATE users SET locked_until = now() + 15min
        end
        API->>Frontend: 401 "Invalid email or password"
    end

    Frontend->>Frontend: Redirect to the page asked for, or the default landing page

    note over User,API: --- REFRESH TOKEN FLOW ---

    Frontend->>API: any request with an expired access token
    API->>Frontend: 401
    Frontend->>API: POST /auth/refresh (cookie jaot_refresh_token)
    API->>JWT: decode refresh token → jti
    API->>DB: SELECT user FOR UPDATE, then UPDATE refresh_tokens SET revoked=true WHERE jti=? AND NOT revoked
    alt Token unknown or already revoked
        API->>Frontend: 401 + session hint cookie removed
    else
        API->>DB: INSERT RefreshToken {new jti} (rotation)
        API->>Frontend: 200 + new session cookies
        Frontend->>API: retry the original request
    end
```

## Critical Points

### Validation
- **Password**: minimum 12 characters, with mixed case, a digit or a symbol (`app/schemas/auth.py`)
- **Terms**: `tos_accepted` must be true (400 otherwise)
- **Rate limiting**: `AUTH_SIGNUP_RATE_LIMIT_PER_MINUTE` / `_PER_DAY` and `AUTH_LOGIN_RATE_LIMIT_PER_MINUTE` / `_PER_DAY`, per address (check_rate_limit)
- **Invites**: a signup with `invite_token` creates the account inside the inviting organization and joins the workspace. It works while registration is closed. The signup page asks `POST /auth/signup/invite` what the link leads to, and `/join/<token>` asks `POST /workspaces/invites/preview` before it joins
- **Ownership**: an owner cannot delete their account while other people are active in the organization. `POST /organization/transfer-ownership` hands it over first (`app/services/ownership_service.py`)

### Security
- **Argon2id**: OWASP parameters (not bcrypt)
- **JWT**: HS256 with JWT_SECRET; access token 30 minutes by default (`JWT_ACCESS_TOKEN_EXPIRE_MINUTES`)
- **Refresh tokens**: a JWT with a `jti`; the `refresh_tokens` row holds the `jti`, `expires_at` (7 days, 30 with "remember me") and `revoked`. Each refresh rotates it
- **Cookies**: `jaot_access_token` (path `/`) and `jaot_refresh_token` (path `/api/v2/auth`): httpOnly + Secure (prod), SameSite=Lax. The tokens are not in the response body
- **Account lockout**: 5 failures → 15 min lock (failed_login_attempts counter), answered with 423

### Recovery
- If the refresh token is revoked, expired or unknown: 401 → re-login required
- Logout: `POST /auth/logout` sets `revoked=true` on the refresh token and clears the cookies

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

- `app/api/v2/auth.py` — `POST /auth/signup/email` (signup + org creation), `POST /auth/verify-email`, `POST /auth/login/email`, `POST /auth/refresh`, `POST /auth/logout`
- `app/services/auth/password_service.py:PasswordService` — hash/verify Argon2id
- `app/services/auth/jwt_service.py:JWTService` — encode/decode JWT
- `app/models/user.py:User` — password_hash, email_verified, locked_until
- `app/models/refresh_token.py:RefreshToken` — jti, expires_at, revoked
- `app/models/organization.py:Organization` — created at signup
