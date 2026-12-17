import { useEffect, useRef } from 'react';
import { FileText, X } from 'lucide-react';
import { t } from '../lib/i18n';
import type { Citation, Locale } from '../lib/types';

interface CitationDrawerProps {
  open: boolean;
  citations: Citation[];
  activeCitationId: number | null;
  onSelectCitation: (id: number) => void;
  onClose: () => void;
  locale: Locale;
}

export function CitationDrawer({
  open,
  citations,
  activeCitationId,
  onSelectCitation,
  onClose,
  locale,
}: CitationDrawerProps) {
  const cardRefs = useRef<Record<number, HTMLDivElement | null>>({});

  useEffect(() => {
    if (open && activeCitationId !== null) {
      const el = cardRefs.current[activeCitationId];
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }
    }
  }, [open, activeCitationId]);

  if (!open) return null;

  return (
    <aside className="w-80 xl:w-96 shrink-0 bg-[#F8FAFC] border-l border-slate-200 flex flex-col h-full">
      <div className="h-16 px-4 flex items-center justify-between border-b border-slate-200/80 bg-white">
        <h2 className="font-semibold text-sm text-slate-900">
          {t(locale, 'citationDrawerTitle')} ({citations.length})
        </h2>
        <button
          type="button"
          onClick={onClose}
          className="p-1.5 rounded-md text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors"
          aria-label={t(locale, 'close')}
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-3.5 space-y-3">
        {citations.length === 0 ? (
          <div className="text-xs text-slate-500 text-center py-10">
            {t(locale, 'noCitations')}
          </div>
        ) : (
          citations.map((item) => {
            const isActive = activeCitationId === item.citation_id;
            return (
              <div
                key={`${item.document_id}-${item.chunk_index}-${item.citation_id}`}
                ref={(node) => {
                  cardRefs.current[item.citation_id] = node;
                }}
                onClick={() => onSelectCitation(item.citation_id)}
                className={`rounded-xl p-3.5 border transition-all cursor-pointer ${
                  isActive
                    ? 'bg-[#1F5FBF]/[0.04] border-[#1F5FBF] ring-1 ring-[#1F5FBF]/20'
                    : 'bg-white border-slate-200 hover:border-slate-300'
                }`}
              >
                <div className="flex items-start justify-between gap-2 mb-2">
                  <div className="flex items-start gap-2 min-w-0">
                    <span className="inline-flex items-center justify-center px-1.5 py-0.5 rounded bg-[#1F5FBF]/10 text-[#1F5FBF] font-mono text-[11px] font-semibold shrink-0">
                      [{item.citation_id}]
                    </span>
                    <div className="flex items-center gap-1 min-w-0 text-xs font-medium text-slate-800 break-all">
                      <FileText className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                      <span>{item.source}</span>
                    </div>
                  </div>
                  <span className="shrink-0 px-2 py-0.5 rounded-full bg-slate-100 text-slate-500 text-[11px] font-medium">
                    {t(locale, 'chunkLabel')} #{item.chunk_index}
                  </span>
                </div>
                <p className="text-xs leading-relaxed text-slate-600 whitespace-pre-wrap break-words font-mono bg-slate-50/70 p-2.5 rounded-lg border border-slate-100">
                  {item.content}
                </p>
              </div>
            );
          })
        )}
      </div>
    </aside>
  );
}
