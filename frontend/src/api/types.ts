// Mirrors the FastAPI response models (backend/app/schemas.py and backend/app/analysis/types.py).

export type Severity = "critical" | "high" | "medium" | "low" | "info";
export type Category = "security" | "bug" | "quality" | "change";
export type Confidence = "high" | "medium" | "low";
export type Lifecycle = "introduced" | "existing" | "resolved";
export type ChangeType = "added" | "deleted" | "modified" | "unchanged";
export type RiskLevel = "low" | "medium" | "high" | "critical";
export type Recommendation = "approve" | "review" | "careful_review" | "block";
export type Decision = "none" | "approved" | "changes_requested";
export type Triage = "open" | "acknowledged" | "dismissed";
export type Language = "en" | "ar";
export type AIProvider = "gemini" | "openai" | "anthropic" | "offline";
export type AIKeyProvider = Exclude<AIProvider, "offline">;
export type AIChoice = "auto" | AIProvider;

export interface AIProviderSettings {
  key_set: boolean;
  key_source: "app" | "env" | null;
  key_hint: string | null;
  model: string;
  default_model: string;
}
export interface AISettings {
  provider: AIChoice;
  active: AIProvider;
  editable: boolean;
  providers: Record<AIKeyProvider, AIProviderSettings>;
}
export interface AISettingsUpdate {
  provider?: AIChoice;
  gemini?: { api_key?: string; model?: string };
  openai?: { api_key?: string; model?: string };
  anthropic?: { api_key?: string; model?: string };
}
export interface AITestResult { ok: boolean; message: string; model: string; latency_ms: number }

export const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];
export const RISK_LEVELS: RiskLevel[] = ["low", "medium", "high", "critical"];

// ------------------------------------------------------------------------ diff
export interface DiffBlock {
  op: "equal" | "replace" | "delete" | "insert";
  a0: number;
  a1: number;
  b0: number;
  b1: number;
  inline: { a: number[][]; b: number[][] }[] | null;
}
export interface FileDiff {
  blocks: DiffBlock[];
  added: number;
  removed: number;
  hunks: number;
  changed_after: number[][];
  changed_before: number[][];
}

// --------------------------------------------------------------------- symbols
export type SymbolKind = "function" | "method" | "class" | "variable" | "module";
export type SymbolStatus = "added" | "removed" | "modified" | "renamed" | "unchanged";
export type SymbolChangeKind = "signature" | "annotations" | "body" | "decorators" | "bases" | "value" | "docstring" | "cosmetic";

export interface SymbolChange {
  id: string;
  name: string;
  kind: SymbolKind;
  file: string;
  status: SymbolStatus;
  changes: SymbolChangeKind[];
  line_before: number | null;
  end_line_before: number | null;
  line_after: number | null;
  end_line_after: number | null;
  signature_before: string | null;
  signature_after: string | null;
  renamed_from: string | null;
  complexity_before: number | null;
  complexity_after: number | null;
  loc_before: number | null;
  loc_after: number | null;
  churn: number | null;
  is_public: boolean;
  breaking_signature: boolean;
  capabilities_added: string[];
  capabilities_removed: string[];
  semantic: boolean;
}
export interface FileSymbols {
  path: string;
  module: string;
  changes: SymbolChange[];
  imports_added: string[];
  imports_removed: string[];
  syntax_error_before: { message: string; line: number; column: number } | null;
  syntax_error_after: { message: string; line: number; column: number } | null;
}

