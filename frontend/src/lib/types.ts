export type Locale = 'en' | 'zh';
export type NavTab = 'chat' | 'research' | 'kb';

export interface TextChunk {
  source: string;
  chunk_index: number;
  content: string;
  start_offset: number;
  end_offset: number;
}

export interface MarkdownUploadResponse {
  source: string;
  text: string;
  content_hash: string;
  chunks: TextChunk[];
}

export interface IngestResponse {
  document_id: string;
  job_id: string | null;
  status: string;
  unchanged: boolean;
}

export interface DocumentSummary {
  id: string;
  title: string;
  source: string;
  source_type: string;
  content_hash: string;
  status: string;
  error: string | null;
  revision: number;
  latest_job_id: string | null;
  created_at: string;
  updated_at: string;
  indexed_at: string | null;
}

export interface DocumentPage {
  items: DocumentSummary[];
  total: int_or_number;
  offset: number;
  limit: number;
}

type int_or_number = number;

export interface DocumentStatusResponse {
  document_id: string;
  status: string;
  error: string | null;
  job_id: string | null;
  revision: number;
  chunk_count: number;
  indexed_at: string | null;
  updated_at: string;
}

export interface Citation {
  citation_id: number;
  document_id: string;
  chunk_index: number;
  source: string;
  content: string;
  score?: number;
}

export interface AskResponse {
  answer: string;
  citations: Citation[];
}

export interface AgentStep {
  step?: number;
  tool?: string;
  name?: string;
  input?: Record<string, unknown>;
  output?: unknown;
  error?: string | null;
  duration_ms?: number;
}

export interface AgentRunResult {
  status: string;
  result: string;
  citations: Citation[];
  steps: AgentStep[];
  error: { code?: string; message?: string } | string | null;
  model_calls?: number;
  tokens_used?: number;
  duration_ms?: number;
}

export interface AgentJobResponse {
  job_id: string;
  kind: string;
  status: 'pending' | 'processing' | 'done' | 'failed';
  result: AgentRunResult | null;
  steps: AgentStep[];
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  citations?: Citation[];
  error?: string;
  streaming?: boolean;
}

export interface AppSettings {
  apiToken: string;
  defaultTopK: number;
}
