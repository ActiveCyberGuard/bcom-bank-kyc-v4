# Security

Security-by-design. All data is synthetic; never connect real national-ID or sanctions databases.

## Controls implemented and where they are verified

| Control | Implementation | Verified by |
|---|---|---|
| Password hashing | Argon2id (`argon2-cffi`), rehash-on-login, 12+ char policy | `test_auth.py` |
| Session management | 30-minute JWT, pinned algorithm, `jti` revocation on logout, inactive users rejected | forged / `alg:none` / expired token tests |
| Brute-force protection | 5 failures lock 15 min; per-IP limiter in app **and** Nginx `limit_req` | lockout + rate-limit tests |
| User enumeration | identical response for unknown user / wrong password; dummy hash verify for timing | `test_wrong_password_and_unknown_user_same_response` |
| RBAC | `require_roles()` on every protected route; denied attempts audited | `test_users_rbac.py` |
| Maker-checker | creator cannot decide own application; reviewers/compliance routed by risk | `test_kyc_workflow.py` |
| Encryption at rest | AES-256-GCM for PII and documents; AAD = record id | `test_crypto_misc.py` (tamper detection) |
| Masking | NID, phone, email, address, DOB masked by default; reveal is audited | masking + reveal tests |
| Audit integrity | hash chain + ORM guard + PostgreSQL trigger | tamper/delete tests; trigger verified on PostgreSQL 16 |
| Upload security | allow-list by **content** (magic bytes), 5 MB cap, random stored names, sanitized display names, encrypted | upload test-suite |
| Injection | SQLAlchemy parameterization, Pydantic validation, `<>`/control chars rejected, CSV-injection guard on export | validation tests |
| Headers | CSP, X-Frame-Options, nosniff, Referrer-Policy, no-store; HSTS in production | `test_platform.py` |
| CSRF | Not applicable: authentication uses a Bearer header, not cookies | design |
| Secrets | environment only; `gen-env` creates random values; `.env` is git-ignored; config fails fast on a missing/short key | config validators |
| Containers | non-root user, read-only filesystem, `cap_drop: ALL`, `no-new-privileges`, internal-only ports | hadolint, compose review |
| Supply chain | pinned dependencies, pip-audit + npm audit + Trivy in CI, Dependabot | pipeline S4 |

## Vulnerability management (real example from this project)

Running `pip-audit` and `npm audit` on the first version found known CVEs in `starlette`, `python-multipart`, `cryptography`, `PyJWT`, `zod`, `react-router` and `vite`. All were upgraded; both audits now report **0 vulnerabilities**. The pipeline repeats these checks on every commit, so a newly disclosed CVE blocks deployment.

## Threat model (STRIDE, abridged)

| Threat | Example | Mitigation |
|---|---|---|
| **S**poofing | Stolen or forged token | short expiry, pinned alg, revocation, lockout |
| **T**ampering | Edit an audit row; edit encrypted PII | hash chain + DB trigger; AES-GCM authentication |
| **R**epudiation | "I never approved that" | append-only audit with user, role, IP, result |
| **I**nfo disclosure | DB dump, logs, screenshots | encryption, masking, no PII in audit/logs/metrics |
| **D**enial of service | Login flood, huge uploads | Nginx + app rate limits, 5 MB limit, body-size cap |
| **E**levation | Officer approves own case | server-side RBAC and maker-checker, tested |

## Known limitations (be honest in the report)

* In-process rate limiter is per replica; Nginx adds the edge limit. Use Redis for multi-replica scale-out.
* JWT secret rotation invalidates sessions; there is no refresh-token flow.
* Key rotation for `FIELD_ENCRYPTION_KEY` needs a re-encryption job (not implemented). **Back the key up.**
* Screening uses a mock watchlist and fuzzy name matching, which is illustrative, not a compliance product.
* TLS is *ready* (documented block in `gateway.conf`) but certificates are environment-specific.
* GitHub Actions are pinned to major versions; for strict supply-chain posture pin to commit SHAs.

## Document OCR cross-check (NID number and date of birth)

The NID copy (PNG, JPG or PDF) is read automatically and compared with what the officer typed. Mismatch or unreadable
document: the application is **marked, scored (`doc_mismatch` 60, `doc_unverified` 30) and routed to Compliance** for a manual check.

| Concern | Control | Verified by |
|---|---|---|
| Data leaving the system | OCR runs **locally** (RapidOCR/ONNX + pdfium); no cloud OCR API | OCR run with all network access disabled and an unwritable home directory |
| PII in OCR output | extracted NID/DOB stored **AES-GCM encrypted** (`ocr_enc`); screening JSON and audit log hold flags only, never the values | `test_no_personal_values_leak_into_stored_screening`, `test_ocr_result_is_encrypted_at_rest` |
| Malicious / huge images | 25 MP limit before decoding (decompression-bomb guard), downscale to 2400 px, 5 MB upload cap | `test_real_engine_survives_blank_and_oversized_images` |
| Malicious PDF | content-sniffed first, only 2 pages processed, pdfium calls serialized, runs in the non-root read-only container | corrupt-PDF test |
| CPU exhaustion | at most 2 concurrent OCR jobs; OCR runs in a worker thread, not the event loop | design |
| Engine missing or crashing | **fails safe**: status `ERROR` becomes `doc_unverified` and the case goes to Compliance, never a silent pass | `extract_identity` error path |
| False "match" | label-aware date parsing: dates beside "Date of Birth" only, issue/expiry dates are never borrowed; 13-digit and 17-digit NIDs compared correctly | `test_birth_label_beats_other_dates` (this caught a real bug during development) |
| Admin visibility | document-check is available to the owning officer, Reviewer and Compliance only (Admin gets 403) | `test_document_check_permissions` |

**Limitations (state them in the viva):** accuracy depends on scan quality; the engine reads English/Latin digits, so Bangla-only
printed fields are not understood (Bangla *digits* are converted); a skilled forger who prints the correct NID on a fake card
passes OCR, which is why OCR only *adds* a check and a human still decides; tested on synthetic cards, not real photos with glare.
Ambiguous numeric dates are read day-first (Bangladesh convention).
