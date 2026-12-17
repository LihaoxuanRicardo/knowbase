import {
  Database,
  FolderOpen,
  MessageSquare,
  Settings,
  Sparkles,
} from 'lucide-react';
import { t } from '../lib/i18n';
import type { Locale, NavTab } from '../lib/types';

interface SidebarProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  apiOnline: boolean | null;
  locale: Locale;
  onChangeLocale: (locale: Locale) => void;
  onOpenSettings: () => void;
}

export function Sidebar({
  activeTab,
  onSelectTab,
  apiOnline,
  locale,
  onChangeLocale,
  onOpenSettings,
}: SidebarProps) {
  const navItems: Array<{ id: NavTab; label: string; icon: typeof MessageSquare }> = [
    { id: 'chat', label: t(locale, 'navChat'), icon: MessageSquare },
    { id: 'research', label: t(locale, 'navResearch'), icon: Sparkles },
    { id: 'kb', label: t(locale, 'navKB'), icon: FolderOpen },
  ];

  return (
    <aside className="w-60 shrink-0 bg-[#F8FAFC] border-r border-slate-200 flex flex-col justify-between select-none">
      <div>
        {/* Brand Header */}
        <div className="h-16 px-4 flex items-center gap-3 border-b border-slate-200/80">
          <div className="w-8 h-8 rounded-lg bg-[#1F5FBF]/10 border border-[#1F5FBF]/20 flex items-center justify-center text-[#1F5FBF]">
            <Database className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <div className="font-semibold text-[15px] tracking-tight text-slate-900 leading-tight">
              KnowBase
            </div>
            <div className="flex items-center gap-1.5 mt-0.5 text-[11px] text-slate-500">
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  apiOnline === true
                    ? 'bg-emerald-500'
                    : apiOnline === false
                      ? 'bg-rose-500'
                      : 'bg-slate-300'
                }`}
              />
              <span>
                {apiOnline === false ? t(locale, 'apiOffline') : t(locale, 'apiOnline')}
              </span>
            </div>
          </div>
        </div>

        {/* Navigation */}
        <nav className="p-3 space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectTab(item.id)}
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                  active
                    ? 'bg-[#1F5FBF]/10 text-[#1F5FBF]'
                    : 'text-slate-600 hover:bg-slate-200/60 hover:text-slate-900'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      {/* Bottom Controls */}
      <div className="p-3 border-t border-slate-200/80 space-y-2.5">
        <button
          type="button"
          onClick={onOpenSettings}
          className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium text-slate-600 hover:bg-slate-200/60 hover:text-slate-900 transition-colors"
        >
          <Settings className="w-4 h-4 shrink-0" />
          <span>{t(locale, 'settings')}</span>
        </button>

        {/* EN / 中文 Switcher */}
        <div className="grid grid-cols-2 p-0.5 rounded-lg bg-slate-200/70 border border-slate-200 text-xs font-medium">
          <button
            type="button"
            onClick={() => onChangeLocale('en')}
            className={`py-1.5 rounded-md transition-colors ${
              locale === 'en'
                ? 'bg-white text-slate-900 shadow-xs'
                : 'text-slate-500 hover:text-slate-800'
            }`}
          >
            EN
          </button>
          <button
            type="button"
            onClick={() => onChangeLocale('zh')}
            className={`py-1.5 rounded-md transition-colors ${
              locale === 'zh'
                ? 'bg-white text-slate-900 shadow-xs'
                : 'text-slate-500 hover:text-slate-800'
            }`}
          >
            中文
          </button>
        </div>
      </div>
    </aside>
  );
}
