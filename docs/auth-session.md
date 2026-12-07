# Login session lifetime

Sessions end three hours after sign-in (`JWT_SESSION_EXPIRE_MINUTES=180`).
Password login, demo login and Google SSO use the same token issuer. Both access
and refresh JWTs carry the original absolute `session_exp`; rotating tokens does
not reset it. Access token expiration is capped at that deadline, and the backend
rejects access/refresh after it. `session_expires_at` is returned in Unix seconds.

The frontend persists tokens with the deadline in localStorage when Remember me
is enabled (default), or sessionStorage otherwise. Reloading and visiting `/login`
within the valid session redirects to `/app/dashboard`. A timer plus focus,
visibility and cross-tab storage listeners clear expired authentication and
redirect to `/login`, including idle pages. Refresh responses cannot restore a
logged-out session or extend its deadline.

Tokens created before this change lack `session_exp` and require one new sign-in.
Restart the backend after deployment to load the updated JWT configuration.
Closing the browser with Remember me disabled retains normal sessionStorage behavior.

Validation: backend unit tests cover initial issuance, refresh at two hours,
absolute expiry, token types and legacy tokens. Frontend Node tests simulate
reload, idle expiry, sleeping tabs, cross-tab logout and refresh races.
