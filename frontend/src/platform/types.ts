export interface User {
  id: number;
  email: string;
  username: string;
  display_name: string;
  email_verified: boolean;
  date_joined: string;
  profile?: {
    display_name: string;
    institution: string;
    academic_field: string;
    orcid_id: string;
    research_interests: string[];
    public_visibility: boolean;
  };
  preferences?: {
    preferred_language: string;
    theme: string;
    citation_style: string;
    ai_provider: string;
    default_research_settings?: Record<string, unknown>;
  };
}

export interface Project {
  id: string;
  title: string;
  slug: string;
  description: string;
  research_domain: string;
  objectives: string;
  keywords: string[];
  methodology: string;
  status: string;
  visibility: string;
  start_date: string | null;
  target_date: string | null;
  archived_at: string | null;
  role: string;
  owner: number;
  owner_email: string;
  member_count: number;
  created_at: string;
  updated_at: string;
}

export interface Page<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface Dashboard {
  projects: { active: number; owned: number; archived: number };
  recent_documents: Array<{
    id: string;
    title: string;
    project_id: string;
    status: string;
  }>;
  recent_manuscripts: Array<{
    id: string;
    title: string;
    project_id: string;
    status: string;
    updated_at: string;
  }>;
  recent_research_runs: Array<{
    id: string;
    query: string;
    status: string;
    project_id: string;
  }>;
  upcoming_tasks: Array<{
    id: string;
    title: string;
    status: string;
    due_date: string | null;
    project_id: string;
  }>;
  active_jobs: Array<{ id: string; type: string; status: string; progress: number }>;
  saved_searches: number;
  unread_notifications: number;
}

export interface ProjectDashboard {
  project: {
    id: string;
    title: string;
    status: string;
    research_domain: string;
    target_date: string | null;
  };
  counts: Record<string, number>;
  tasks: Record<string, number>;
  upcoming_milestones: Array<{
    id: string;
    title: string;
    due_date: string | null;
    completed: boolean;
  }>;
  recent_activity: Array<{
    id: string;
    action: string;
    actor_email: string | null;
    created_at: string;
    metadata: Record<string, unknown>;
  }>;
  storage_bytes: number;
  recent_documents: Array<{
    id: string;
    filename: string;
    status: string;
    created_at: string;
  }>;
}

export interface Paper {
  id: string;
  canonical_title: string;
  abstract: string;
  publication_year: number | null;
  venue: string;
  doi: string;
  arxiv_id: string;
  citation_count: number | null;
  open_access: boolean | null;
  keywords: string[];
  metadata_status: string;
  authors: Array<{ author_id: string; name: string; orcid_id: string; order: number }>;
  source_count: number;
}

export interface SearchResult extends Partial<Paper> {
  title: string;
  provider?: string;
  provider_id?: string;
  sources: Array<{ provider: string; provider_id: string; url: string }>;
  providers?: string[];
  ranking?: {
    score: number;
    relevance: number;
    recency: number;
    citation: number;
    open_access: number;
    source_agreement: number;
  };
}

export interface SearchResponse {
  query: string;
  results: SearchResult[];
  provider_status: Record<
    string,
    { ok: boolean; count: number; error: string; rate_limited: boolean }
  >;
  failed_providers: string[];
  duplicate_count: number;
  ranking_config: Record<string, unknown>;
  search_run_id: string;
  imported_paper_ids: string[];
  next_cursors: Record<string, string>;
}

export interface DocumentRecord {
  id: string;
  paper: string | null;
  project: string | null;
  original_filename: string;
  mime_type: string;
  file_size: number;
  processing_status: string;
  processing_error: string;
  page_count: number | null;
  metadata_status: string;
  structure: Record<string, unknown>;
  download_url: string;
  passage_count: number;
  created_at: string;
}

export interface LibraryRecord {
  id: string;
  paper: string;
  paper_detail: Paper;
  document: string | null;
  document_detail: DocumentRecord | null;
  project: string | null;
  collection: string | null;
  reading_progress: number;
  added_at: string;
}