// ----------------------------------------------------------------------- graph
export interface GraphNode {
  id: string;
  label: string;
  kind: SymbolKind;
  file: string;
  line: number | null;
  role: "changed" | "impacted" | "dependency" | "context";
  status: SymbolStatus;
  distance: number;
  findings: number;
  max_severity: Severity | null;
  public: boolean;
}
export interface GraphEdge {
  source: string;
  target: string;
  kind: "calls" | "uses" | "instantiates" | "inherits" | "decorates" | "overrides" | "imports";
  confidence: Confidence;
  broken: boolean;
  lines: number[];
}
export interface Graph {
  nodes: GraphNode[];
  edges: GraphEdge[];
  truncated: boolean;
  total_nodes: number;
}
export interface ImpactedSymbol {
  id: string;
  name: string;
  kind: string;
  file: string;
  line: number | null;
  distance: number;
  confidence: Confidence;
  changed_itself: boolean;
  caused_by: string;
  path: string[];
  relation: string;
  reasons: { code: string; target?: string; via?: string }[];
}
export interface BrokenReference {
  kind: "signature_mismatch" | "removed_symbol";
  caller: string;
  caller_file: string;
  line: number;
  target: string;
  detail: string;
  /** Arabic version of `detail` (from the API). */
  detail_ar?: string | null;
}
export interface ImpactReport {
  impacted: ImpactedSymbol[];
  broken: BrokenReference[];
  modules_impacted: string[];
  new_dependencies: string[];
  removed_dependencies: string[];
  capabilities_added: Record<string, string[]>;
  capabilities_removed: Record<string, string[]>;
}

// ------------------------------------------------------------------ risk/focus
export interface RiskComponent {
  key: "findings" | "breaking" | "blast_radius" | "capabilities" | "size" | "resolved";
  points: number;
  detail: Record<string, unknown>;
}
export interface RiskAssessment {
  score: number;
  level: RiskLevel;
  recommendation: Recommendation;
  components: RiskComponent[];
  floor_reason: string | null;
}
export interface FocusItem {
  id: string;
  name: string;
  kind: string;
  file: string;
  line: number | null;
  priority: number;
  reasons: { code: string; count?: number; severity?: string; from?: string; before?: number; after?: number; churn?: number; capabilities?: string[] }[];
}
export interface AnalysisMetrics {
  files_total: number;
  files_changed: number;
  files_added: number;
  files_deleted: number;
  lines_added: number;
  lines_removed: number;
  symbols_total_before: number;
  symbols_total_after: number;
  symbols_changed: number;
  symbols_added: number;
  symbols_removed: number;
  symbols_modified: number;
  impacted_count: number;
  broken_count: number;
  findings_introduced: number;
  findings_existing: number;
  findings_resolved: number;
  edges_total: number;
  duration_ms: number;
}

// --------------------------------------------------------------------- reviews
export interface ReviewSummary {
  id: string;
  title: string;
  description: string | null;
  status: string;
  decision: Decision;
  risk_score: number;
  risk_level: RiskLevel;
  recommendation: Recommendation;
  max_severity: Severity | null;
  files_total: number;
  files_changed: number;
  lines_added: number;
  lines_removed: number;
  symbols_changed: number;
  impacted_count: number;
  broken_count: number;
  findings_introduced: number;
  findings_existing: number;
  findings_resolved: number;
  created_at: string;
  updated_at: string;
}
export interface ReviewList {
  items: ReviewSummary[];
  total: number;
  limit: number;
  offset: number;
}
export interface FileSummary {
  id: string;
  path: string;
  change_type: ChangeType;
  lines_added: number;
  lines_removed: number;
  symbols_changed: number;
  findings_introduced: number;
  max_severity: Severity | null;
  has_syntax_error: boolean;
}
export interface ReviewDetail extends ReviewSummary {
  decision_note: string | null;
  decided_at: string | null;
  metrics: AnalysisMetrics;
  risk: RiskAssessment;
  impact: ImpactReport;
  focus: FocusItem[];
  files: FileSummary[];
  engine_version: string;
  source: ReviewSource | null;
  previous_id: string | null;
  comparison: RunComparison | null;
}
/** Where a review's inputs came from: a Git range (can be re-run) or pasted / uploaded code (null). */
export interface ReviewSource {
  kind: "git";
  path: string;
  base: string;
  head: string;
}
export interface RunFinding {
  rule_id: string;
  title: string;
  severity: Severity;
  file: string;
  line: number;
}
export interface RunComparison {
  previous_id: string;
  previous_title: string;
  previous_created_at: string;
  previous_risk_score: number;
  previous_risk_level: RiskLevel;
  fixed: number;
  new: number;
  still: number;
  fixed_items: RunFinding[];
  new_items: RunFinding[];
}
export interface ReviewInputs {
  title: string;
  description: string | null;
  files: { path: string; before: string | null; after: string | null }[];
}
export interface FileDetail {
  id: string;
  path: string;
  change_type: ChangeType;
  before: string | null;
  after: string | null;
  lines_added: number;
  lines_removed: number;
  diff: FileDiff;
  symbols: FileSymbols;
}
export interface Finding {
  id: string;
  rule_id: string;
  title: string;
  severity: Severity;
  category: Category;
  confidence: Confidence;
  message: string;
  file_path: string;
  line: number;
  end_line: number | null;
  column: number | null;
  snippet: string | null;
  symbol: string | null;
  cwe: string | null;
  lifecycle: Lifecycle;
  in_changed_code: boolean;
  triage: Triage;
  triage_note: string | null;
  data: Record<string, unknown>;
  /** Arabic version of `message` (from the API). */
  message_ar?: string | null;
}
export interface FindingList {
  items: Finding[];
  total: number;
  counts: {
    severity: Record<string, number>;
    lifecycle: Record<string, number>;
    category: Record<string, number>;
    triage: Record<string, number>;
  };
}

