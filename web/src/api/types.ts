// Generated from tests/fixtures/report.schema.json by `uv run poe types`.
// Do not edit by hand: change the Pydantic models, regenerate the schema, then
// regenerate this file. The non-report HTTP shapes at the end are fixed.

export type ReadingOrder = "row" | "column";

export type Alignment = {
  experience: AlignmentCheck;
  seniority: AlignmentCheck;
  title: AlignmentCheck;
};

export type AlignmentCheck = {
  jd_evidence: JdEvidence;
  resume_evidence: ResumeEvidence;
  status: AlignmentStatus;
};

export type AlignmentStatus = "aligned" | "differs" | "unknown";

export type BlockKind = "requirements" | "preferred" | "responsibilities" | "other";

export type CleanedJd = {
  kept: KeptBlock[];
  removed: RemovedBlock[];
};

export type ContactInfo = {
  email: ContactItem;
  linkedin: ContactItem;
  phone: ContactItem;
};

export type ContactItem = {
  found: boolean;
  line: number | null;
  page: number | null;
  value: string | null;
};

export type CoveragePart = {
  covered: number;
  total: number;
};

export type CoverageScore = {
  covered_weight: number;
  definition: string;
  other: CoveragePart;
  pct: number;
  required: CoveragePart;
  state: "terms" | "no_terms";
  total_weight: number;
};

export type ExtractedText = {
  char_count: number;
  method: string;
  pages: ExtractedTextPage[];
  warnings: ExtractionWarning[];
};

export type ExtractedTextPage = {
  column_text: string | null;
  page_number: number;
  row_text: string;
};

export type ExtractionWarning = {
  code: ExtractionWarningCode;
  message: string;
  page: number | null;
};

export type ExtractionWarningCode = "columns_suspected";

export type Finding = {
  detail: string;
  evidence: FindingEvidence;
  fix: string;
  id: string;
  location: FindingLocation;
  severity: FindingSeverity;
  title: string;
};

export type FindingEvidence = {
  line: number;
  page: number;
  text: string;
};

export type FindingLocation = {
  line: number;
  page: number;
};

export type FindingSeverity = "info" | "warning";

export type JdAnalysis = {
  cleaned: CleanedJd;
  terms: JdTerm[];
};

export type JdEvidence = {
  line: number | null;
  text: string | null;
};

export type JdTerm = {
  canonical: string;
  category: SkillCategory;
  context: string;
  line: number;
  occurrences: number;
  required: boolean;
  surface: string;
  weight: number;
};

export type KeptBlock = {
  kind: BlockKind;
  start_line: number;
  text: string;
};

export type MatchedTerm = {
  canonical: string;
  jd_context: string;
  resume_context: string;
  resume_span: ResumeSpan;
  term: string;
  weight: number;
};

export type MissingTerm = {
  jd_context: string;
  term: string;
  weight: number;
};

export type NearMiss = {
  counted: false;
  distance: number;
  found_variant: string;
  term: string;
};

export type RemovalReason = "equal_opportunity" | "benefits" | "about_company" | "how_to_apply";

export type RemovedBlock = {
  reason: RemovalReason;
  start_line: number;
  text: string;
};

export type ReportMeta = {
  duration_ms: number;
  filename: string;
  method: string;
  page_count: number;
  size_bytes: number;
  warnings: ExtractionWarning[];
};

export type ResumeEvidence = {
  line: number | null;
  page: number | null;
  text: string | null;
};

export type ResumeSpan = {
  end_char: number;
  line: number;
  page: number;
  section: SectionName | null;
  start_char: number;
};

export type SectionFinding = {
  found: boolean;
  heading: string | null;
  line: number | null;
  name: SectionName;
  page: number | null;
};

export type SectionName = "contact" | "summary" | "experience" | "education" | "skills" | "projects" | "certifications";

export type SkillCategory = "language" | "framework" | "library" | "database" | "cloud" | "devops" | "data" | "testing" | "practice" | "tool";

export type Suggestion = {
  finding_id: string;
  text: string;
};

export type TermAnalysis = {
  matched: MatchedTerm[];
  missing: MissingTerm[];
  near_misses: NearMiss[];
};

export type AnalysisReport = {
  alignment: Alignment;
  contact: ContactInfo;
  content_hash: string;
  dictionary_version: number;
  engine_version: string;
  extracted_text: ExtractedText;
  findings: Finding[];
  jd: JdAnalysis;
  meta: ReportMeta;
  reading_order: ReadingOrder[];
  schema_version: number;
  score: CoverageScore;
  sections: SectionFinding[];
  suggestions: Suggestion[];
  terms: TermAnalysis;
};

export type ErrorEnvelope = {
  code: string;
  message: string;
};

export type Health = {
  version: string;
  engine_version: string;
  dictionary_version: number;
  limits: {
    max_file_bytes: number;
    max_pages: number;
    max_jd_chars: number;
    min_jd_chars: number;
  };
};
