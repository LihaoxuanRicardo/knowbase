import { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  BookOpen,
  Check,
  ChevronDown,
  ChevronRight,
  Clock,
  Copy,
  Cpu,
  Layers,
  Loader2,
  Play,
  Wrench,
} from 'lucide-react';
import { getAgentJob, runResearchAgent } from '../lib/api';
import { t } from '../lib/i18n';
import type { AgentJobResponse, AgentStep, Citation, Locale } from '../lib/types';
import { CitedMarkdown } from './CitedMarkdown';

interface ResearchViewProps {
  apiToken: string;
  locale: Locale;
  onShowCitations: (citations: Citation[], focusId?: number) => void;
}

export function ResearchView({
  apiToken,
  locale,
  onShowCitations,
}: ResearchViewProps) {
  const [task, setTask] = useState('');
  const [maxSteps, setMaxSteps] = useState(8);
  const [submitting, setSubmitting] = useState(false);
  const [job, setJob] = useState<AgentJobResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [expandedSteps, setExpandedSteps] = useState<Record<number, boolean>>({});
  const [copied, setCopied] = useState(false);

  const pollTimerRef = useRef<number | null>(null);

  const stopPolling = () => {
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  };

  useEffect(() => {
    return () => stopPolling();
  }, []);

  const pollJob = (jobId: string) => {
    stopPolling();
    const fetchOnce = async () => {
      try {
        const data = await getAgentJob(jobId, apiToken);
        setJob(data);
        if (data.status === 'done' || data.status === 'failed') {
          stopPolling();
          const cites = data.result?.citations || [];
          if (cites.length > 0) {
            onShowCitations(cites);
          }
        }
      } catch (err) {
        setError((err as Error).message || 'Failed to fetch job status');
        stopPolling();
      }
    };
    fetchOnce();
    pollTimerRef.current = window.setInterval(fetchOnce, 2000);
  };

  const handleRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!task.trim() || submitting) return;
    setError(null);
    setSubmitting(true);
    setExpandedSteps({});
    try {
      const receipt = await runResearchAgent(task.trim(), maxSteps, apiToken);
      setJob({
        job_id: receipt.job_id,
        kind: 'agent',
        status: 'pending',
        result: null,
        steps: [],
        error: null,
        created_at: new Date().toISOString(),
        started_at: null,
        finished_at: null,
      });
      pollJob(receipt.job_id);
    } catch (err) {
      setError((err as Error).message || 'Failed to submit research task');
    } finally {
      setSubmitting(false);
    }
  };

  const isRunning = job?.status === 'pending' || job?.status === 'processing';
  const steps: AgentStep[] = job?.result?.steps?.length ? job.result.steps : job?.steps || [];
  const reportText = job?.result?.result || '';
  const citations = job?.result?.citations || [];

  const handleCopy = async () => {
    if (!reportText) return;
    await navigator.clipboard.writeText(reportText);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="flex-1 flex flex-col h-full min-w-0 bg-white">
      <header className="h-16 px-6 border-b border-slate-200 flex items-center justify-between shrink-0">
        <div>
          <h1 className="font-semibold text-base text-slate-900">
            {t(locale, 'researchTitle')}
          </h1>
          <p className="text-xs text-slate-500">{t(locale, 'researchSubtitle')}</p>
        </div>
      </header>

      <div className="flex-1 overflow-y-auto px-6 py-6">
        <div className="max-w-3xl mx-auto space-y-6">
          {/* Task Input Card */}
          <form
            onSubmit={handleRun}
            className="rounded-xl border border-slate-200 bg-slate-50/60 p-4 space-y-3"
          >
            <textarea
              rows={3}
              value={task}
              onChange={(e) => setTask(e.target.value)}
              placeholder={t(locale, 'researchPlaceholder')}
              disabled={isRunning || submitting}
              className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:border-[#1F5FBF] focus:ring-2 focus:ring-[#1F5FBF]/15 resize-none"
            />
            <div className="flex items-center justify-between gap-3">
              <label className="flex items-center gap-2 text-xs font-medium text-slate-600">
                <span>{t(locale, 'maxSteps')}:</span>
                <select
                  value={maxSteps}
                  onChange={(e) => setMaxSteps(Number(e.target.value))}
                  disabled={isRunning || submitting}
                  className="px-2 py-1 rounded-md border border-slate-300 bg-white text-slate-900 font-semibold focus:outline-none"
                >
                  {[2, 4, 6, 8].map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
              </label>

              <button
                type="submit"
                disabled={!task.trim() || submitting || isRunning}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#1F5FBF] hover:bg-[#194FA1] disabled:opacity-45 text-white text-xs font-medium transition-colors"
              >
                {isRunning || submitting ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    <span>{t(locale, 'running')}</span>
                  </>
                ) : (
                  <>
                    <Play className="w-3.5 h-3.5" />
                    <span>{t(locale, 'startResearch')}</span>
                  </>
                )}
              </button>
            </div>
          </form>

          {error && (
            <div className="flex items-start gap-2 p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {job && (
            <>
              {/* Metrics Strip */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="rounded-xl border border-slate-200 p-3 bg-white">
                  <div className="text-[11px] text-slate-500 flex items-center gap-1">
                    <Layers className="w-3.5 h-3.5" />
                    {t(locale, 'jobStatus')}
                  </div>
                  <div className="mt-1 text-sm font-semibold text-slate-900 capitalize flex items-center gap-1.5">
                    {isRunning && <Loader2 className="w-3.5 h-3.5 animate-spin text-[#1F5FBF]" />}
                    {job.status}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 p-3 bg-white">
                  <div className="text-[11px] text-slate-500 flex items-center gap-1">
                    <Cpu className="w-3.5 h-3.5" />
                    {t(locale, 'modelCalls')}
                  </div>
                  <div className="mt-1 text-sm font-semibold text-slate-900">
                    {job.result?.model_calls ?? '—'}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 p-3 bg-white">
                  <div className="text-[11px] text-slate-500">{t(locale, 'tokensUsed')}</div>
                  <div className="mt-1 text-sm font-semibold text-slate-900">
                    {job.result?.tokens_used ?? '—'}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 p-3 bg-white">
                  <div className="text-[11px] text-slate-500 flex items-center gap-1">
                    <Clock className="w-3.5 h-3.5" />
                    {t(locale, 'duration')}
                  </div>
                  <div className="mt-1 text-sm font-semibold text-slate-900">
                    {job.result?.duration_ms
                      ? `${(job.result.duration_ms / 1000).toFixed(1)}s`
                      : '—'}
                  </div>
                </div>
              </div>

              {job.error && (
                <div className="flex items-start gap-2 p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{job.error}</span>
                </div>
              )}

              {/* Execution Trace Timeline */}
              <section className="rounded-xl border border-slate-200 overflow-hidden">
                <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
                  <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                    {t(locale, 'traceTimeline')} ({steps.length})
                  </h2>
                </div>
                <div className="divide-y divide-slate-100">
                  {steps.length === 0 ? (
                    <div className="p-4 text-xs text-slate-500">
                      {t(locale, 'noStepsYet')}
                    </div>
                  ) : (
                    steps.map((step, idx) => {
                      const open = !!expandedSteps[idx];
                      const toolName = step.tool || step.name || `step_${idx + 1}`;
                      return (
                        <div key={idx} className="bg-white">
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedSteps((prev) => ({ ...prev, [idx]: !prev[idx] }))
                            }
                            className="w-full px-4 py-2.5 flex items-center justify-between text-left hover:bg-slate-50 transition-colors"
                          >
                            <div className="flex items-center gap-2.5 min-w-0">
                              {open ? (
                                <ChevronDown className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                              ) : (
                                <ChevronRight className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                              )}
                              <span className="font-mono text-[11px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                                #{step.step ?? idx + 1}
                              </span>
                              <Wrench className="w-3.5 h-3.5 text-[#1F5FBF] shrink-0" />
                              <span className="text-xs font-medium text-slate-800 truncate">
                                {toolName}
                              </span>
                              {step.error && (
                                <span className="text-[11px] px-1.5 py-0.5 rounded bg-rose-50 text-rose-600">
                                  {step.error}
                                </span>
                              )}
                            </div>
                            <span className="text-[11px] font-mono text-slate-400 shrink-0">
                              {step.duration_ms !== undefined ? `${step.duration_ms}ms` : ''}
                            </span>
                          </button>

                          {open && (
                            <div className="px-4 pb-3 pt-1 space-y-2 bg-slate-50/50 text-xs">
                              {step.input !== undefined && (
                                <div>
                                  <div className="text-[11px] font-semibold text-slate-500 mb-1">
                                    {t(locale, 'toolInput')}
                                  </div>
                                  <pre className="p-2.5 rounded-lg bg-slate-900 text-slate-200 overflow-x-auto text-[11px]">
                                    {JSON.stringify(step.input, null, 2)}
                                  </pre>
                                </div>
                              )}
                              {step.output !== undefined && (
                                <div>
                                  <div className="text-[11px] font-semibold text-slate-500 mb-1">
                                    {t(locale, 'toolOutput')}
                                  </div>
                                  <pre className="p-2.5 rounded-lg bg-white border border-slate-200 text-slate-700 overflow-x-auto max-h-56 text-[11px]">
                                    {typeof step.output === 'string'
                                      ? step.output
                                      : JSON.stringify(step.output, null, 2)}
                                  </pre>
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      );
                    })
                  )}
                </div>
              </section>

              {/* Final Report */}
              {reportText && (
                <section className="rounded-xl border border-slate-200 bg-white overflow-hidden">
                  <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between gap-2">
                    <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                      {t(locale, 'finalReport')}
                    </h2>
                    <div className="flex items-center gap-2">
                      {citations.length > 0 && (
                        <button
                          type="button"
                          onClick={() => onShowCitations(citations)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white border border-slate-200 hover:bg-slate-100 text-xs font-medium text-slate-700"
                        >
                          <BookOpen className="w-3.5 h-3.5 text-[#1F5FBF]" />
                          <span>
                            {t(locale, 'citationsBtn')} ({citations.length})
                          </span>
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={handleCopy}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white border border-slate-200 hover:bg-slate-100 text-xs font-medium text-slate-700"
                      >
                        {copied ? (
                          <>
                            <Check className="w-3.5 h-3.5 text-emerald-600" />
                            <span>{t(locale, 'copied')}</span>
                          </>
                        ) : (
                          <>
                            <Copy className="w-3.5 h-3.5" />
                            <span>{t(locale, 'copyMarkdown')}</span>
                          </>
                        )}
                      </button>
                    </div>
                  </div>
                  <div className="p-5">
                    <CitedMarkdown
                      content={reportText}
                      onClickCitation={(cid) => onShowCitations(citations, cid)}
                    />
                  </div>
                </section>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
