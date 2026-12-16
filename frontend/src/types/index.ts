export type Role = "officer" | "reviewer" | "compliance" | "admin" | "maintainer";
export interface User { id: string; username: string; email: string; full_name: string; role: Role; is_active: boolean; last_login_at: string | null; created_at: string }
export type Status = "DRAFT" | "SUBMITTED" | "KYC_SCREENING" | "PENDING_REVIEW" | "PENDING_COMPLIANCE" | "APPROVED" | "REJECTED";
export type Risk = "low" | "medium" | "high";
export interface AppRow { id: string; ref: string; status: Status; full_name: string | null; national_id: string | null; account_type: string | null; risk_level: Risk | null; risk_score: number | null; risk_critical: boolean; created_at: string; submitted_at: string | null }
export interface Check { check: string; label: string; status: "PASSED" | "POTENTIAL_MATCH" | "FLAGGED" | "MANUAL_REVIEW"; detail: string; factor: string | null }
export interface Factor { key: string; label: string; points: number; explanation: string }
export interface DocInfo { id: string; doc_type: string; name: string; content_type: string; size: number }
export interface HistoryItem { from: string | null; to: string; by: string; role: string; reason: string | null; at: string }
export interface AppDetail extends AppRow {
  date_of_birth?: string; gender?: string; nationality?: string; email?: string; phone?: string;
  present_address?: string; permanent_address?: string; district?: string; postal_code?: string;
  occupation?: string; source_of_funds?: string; monthly_income?: number; employer?: string;
  nominee_name?: string; nominee_relationship?: string; nominee_contact?: string; revealed: boolean;
  screening: { overall: string; checks: Check[] } | null; risk_factors: Factor[] | null; recommended_path: string | null;
  decision_reason: string | null; documents: DocInfo[]; history: HistoryItem[];
  account: { account_number: string; account_type: string; opened_at: string; demo: boolean } | null;
}
export interface Page<T> { items: T[]; total: number; page: number; page_size: number }
export interface AuditRow { id: number; timestamp: string; user_id: string | null; username: string; user_role: string; action: string; application_id: string | null; result: string; ip_address: string | null; details: Record<string, unknown>; entry_hash: string }
export interface OcrResult {
  result: "match" | "mismatch" | "unverified" | "missing";
  mismatched: string[]; unread: string[];
  nid_found: boolean; dob_found: boolean; nid_match: boolean | null; dob_match: boolean | null;
}
export interface Kpi { key: string; label: string; value: number; hint: string; link: string }
export interface TxItem {
  reference: string; tx_type: "deposit" | "withdrawal" | "transfer"; status: "COMPLETED" | "BLOCKED"; amount: number;
  from_account: string | null; to_account: string | null; by: string | null; note: string | null; block_reason: string | null;
  screening: { checked: boolean; sanctions?: string; pep?: string } | null; created_at: string;
}
export interface AccountSummary { account_number: string; account_type: string; balance: number; holder: string; demo: boolean }