export interface ResearchRun {
  id: string;
  project: string;
  query: string;
  status: string;
  plan: Record<string, unknown>;
  result_summary: {
    answer?: string;
    warnings?: string[];
    coverage?: Record<string, unknown>;
    failed_agents?: Array<{ agent: string; error: string }>;
    evidence_claim_ids?: string[];
    sufficient_evidence?: boolean;
    duration_ms?: number;
    llm_polished?: boolean;
  };
  evidence_count: number;
  created_at: string;
  completed_at: string | null;
}

export interface EvidenceClaim {
  id: string;
  claim_text: string;
  status: string;
  reviewer_notes: string;
  references: Array<{
    id: string;
    paper_title: string;
    document: string | null;
    page_number: number | null;
    excerpt: string;
    relationship_type: string;
    confidence: number | null;
  }>;
}

export interface Review {
  id: string;
  project: string;
  title: string;
  review_type: string;
  status: string;
  protocol: Record<string, unknown>;
  protocol_version: number;
  blind_screening: boolean;
  study_count: number;
  created_at: string;
}

export interface ReviewStudy {
  id: string;
  paper: string;
  paper_detail: Paper;
  screening_status: string;
  full_text_status: string;
  final_decision: string;
  inclusion_reason: string;
  exclusion_reason: string;
  ai_suggestion: Record<string, unknown>;
  full_text_retrieved: boolean | null;
}

export interface Manuscript {
  id: string;
  project: string;
  title: string;
  abstract: string;
  keywords: string[];
  authors: Array<{ name: string }>;
  status: string;
  current_version: string | null;
  current_version_detail: {
    id: string;
    version_number: number;
    plain_text: string;
    latex_content: string;
    checkpoint_name: string;
    created_at: string;
  } | null;
  claim_count: number;
  updated_at: string;
}

export interface Dataset {
  id: string;
  project: string;
  name: string;
  description: string;
  versions: Array<{
    id: string;
    version: number;
    format: string;
    row_count: number | null;
    column_count: number | null;
  }>;
  updated_at: string;
}

export interface AcademyCourse {
  id: string;
  title: string;
  category: string;
  description: string;
  lessons: Array<{
    id: string;
    title: string;
    minutes: number;
    objectives: string[];
    practical_route: string;
    position: number;
  }>;
  progress: {
    completed_lessons: string[];
    bookmarked_lessons: string[];
    completed_at: string | null;
    certificate_issued_at: string | null;
  } | null;
}

export interface Venue {
  id: string;
  name: string;
  venue_type: string;
  publisher: string;
  official_url: string;
  scope: string;
  article_types: string[];
  open_access: boolean | null;
  publication_fee: string;
  indexing: string[];
  source: string;
  last_verified_at: string | null;
  verification_warning: string;
}

export interface GraphNode {
  id: string;
  type: string;
  name: string;
  metadata: Record<string, unknown>;
  provenance: Record<string, unknown>;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  type: string;
  provenance: Record<string, unknown>;
}

export interface GraphResponse {
  nodes: GraphNode[];
  edges: GraphEdge[];
  centre: string | null;
  truncated: boolean;
  note?: string;
}

export interface GapReport {
  id: string;
  project: string;
  domain: string;
  query: string;
  candidate_gaps: Array<{
    gap: string;
    label: string;
    confidence: string;
    supporting_studies: string[];
    supporting_passages: Array<{
      paper_title: string;
      page_number: number | null;
      excerpt: string;
    }>;
    suggested_research_questions: string[];
    alternative_explanations: string[];
  }>;
  corpus: Record<string, unknown>;
  status: string;
  reviewer_notes: string;
  created_at: string;
}

export interface NotificationRecord {
  id: string;
  kind: string;
  title: string;
  body: string;
  payload: Record<string, unknown>;
  read_at: string | null;
  created_at: string;
}