// ----------------------------------------------------------------- explanation
export interface ExplanationRisk {
  title: string;
  detail: string;
  severity: Severity;
  location: string;
}
export interface ExplanationContent {
  headline: string;
  summary: string;
  what_changed: string[];
  risks: ExplanationRisk[];
  review_checklist: string[];
  suggested_tests: string[];
  recommendation: Recommendation;
  confidence_note: string;
}
export interface Explanation {
  review_id: string;
  language: Language;
  provider: AIProvider;
  model: string;
  note: string | null;
  content: ExplanationContent;
  latency_ms: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  created_at: string;
}

// ------------------------------------------------------------------------ meta
export interface Rule {
  id: string;
  title: string;
  severity: Severity;
  category: Category;
  cwe: string | null;
  description: string;
  remediation: string;
  title_ar: string;
  description_ar: string;
  remediation_ar: string;
  example_bad: string;
  example_good: string;
  tags: string[];
}
export interface FileInput {
  path: string;
  before: string | null;
  after: string | null;
}
export interface SampleSummary {
  id: string;
  title: string;
  title_ar: string;
  description: string;
  description_ar: string;
  tags: string[];
  files_count: number;
}
export interface SampleDetail extends SampleSummary {
  files: FileInput[];
}
export interface Stats {
  total_reviews: number;
  avg_risk: number;
  reviews_by_level: Record<RiskLevel, number>;
  findings_by_severity: Record<Severity, number>;
  top_rules: { rule_id: string; count: number; title: string; title_ar: string; severity: Severity }[];
  trend: { date: string; count: number; avg_risk: number }[];
  totals: Record<string, number>;
  recent: ReviewSummary[];
  decisions: Record<Decision, number>;
}
export interface AppConfig {
  app_name: string;
  version: string;
  ai: { provider: AIProvider; model: string; configured: boolean; sends_code: boolean };
  limits: { max_files: number; max_file_bytes: number; max_total_bytes: number };
  languages: string[];
  git_import: boolean;
  git_remote: boolean;
}

// ---------------------------------------------------------------------- git import
export const GIT_WORKING = "WORKING"; // the files on disk, including uncommitted work
export interface GitRepoInfo {
  /** Local folder, or the canonical URL of a remote repository — send it back as ``path``. */
  root: string;
  name: string;
  kind: "local" | "remote";
  branch: string | null;
  head: string;
  dirty_files: number;
  branches: { name: string; sha: string; date: string; subject: string }[];
  commits: { sha: string; short: string; author: string; date: string; subject: string }[];
  pull: { number: number; head: string; base: string } | null;
  suggested: { base: string; head: string } | null;
}
export interface GitBrowse {
  path: string;
  parent: string | null;
  repo: boolean;
  entries: { name: string; path: string; repo: boolean }[];
  places: { name: string; path: string }[];
}
export interface GitPreview {
  root: string;
  title: string;
  files: { path: string; role: "changed" | "context"; status: "A" | "M" | "D" | "U" | string; lines_before: number; lines_after: number }[];
  skipped: { path: string; reason: "binary" | "too_large" | string }[];
  counts: { changed: number; context: number; skipped: number };
}
