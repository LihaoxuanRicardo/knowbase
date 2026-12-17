import type {
  AgentJobResponse,
  AskResponse,
  Citation,
  DocumentPage,
  DocumentStatusResponse,
  IngestResponse,
  MarkdownUploadResponse,
} from './types';

export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

function buildHeaders(token?: string, extra?: Record<string, string>): HeadersInit {
  const headers: Record<string, string> = { ...(extra || {}) };
  if (token && token.trim()) {
    headers['Authorization'] = `Bearer ${token.trim()}`;
  }
  return headers;
}

async function parseError(res: Response): Promise<ApiError> {
  try {
    const body = await res.json();
    const detail = typeof body?.detail === 'string' ? body.detail : body?.message || res.statusText;
    return new ApiError(detail, res.status, body?.code);
  } catch {
    return new ApiError(res.statusText || `HTTP ${res.status}`, res.status);
  }
}

export async function checkHealth(): Promise<boolean> {
  try {
    const res = await fetch('/healthz');
    if (!res.ok) return false;
    const data = await res.json();
    return data?.status === 'ok';
  } catch {
    return false;
  }
}

export async function listDocuments(
  offset = 0,
  limit = 20,
  token?: string,
): Promise<DocumentPage> {
  const res = await fetch(`/api/documents?offset=${offset}&limit=${limit}`, {
    headers: buildHeaders(token),
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function getDocumentStatus(
  documentId: string,
  token?: string,
): Promise<DocumentStatusResponse> {
  const res = await fetch(`/api/documents/${encodeURIComponent(documentId)}/status`, {
    headers: buildHeaders(token),
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function previewMarkdown(
  file: File,
  token?: string,
): Promise<MarkdownUploadResponse> {
  const form = new FormData();
  form.append('file', file);
  const res = await fetch('/api/documents/upload', {
    method: 'POST',
    headers: buildHeaders(token),
    body: form,
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function ingestDocument(
  file: File,
  source?: string,
  token?: string,
): Promise<IngestResponse> {
  const form = new FormData();
  form.append('file', file);
  if (source && source.trim()) {
    form.append('source', source.trim());
  }
  const res = await fetch('/api/documents/ingest', {
    method: 'POST',
    headers: buildHeaders(token),
    body: form,
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function retryDocument(
  documentId: string,
  token?: string,
): Promise<IngestResponse> {
  const res = await fetch(`/api/documents/${encodeURIComponent(documentId)}/retry`, {
    method: 'POST',
    headers: buildHeaders(token),
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function deleteDocument(
  documentId: string,
  token?: string,
): Promise<{ document_id: string; deleted_chunks: number }> {
  const res = await fetch(`/api/documents/${encodeURIComponent(documentId)}`, {
    method: 'DELETE',
    headers: buildHeaders(token),
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function askQuestion(
  question: string,
  topK: number,
  token?: string,
): Promise<AskResponse> {
  const res = await fetch('/api/qa/ask', {
    method: 'POST',
    headers: buildHeaders(token, { 'Content-Type': 'application/json' }),
    body: JSON.stringify({ question, top_k: topK }),
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export interface StreamCallbacks {
  onToken: (delta: string) => void;
  onCitations: (citations: Citation[]) => void;
  onDone: () => void;
  onError: (message: string, code?: string) => void;
}

export async function streamQuestion(
  question: string,
  topK: number,
  callbacks: StreamCallbacks,
  token?: string,
  signal?: AbortSignal,
): Promise<void> {
  const params = new URLSearchParams({ question, top_k: String(topK) });
  const res = await fetch(`/api/qa/stream?${params.toString()}`, {
    method: 'GET',
    headers: buildHeaders(token, { Accept: 'text/event-stream' }),
    signal,
  });

  if (!res.ok) {
    const err = await parseError(res);
    callbacks.onError(err.message, err.code);
    return;
  }

  const reader = res.body?.getReader();
  if (!reader) {
    callbacks.onError('ReadableStream not supported by this browser');
    return;
  }

  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  const dispatchBlock = (block: string) => {
    let eventName = 'message';
    const dataLines: string[] = [];
    for (const line of block.split('\n')) {
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (dataLines.length === 0) return;
    const raw = dataLines.join('\n');
    try {
      const parsed = JSON.parse(raw);
      if (eventName === 'token' && typeof parsed?.text === 'string') {
        callbacks.onToken(parsed.text);
      } else if (eventName === 'citations' && Array.isArray(parsed)) {
        callbacks.onCitations(parsed as Citation[]);
      } else if (eventName === 'error') {
        callbacks.onError(parsed?.message || 'Streaming error', parsed?.code);
      } else if (eventName === 'done') {
        callbacks.onDone();
      }
    } catch {
      // Ignore malformed chunk lines
    }
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split('\n\n');
      buffer = parts.pop() || '';
      for (const part of parts) {
        if (part.trim()) dispatchBlock(part);
      }
    }
    if (buffer.trim()) {
      dispatchBlock(buffer);
    }
  } catch (err) {
    if ((err as Error).name !== 'AbortError') {
      callbacks.onError((err as Error).message || 'Stream interrupted');
    }
  }
}

export async function runResearchAgent(
  task: string,
  maxSteps: number,
  token?: string,
): Promise<{ job_id: string; status: string }> {
  const res = await fetch('/api/agent/run', {
    method: 'POST',
    headers: buildHeaders(token, { 'Content-Type': 'application/json' }),
    body: JSON.stringify({ task, max_steps: maxSteps }),
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function getAgentJob(
  jobId: string,
  token?: string,
): Promise<AgentJobResponse> {
  const res = await fetch(`/api/agent/jobs/${encodeURIComponent(jobId)}`, {
    headers: buildHeaders(token),
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}
