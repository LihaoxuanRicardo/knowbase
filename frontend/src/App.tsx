import { useEffect, useState } from 'react';
import { ChatView } from './components/ChatView';
import { CitationDrawer } from './components/CitationDrawer';
import { KnowledgeBaseView } from './components/KnowledgeBaseView';
import { ResearchView } from './components/ResearchView';
import { SettingsModal } from './components/SettingsModal';
import { Sidebar } from './components/Sidebar';
import { checkHealth } from './lib/api';
import type { AppSettings, Citation, Locale, NavTab } from './lib/types';

const SETTINGS_KEY = 'knowbase_settings_v1';
const LOCALE_KEY = 'knowbase_locale_v1';

function loadSettings(): AppSettings {
  try {
    const raw = localStorage.getItem(SETTINGS_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      return {
        apiToken: typeof parsed.apiToken === 'string' ? parsed.apiToken : '',
        defaultTopK:
          typeof parsed.defaultTopK === 'number' && parsed.defaultTopK >= 1 && parsed.defaultTopK <= 30
            ? parsed.defaultTopK
            : 8,
      };
    }
  } catch {
    // Ignore storage errors
  }
  return { apiToken: '', defaultTopK: 8 };
}

function loadLocale(): Locale {
  try {
    const saved = localStorage.getItem(LOCALE_KEY);
    if (saved === 'en' || saved === 'zh') return saved;
  } catch {
    // Ignore storage errors
  }
  return 'en';
}

export function App() {
  const [activeTab, setActiveTab] = useState<NavTab>('chat');
  const [locale, setLocale] = useState<Locale>(loadLocale);
  const [settings, setSettings] = useState<AppSettings>(loadSettings);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerCitations, setDrawerCitations] = useState<Citation[]>([]);
  const [activeCitationId, setActiveCitationId] = useState<number | null>(null);

  useEffect(() => {
    let active = true;
    const probe = async () => {
      const ok = await checkHealth();
      if (active) setApiOnline(ok);
    };
    probe();
    const timer = window.setInterval(probe, 15000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  const handleChangeLocale = (next: Locale) => {
    setLocale(next);
    try {
      localStorage.setItem(LOCALE_KEY, next);
    } catch {
      // Ignore
    }
  };

  const handleSaveSettings = (next: AppSettings) => {
    setSettings(next);
    try {
      localStorage.setItem(SETTINGS_KEY, JSON.stringify(next));
    } catch {
      // Ignore
    }
  };

  const handleShowCitations = (citations: Citation[], focusId?: number) => {
    setDrawerCitations(citations);
    setActiveCitationId(focusId ?? citations[0]?.citation_id ?? null);
    setDrawerOpen(true);
  };

  return (
    <div className="h-screen w-screen overflow-hidden flex bg-white text-slate-900">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={(tab) => {
          setActiveTab(tab);
          if (tab === 'kb') setDrawerOpen(false);
        }}
        apiOnline={apiOnline}
        locale={locale}
        onChangeLocale={handleChangeLocale}
        onOpenSettings={() => setSettingsOpen(true)}
      />

      <main className="flex-1 flex min-w-0 h-full">
        {activeTab === 'chat' && (
          <ChatView
            apiToken={settings.apiToken}
            defaultTopK={settings.defaultTopK}
            locale={locale}
            onShowCitations={handleShowCitations}
          />
        )}
        {activeTab === 'research' && (
          <ResearchView
            apiToken={settings.apiToken}
            locale={locale}
            onShowCitations={handleShowCitations}
          />
        )}
        {activeTab === 'kb' && (
          <KnowledgeBaseView apiToken={settings.apiToken} locale={locale} />
        )}

        {activeTab !== 'kb' && (
          <CitationDrawer
            open={drawerOpen}
            citations={drawerCitations}
            activeCitationId={activeCitationId}
            onSelectCitation={setActiveCitationId}
            onClose={() => setDrawerOpen(false)}
            locale={locale}
          />
        )}
      </main>

      <SettingsModal
        open={settingsOpen}
        settings={settings}
        onSave={handleSaveSettings}
        onClose={() => setSettingsOpen(false)}
        locale={locale}
      />
    </div>
  );
}

export default App;
