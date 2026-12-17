import { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  BookOpen,
  Loader2,
  Send,
  Square,
  Trash2,
} from 'lucide-react';
import { askQuestion, streamQuestion } from '../lib/api';
import { t } from '../lib/i18n';
import type { ChatMessage, Citation, Locale } from '../lib/types';
import { CitedMarkdown } from './CitedMarkdown';

interface ChatViewProps {
  apiToken: string;
  defaultTopK: number;
  locale: Locale;
  onShowCitations: (citations: Citation[], focusId?: number) => void;
}

export function ChatView({
  apiToken,
  defaultTopK,
  locale,
  onShowCitations,
}: ChatViewProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [topK, setTopK] = useState(defaultTopK);
  const [useStream, setUseStream] = useState(true);
  const [loading, setLoading] = useState(false);

  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setTopK(defaultTopK);
  }, [defaultTopK]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleStop = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setLoading(false);
    setMessages((prev) =>
      prev.map((m) => (m.streaming ? { ...m, streaming: false } : m)),
    );
  };

  const handleSend = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const q = input.trim();
    if (!q || loading) return;

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: 'user',
      content: q,
    };
    const assistantId = `a-${Date.now() + 1}`;
    const assistantPlaceholder: ChatMessage = {
      id: assistantId,
      role: 'assistant',
      content: '',
      citations: [],
      streaming: true,
    };

    setMessages((prev) => [...prev, userMsg, assistantPlaceholder]);
    setInput('');
    setLoading(true);

    if (useStream) {
      const controller = new AbortController();
      abortRef.current = controller;
      await streamQuestion(
        q,
        topK,
        {
          onToken: (delta) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId ? { ...m, content: m.content + delta } : m,
              ),
            );
          },
          onCitations: (citations) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantId ? { ...m, citations } : m)),
            );
            if (citations.length > 0) {
              onShowCitations(citations);
            }
          },
          onError: (message) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? { ...m, streaming: false, error: message }
                  : m,
              ),
            );
            setLoading(false);
          },
          onDone: () => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId ? { ...m, streaming: false } : m,
              ),
            );
            setLoading(false);
          },
        },
        apiToken,
        controller.signal,
      );
      setLoading(false);
    } else {
      try {
        const res = await askQuestion(q, topK, apiToken);
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  content: res.answer,
                  citations: res.citations,
                  streaming: false,
                }
              : m,
          ),
        );
        if (res.citations.length > 0) {
          onShowCitations(res.citations);
        }
      } catch (err) {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  streaming: false,
                  error: (err as Error).message || 'Request failed',
                }
              : m,
          ),
        );
      } finally {
        setLoading(false);
      }
    }
  };

  return (
    <div className="flex-1 flex flex-col h-full min-w-0 bg-white">
      {/* Top Bar */}
      <header className="h-16 px-6 border-b border-slate-200 flex items-center justify-between gap-4 shrink-0">
        <h1 className="font-semibold text-base text-slate-900 truncate">
          {t(locale, 'chatTitle')}
        </h1>

        <div className="flex items-center gap-3">
          {/* Top K Selector */}
          <label className="flex items-center gap-1.5 text-xs font-medium text-slate-600 bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5">
            <span>{t(locale, 'topK')}:</span>
            <select
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              className="bg-transparent font-semibold text-slate-900 focus:outline-none cursor-pointer"
            >
              {[4, 6, 8, 12, 16, 20].map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </select>
          </label>

          {/* Stream SSE Toggle */}
          <button
            type="button"
            onClick={() => setUseStream((s) => !s)}
            className="flex items-center gap-2 text-xs font-medium text-slate-600 cursor-pointer"
            role="switch"
            aria-checked={useStream}
          >
            <span>{t(locale, 'streamSSE')}</span>
            <span
              className={`w-9 h-5 rounded-full p-0.5 transition-colors flex items-center ${
                useStream ? 'bg-[#1F5FBF] justify-end' : 'bg-slate-300 justify-start'
              }`}
            >
              <span className="w-4 h-4 rounded-full bg-white shadow-xs" />
            </span>
          </button>

          {messages.length > 0 && (
            <button
              type="button"
              onClick={() => setMessages([])}
              disabled={loading}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium text-slate-500 hover:text-slate-800 hover:bg-slate-100 disabled:opacity-40 transition-colors"
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span>{t(locale, 'clearChat')}</span>
            </button>
          )}
        </div>
      </header>

      {/* Messages Area */}
      <div className="flex-1 overflow-y-auto px-6 py-6">
        <div className="max-w-3xl mx-auto space-y-6">
          {messages.length === 0 ? (
            <div className="py-20 text-center">
              <div className="w-11 h-11 rounded-xl bg-slate-100 border border-slate-200 flex items-center justify-center mx-auto mb-3 text-slate-500">
                <BookOpen className="w-5 h-5" />
              </div>
              <h2 className="text-base font-semibold text-slate-900">
                {t(locale, 'chatEmptyTitle')}
              </h2>
              <p className="mt-1.5 text-sm text-slate-500 max-w-md mx-auto">
                {t(locale, 'chatEmptyDesc')}
              </p>
            </div>
          ) : (
            messages.map((msg) => (
              <div key={msg.id} className={msg.role === 'user' ? 'flex justify-end' : ''}>
                {msg.role === 'user' ? (
                  <div className="max-w-[80%] rounded-2xl px-4 py-2.5 bg-slate-100 text-slate-900 text-sm leading-relaxed">
                    {msg.content}
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    {msg.content ? (
                      <CitedMarkdown
                        content={msg.content}
                        onClickCitation={(cid) => {
                          if (msg.citations && msg.citations.length > 0) {
                            onShowCitations(msg.citations, cid);
                          }
                        }}
                      />
                    ) : msg.streaming ? (
                      <div className="inline-flex items-center gap-2 text-xs text-slate-500">
                        <Loader2 className="w-3.5 h-3.5 animate-spin text-[#1F5FBF]" />
                        <span>{t(locale, 'running')}</span>
                      </div>
                    ) : null}

                    {msg.error && (
                      <div className="flex items-start gap-2 p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700">
                        <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                        <span>{msg.error}</span>
                      </div>
                    )}

                    {msg.citations && msg.citations.length > 0 && (
                      <div className="pt-1">
                        <button
                          type="button"
                          onClick={() => onShowCitations(msg.citations || [])}
                          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-slate-50 hover:bg-slate-100 border border-slate-200 text-xs font-medium text-slate-700 transition-colors"
                        >
                          <BookOpen className="w-3.5 h-3.5 text-[#1F5FBF]" />
                          <span>
                            {t(locale, 'citationsBtn')} ({msg.citations.length})
                          </span>
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))
          )}
          <div ref={bottomRef} />
        </div>
      </div>

      {/* Input Bar */}
      <div className="px-6 py-4 border-t border-slate-200 bg-white shrink-0">
        <form onSubmit={handleSend} className="max-w-3xl mx-auto">
          <div className="flex items-center gap-2 p-1.5 pl-4 rounded-xl border border-slate-300 focus-within:border-[#1F5FBF] focus-within:ring-2 focus-within:ring-[#1F5FBF]/15 bg-white transition-all">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={t(locale, 'chatPlaceholder')}
              disabled={loading}
              className="flex-1 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none bg-transparent py-1.5"
            />
            {loading ? (
              <button
                type="button"
                onClick={handleStop}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-900 text-white text-xs font-medium transition-colors"
              >
                <Square className="w-3.5 h-3.5 fill-current" />
                <span>{t(locale, 'stop')}</span>
              </button>
            ) : (
              <button
                type="submit"
                disabled={!input.trim()}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#1F5FBF] hover:bg-[#194FA1] disabled:opacity-40 text-white text-xs font-medium transition-colors"
              >
                <Send className="w-3.5 h-3.5" />
                <span>{t(locale, 'send')}</span>
              </button>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}
