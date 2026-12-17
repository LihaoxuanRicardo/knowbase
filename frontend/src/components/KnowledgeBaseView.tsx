import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  FileText,
  Loader2,
  RefreshCw,
  RotateCcw,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import {
  deleteDocument,
  getDocumentStatus,
  ingestDocument,
  listDocuments,
  previewMarkdown,
  retryDocument,
} from '../lib/api';
import { t } from '../lib/i18n';
import type {
  DocumentSummary,
  Locale,
  MarkdownUploadResponse,
} from '../lib/types';

interface KnowledgeBaseViewProps {
  apiToken: string;
  locale: Locale;
}

const PAGE_SIZE = 20;

export function KnowledgeBaseView({ apiToken, locale }: KnowledgeBaseViewProps) {
  const [docs, setDocs] = useState<DocumentSummary[]>([]);
  const [chunkCounts, setChunkCounts] = useState<Record<string, number>>({});
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loadingList, setLoadingList] = useState(false);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [sourcePath, setSourcePath] = useState('');
  const [dragOver, setDragOver] = useState(false);

  const [previewing, setPreviewing] = useState(false);
  const [previewData, setPreviewData] = useState<MarkdownUploadResponse | null>(null);
  const [ingesting, setIngesting] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const fetchDocs = useCallback(async () => {
    setLoadingList(true);
    setError(null);
    try {
      const page = await listDocuments(offset, PAGE_SIZE, apiToken);
      setDocs(page.items);
      setTotal(page.total);
    } catch (err) {
      setError((err as Error).message || 'Failed to load documents');
    } finally {
      setLoadingList(false);
    }
  }, [offset, apiToken]);

  useEffect(() => {
    fetchDocs();
  }, [fetchDocs]);

  // Poll documents currently in pending/processing state
  useEffect(() => {
    const active = docs.filter((d) => d.status === 'pending' || d.status === 'processing');
    if (active.length === 0) return;
    const timer = window.setInterval(async () => {
      for (const doc of active) {
        try {
          const st = await getDocumentStatus(doc.id, apiToken);
          setChunkCounts((prev) => ({ ...prev, [doc.id]: st.chunk_count }));
          if (st.status !== doc.status) {
            fetchDocs();
            break;
          }
        } catch {
          // Ignore transient polling errors
        }
      }
    }, 2500);
    return () => window.clearInterval(timer);
  }, [docs, apiToken, fetchDocs]);

  // Fetch chunk counts for ready documents missing a count
  useEffect(() => {
    const needCount = docs.filter(
      (d) => d.status === 'ready' && chunkCounts[d.id] === undefined,
    );
    if (needCount.length === 0) return;
    Promise.all(
      needCount.map((d) =>
        getDocumentStatus(d.id, apiToken)
          .then((st) => [d.id, st.chunk_count] as const)
          .catch(() => null),
      ),
    ).then((results) => {
      const updates: Record<string, number> = {};
      for (const pair of results) {
        if (pair) updates[pair[0]] = pair[1];
      }
      if (Object.keys(updates).length > 0) {
        setChunkCounts((prev) => ({ ...prev, ...updates }));
      }
    });
  }, [docs, chunkCounts, apiToken]);

  const handleFilePick = (file: File | null) => {
    if (!file) return;
    setSelectedFile(file);
    setSourcePath(`notes/${file.name}`);
    setNotice(null);
    setError(null);
  };

  const handlePreview = async () => {
    if (!selectedFile) return;
    setPreviewing(true);
    setError(null);
    try {
      const data = await previewMarkdown(selectedFile, apiToken);
      setPreviewData(data);
    } catch (err) {
      setError((err as Error).message || 'Preview failed');
    } finally {
      setPreviewing(false);
    }
  };

  const handleIngest = async () => {
    if (!selectedFile) return;
    setIngesting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await ingestDocument(selectedFile, sourcePath, apiToken);
      if (res.unchanged) {
        setNotice(t(locale, 'unchangedNotice'));
      } else {
        setSelectedFile(null);
        setSourcePath('');
      }
      await fetchDocs();
    } catch (err) {
      setError((err as Error).message || 'Ingestion failed');
    } finally {
      setIngesting(false);
    }
  };

  const handleRetry = async (docId: string) => {
    setError(null);
    try {
      await retryDocument(docId, apiToken);
      await fetchDocs();
    } catch (err) {
      setError((err as Error).message || 'Retry failed');
    }
  };

  const handleDelete = async (docId: string) => {
    setError(null);
    try {
      await deleteDocument(docId, apiToken);
      setConfirmDeleteId(null);
      await fetchDocs();
    } catch (err) {
      setError((err as Error).message || 'Delete failed');
    }
  };

  const statusBadge = (status: string) => {
    if (status === 'ready') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
          <CheckCircle2 className="w-3 h-3" />
          ready
        </span>
      );
    }
    if (status === 'failed') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-rose-50 text-rose-700 border border-rose-200">
          <AlertCircle className="w-3 h-3" />
          failed
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-amber-50 text-amber-700 border border-amber-200">
        <Loader2 className="w-3 h-3 animate-spin" />
        {status}
      </span>
    );
  };

  return (
    <div className="flex-1 flex flex-col h-full min-w-0 bg-white">
      <header className="h-16 px-6 border-b border-slate-200 flex items-center justify-between shrink-0">
        <div>
          <h1 className="font-semibold text-base text-slate-900">
            {t(locale, 'kbTitle')}
          </h1>
          <p className="text-xs text-slate-500">{t(locale, 'kbSubtitle')}</p>
        </div>
        <button
          type="button"
          onClick={fetchDocs}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-xs font-medium text-slate-700"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loadingList ? 'animate-spin' : ''}`} />
          <span>{t(locale, 'refresh')}</span>
        </button>
      </header>

      <div className="flex-1 overflow-y-auto px-6 py-6">
        <div className="max-w-4xl mx-auto space-y-6">
          {/* Upload Dropzone */}
          <div className="rounded-xl border border-slate-200 bg-slate-50/50 p-4 space-y-4">
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOver(false);
                const file = e.dataTransfer.files?.[0];
                if (file) handleFilePick(file);
              }}
              onClick={() => fileInputRef.current?.click()}
              className={`rounded-xl border-2 border-dashed p-6 text-center cursor-pointer transition-colors ${
                dragOver
                  ? 'border-[#1F5FBF] bg-[#1F5FBF]/5'
                  : 'border-slate-300 hover:border-slate-400 bg-white'
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".md,text/markdown"
                className="hidden"
                onChange={(e) => handleFilePick(e.target.files?.[0] || null)}
              />
              <Upload className="w-6 h-6 text-slate-400 mx-auto mb-2" />
              <div className="text-sm font-medium text-slate-800">
                {selectedFile ? selectedFile.name : t(locale, 'dropzoneTitle')}
              </div>
              <div className="mt-1 text-xs text-slate-500">
                {t(locale, 'dropzoneHint')}
              </div>
            </div>

            {selectedFile && (
              <div className="flex flex-col sm:flex-row sm:items-end gap-3">
                <div className="flex-1">
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    {t(locale, 'sourcePathLabel')}
                  </label>
                  <input
                    type="text"
                    value={sourcePath}
                    onChange={(e) => setSourcePath(e.target.value)}
                    placeholder={t(locale, 'sourcePathPlaceholder')}
                    className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 bg-white focus:outline-none focus:border-[#1F5FBF] focus:ring-2 focus:ring-[#1F5FBF]/15"
                  />
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={handlePreview}
                    disabled={previewing}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-medium text-slate-700"
                  >
                    {previewing ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <Eye className="w-3.5 h-3.5" />
                    )}
                    <span>{t(locale, 'previewChunks')}</span>
                  </button>
                  <button
                    type="button"
                    onClick={handleIngest}
                    disabled={ingesting}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#1F5FBF] hover:bg-[#194FA1] disabled:opacity-50 text-white text-xs font-medium transition-colors"
                  >
                    {ingesting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                    <span>
                      {ingesting ? t(locale, 'ingesting') : t(locale, 'ingestNow')}
                    </span>
                  </button>
                </div>
              </div>
            )}
          </div>

          {notice && (
            <div className="p-3 rounded-lg bg-blue-50 border border-blue-200 text-xs text-blue-800">
              {notice}
            </div>
          )}

          {error && (
            <div className="flex items-start gap-2 p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {/* Documents Table */}
          <div className="rounded-xl border border-slate-200 overflow-hidden">
            <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700">
                {t(locale, 'docsCount')} ({total})
              </span>
            </div>

            {docs.length === 0 ? (
              <div className="p-10 text-center text-sm text-slate-500">
                {t(locale, 'emptyDocs')}
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500 bg-white">
                      <th className="py-2.5 px-4">{t(locale, 'colSource')}</th>
                      <th className="py-2.5 px-3">{t(locale, 'colStatus')}</th>
                      <th className="py-2.5 px-3">{t(locale, 'colRevision')}</th>
                      <th className="py-2.5 px-3">{t(locale, 'colChunks')}</th>
                      <th className="py-2.5 px-3">{t(locale, 'colUpdated')}</th>
                      <th className="py-2.5 px-4 text-right">{t(locale, 'colActions')}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 text-xs">
                    {docs.map((doc) => (
                      <tr key={doc.id} className="hover:bg-slate-50/80">
                        <td className="py-3 px-4">
                          <div className="flex items-center gap-2 font-medium text-slate-800">
                            <FileText className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                            <span className="break-all">{doc.source}</span>
                          </div>
                          {doc.error && (
                            <div className="mt-1 text-[11px] text-rose-600">
                              {doc.error}
                            </div>
                          )}
                        </td>
                        <td className="py-3 px-3 whitespace-nowrap">
                          {statusBadge(doc.status)}
                        </td>
                        <td className="py-3 px-3 font-mono text-slate-600">
                          v{doc.revision}
                        </td>
                        <td className="py-3 px-3 font-mono text-slate-600">
                          {chunkCounts[doc.id] ?? '—'}
                        </td>
                        <td className="py-3 px-3 text-slate-500 whitespace-nowrap">
                          {new Date(doc.updated_at).toLocaleString()}
                        </td>
                        <td className="py-3 px-4 text-right whitespace-nowrap">
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => handleRetry(doc.id)}
                              title={t(locale, 'retry')}
                              className="inline-flex items-center gap-1 px-2 py-1 rounded-md border border-slate-200 hover:bg-slate-100 text-slate-600"
                            >
                              <RotateCcw className="w-3 h-3" />
                              <span>{t(locale, 'retry')}</span>
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteId(doc.id)}
                              title={t(locale, 'delete')}
                              className="inline-flex items-center gap-1 px-2 py-1 rounded-md border border-rose-200 hover:bg-rose-50 text-rose-600"
                            >
                              <Trash2 className="w-3 h-3" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {total > PAGE_SIZE && (
              <div className="px-4 py-2.5 border-t border-slate-200 flex items-center justify-between text-xs text-slate-600 bg-slate-50/50">
                <span>
                  {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} / {total}
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={offset === 0}
                    onClick={() => setOffset((o) => Math.max(0, o - PAGE_SIZE))}
                    className="px-2.5 py-1 rounded border border-slate-200 bg-white disabled:opacity-40"
                  >
                    {t(locale, 'prevPage')}
                  </button>
                  <button
                    type="button"
                    disabled={offset + PAGE_SIZE >= total}
                    onClick={() => setOffset((o) => o + PAGE_SIZE)}
                    className="px-2.5 py-1 rounded border border-slate-200 bg-white disabled:opacity-40"
                  >
                    {t(locale, 'nextPage')}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Chunk Preview Modal */}
      {previewData && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 backdrop-blur-[1px] p-4">
          <div className="w-full max-w-2xl max-h-[82vh] bg-white rounded-xl border border-slate-200 shadow-xl flex flex-col overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h3 className="font-semibold text-sm text-slate-900">
                  {t(locale, 'chunkPreviewTitle')} ({previewData.chunks.length})
                </h3>
                <p className="text-xs text-slate-500 font-mono mt-0.5">
                  {previewData.source} · sha256: {previewData.content_hash.slice(0, 12)}...
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPreviewData(null)}
                className="p-1.5 rounded-md text-slate-400 hover:text-slate-700 hover:bg-slate-100"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-4 space-y-3">
              {previewData.chunks.map((chunk) => (
                <div
                  key={chunk.chunk_index}
                  className="rounded-lg border border-slate-200 p-3 bg-slate-50/60"
                >
                  <div className="flex items-center justify-between text-[11px] font-mono text-slate-500 mb-1.5">
                    <span>
                      {t(locale, 'chunkLabel')} #{chunk.chunk_index}
                    </span>
                    <span>
                      chars {chunk.start_offset}–{chunk.end_offset}
                    </span>
                  </div>
                  <p className="text-xs text-slate-700 whitespace-pre-wrap font-mono leading-relaxed">
                    {chunk.content}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {confirmDeleteId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 backdrop-blur-[1px] p-4">
          <div className="w-full max-w-sm bg-white rounded-xl border border-slate-200 shadow-xl p-5 space-y-4">
            <h3 className="font-semibold text-sm text-slate-900">
              {t(locale, 'delete')}
            </h3>
            <p className="text-xs text-slate-600">{t(locale, 'confirmDelete')}</p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmDeleteId(null)}
                className="px-3.5 py-1.5 rounded-lg text-xs font-medium text-slate-600 hover:bg-slate-100"
              >
                {t(locale, 'cancel')}
              </button>
              <button
                type="button"
                onClick={() => handleDelete(confirmDeleteId)}
                className="px-3.5 py-1.5 rounded-lg text-xs font-medium text-white bg-rose-600 hover:bg-rose-700"
              >
                {t(locale, 'delete')}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
