# Data flow

## 1. Application lifecycle

```mermaid
sequenceDiagram
  participant O as Officer (Maker)
  participant API as FastAPI
  participant S as Screening + Risk
  participant R as Reviewer (Checker)
  participant C as Compliance
  participant DB as PostgreSQL
  O->>API: POST /applications (draft, PII)
  API->>DB: encrypt PII (AES-GCM), store, audit
  O->>API: POST /documents (magic-byte check)
  API->>DB: encrypted file on volume + metadata
  O->>API: POST /submit
  API->>S: run 7 checks, score risk (DB rules)
  S-->>API: screening + risk + route
  alt Low / Medium and no PEP or sanctions factor
    API->>DB: PENDING_REVIEW
    R->>API: POST /decision (approve | reject | escalate)
  else High, sanctions or PEP factor
    API->>DB: PENDING_COMPLIANCE
    C->>API: POST /decision (approve needs justification if critical)
  end
  API->>DB: APPROVED -> demo account number, history, audit
```

## 2. Where sensitive data lives

| Data | At rest | In API responses | In audit log |
|---|---|---|---|
| Name, DOB, NID, phone, email, addresses, nominee | AES-256-GCM blob | masked unless `reveal=true` (audited) | **never** (keys redacted) |
| National ID for duplicate search | HMAC-SHA256 blind index | never | never |
| Documents | AES-256-GCM files outside web root | streamed after authorization (audited) | metadata only |
| Passwords | Argon2id hash | never | never |
| Occupation, district, income band | clear (needed for charts) | yes | no |

## 3. Authentication

`POST /auth/login` → lockout check → Argon2 verify → JWT (`jti`, 30 min) → every request: signature + issuer + expiry + revocation list + active user + role. Logout revokes the `jti` server-side.

## 4. Deployment data flow

```mermaid
flowchart LR
  dev[git push] --> GH[GitHub Actions] --> REG[(GHCR images tagged with commit SHA)]
  REG --> DEV[Dev] --> STG[Staging + ZAP] --> APPROVE{{Manual approval}} --> PROD[Production]
```

## 5. NID copy OCR cross-check

```mermaid
sequenceDiagram
  participant O as Officer
  participant API as FastAPI (worker thread)
  participant OCR as Local OCR (RapidOCR + pdfium)
  participant DB as PostgreSQL
  O->>API: upload NID copy (PNG/JPG/PDF)
  API->>API: magic-byte check, 5 MB cap
  API->>OCR: read text (image or PDF page)
  OCR-->>API: NID candidates + birth-date candidates
  API->>DB: store them AES-GCM encrypted (ocr_enc)
  API-->>O: match / mismatch / unreadable (flags only)
  O->>API: submit
  API->>API: compare with the CURRENT typed values
  alt match
    API->>DB: screening check PASSED
  else mismatch or unreadable
    API->>DB: factor doc_mismatch (60) or doc_unverified (30), route to Compliance
  end
```
Because the comparison runs again at submission, editing a field after the upload cannot hide a mismatch.

## 6. High-value transaction

```mermaid
sequenceDiagram
  participant O as Officer
  participant API as FastAPI
  participant W as Sanctions + PEP lists (current)
  participant DB as PostgreSQL
  O->>API: withdrawal or transfer of amount
  API->>DB: lock the account rows (fixed order)
  alt amount >= BDT 50 lakh
    API->>W: screen the account holder now
    alt listed (confirmed or potential)
      API->>DB: store BLOCKED attempt, audit it, no balance change
      API-->>O: 403 Blocked, Compliance review required
    end
  end
  API->>DB: check balance, move money, store COMPLETED, audit
  API-->>O: 201 Completed
```
