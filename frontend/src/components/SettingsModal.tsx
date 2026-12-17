import { useState, useEffect } from 'react';
import { X } from 'lucide-react';
import { t } from '../lib/i18n';
import type { AppSettings, Locale } from '../lib/types';

interface SettingsModalProps {
  open: boolean;
  settings: AppSettings;
  onSave: (next: AppSettings) => void;
  onClose: () => void;
  locale: Locale;
}

export function SettingsModal({
  open,
  settings,
  onSave,
  onClose,
  locale,
}: SettingsModalProps) {
  const [apiToken, setApiToken] = useState(settings.apiToken);
  const [defaultTopK, setDefaultTopK] = useState(settings.defaultTopK);

  useEffect(() => {
    if (open) {
      setApiToken(settings.apiToken);
      setDefaultTopK(settings.defaultTopK);
    }
  }, [open, settings]);

  if (!open) return null;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const clamped = Math.max(1, Math.min(30, Number(defaultTopK) || 8));
    onSave({ apiToken: apiToken.trim(), defaultTopK: clamped });
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 backdrop-blur-[1px] p-4">
      <div className="w-full max-w-md bg-white rounded-xl border border-slate-200 shadow-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
          <h3 className="font-semibold text-base text-slate-900">
            {t(locale, 'settingsTitle')}
          </h3>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-md text-slate-400 hover:text-slate-700 hover:bg-slate-100"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1.5">
              {t(locale, 'apiTokenLabel')}
            </label>
            <input
              type="password"
              value={apiToken}
              onChange={(e) => setApiToken(e.target.value)}
              placeholder="Bearer token"
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:border-[#1F5FBF] focus:ring-2 focus:ring-[#1F5FBF]/15"
            />
            <p className="mt-1 text-xs text-slate-500">{t(locale, 'apiTokenHint')}</p>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1.5">
              {t(locale, 'defaultTopKLabel')} (1–30)
            </label>
            <input
              type="number"
              min={1}
              max={30}
              value={defaultTopK}
              onChange={(e) => setDefaultTopK(Number(e.target.value))}
              className="w-28 px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:border-[#1F5FBF] focus:ring-2 focus:ring-[#1F5FBF]/15"
            />
          </div>

          <div className="pt-2 flex justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-3.5 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100 rounded-lg"
            >
              {t(locale, 'cancel')}
            </button>
            <button
              type="submit"
              className="px-4 py-2 text-sm font-medium text-white bg-[#1F5FBF] hover:bg-[#194FA1] rounded-lg transition-colors"
            >
              {t(locale, 'save')}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
