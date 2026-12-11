# B.L.A.S.T. Security Policy

> **⚠️ MANDATORY READING FOR ALL AI AGENTS WORKING ON THIS PROJECT.**
>
> This document defines security rules that protect the application and its users.
> These rules were established through a formal security audit and approved by the
> project owner. They must not be weakened, bypassed, or removed.
>
> **If a proposed change would violate any rule below, the AI agent MUST:**
> 1. Stop and explain to the user what the rule is and why it exists.
> 2. Explain why the proposed change would violate it.
> 3. Propose an alternative approach that maintains the same protection, or explain
>    what alternate safeguards would replace the current one.
> 4. Wait for explicit, affirmative user consent before proceeding.
>
> **Do NOT proceed with changes that violate these rules without user approval.**

---

## Rule 1: No SQL Injection via String Interpolation

**Files affected:** `src/soil_service.py`, `src/gdd.py`

**Rule:** Never insert external or dynamic values directly into SQL query strings
using f-strings, `.format()`, or string concatenation. Always use parameterized
queries (`?` placeholders) or validate that the value is a safe type (e.g., cast
to `int`) before embedding.

**Why:** A malicious or corrupted value could alter the SQL query's meaning,
potentially reading, modifying, or deleting data. Even when the query targets an
external API (like USDA SDA), this pattern is dangerous.

**Current protections:**
- `soil_service.py`: The `mukey` value is cast to `int()` before use in the query,
  ensuring only numeric values can pass through.
- `gdd.py`: The column name is validated against an allowlist (`[32, 50, 55]`)
  before being used in the query.

---

## Rule 2: Flask Debug Mode Must Be Disabled

**Files affected:** `src/app.py`

**Rule:** The Flask application must never run with `debug=True` in any
configuration that could be accessed by other people or machines.

**Why:** Flask's debug mode exposes an interactive Python console in the browser
when an error occurs. This console allows anyone to execute arbitrary code on
the computer running the server — reading files, deleting data, installing
malware, etc. Even the PIN protection can be reverse-engineered.

**Current protection:**
- `app.py`: `debug=False` is hardcoded with a security comment.

---

## Rule 3: HTML Output Must Be Escaped

**Files affected:** `src/report_generator.py`, any file generating HTML

**Rule:** Any user-supplied or external data inserted into HTML must be escaped
using `html.escape()` or equivalent before insertion. This includes tree species
names, risk factor descriptions, soil data, and any text that could contain
special characters like `<`, `>`, `&`, or `"`.

**Why:** Without escaping, a value containing HTML/JavaScript (like
`<script>alert('hack')</script>`) would execute in the user's browser when they
view the report. This is called Cross-Site Scripting (XSS).

**Current protection:**
- `report_generator.py`: All user-supplied values are passed through
  `html.escape()` before insertion into the HTML template.

---

## Rule 4: Network Binding and Authentication

**Files affected:** `src/app.py`

**Rule:** The server must only listen on `127.0.0.1` (localhost) unless one of
the following is true:
- A network-level access control is in place (e.g., Tailscale VPN), in which
  case `0.0.0.0` is acceptable.
- Full authentication (username/password or equivalent) has been implemented,
  in which case public deployment is acceptable.

**Why:** The application has no login system. If the server listens on `0.0.0.0`
(all network interfaces) without protection, anyone on the same network can
access all API endpoints — triggering external API calls, adding/deleting pest
models, and consuming resources.

**Current protection:**
- `app.py`: `host='127.0.0.1'` is hardcoded with a security comment.

**Future deployment notes:**
- **Home network (phone access via Tailscale):** Change host to `0.0.0.0` and
  install Tailscale. No code-level authentication needed — Tailscale provides it.
- **Public website:** Full authentication, CSRF protection, HTTPS, and rate
  limiting must be implemented before deployment.

---

## General Principles

1. **Never expose raw Python exception messages to users.** Log them server-side;
   return generic error messages to the client.
2. **Always use timeouts on external HTTP requests** (`timeout=10` or similar).
3. **Close database connections properly** using `try/finally` or context managers.
4. **Do not use `sys.path` manipulation** in new code. Use proper package imports.
5. **Replace `print()` debugging with `logging` module** in new code.

---

## Change Log

| Date | Rule | Change | Approved By |
|------|------|--------|-------------|
| 2026-02-15 | Rule 1 | Initial: `int()` cast on mukey in soil_service.py | User (Andrew) |
| 2026-02-15 | Rule 2 | Initial: Set `debug=False` in app.py | User (Andrew) |
| 2026-02-15 | Rule 3 | Initial: `html.escape()` on all values in report_generator.py | User (Andrew) |
| 2026-02-15 | Rule 4 | Initial: `host='127.0.0.1'` enforced in app.py | User (Andrew) |
