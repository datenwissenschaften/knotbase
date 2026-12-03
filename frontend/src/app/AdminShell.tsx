import { useEffect, useState, type ReactNode } from 'react';
import {
  BarChart3,
  BookOpen,
  ChevronDown,
  Loader2,
  LogOut,
  Menu,
  MessageSquare,
  Plus,
  Rocket,
  Sparkles,
  UserCog,
  Code2,
  X,
  type LucideIcon,
} from 'lucide-react';
import { Link, useLocation } from 'react-router-dom';
import { useIsMutating } from '@tanstack/react-query';
import { ThemeToggle } from '@/components/theme-toggle';
import { Button } from '@/components/ui/button';
import type { SessionUser } from '@/features/auth/api';
import { recrawlMutationKey, useSources } from '@/features/assistants/hooks';
import { isSourceInProgress } from '@/features/assistants/api';
import type { Chatbot } from '@/types';
import { assistantPath, type AppRoute, type ChatbotTab } from './routes';

interface AdminShellProps {
  children: ReactNode;
  chatbots: Chatbot[];
  selectedChatbot: Chatbot | null;
  route: AppRoute;
  user: SessionUser | null;
  onChatbotChange: (id: string) => void;
  onCreateChatbot: () => void;
  onLogout: () => void;
  isImpersonating: boolean;
  onReturnToAdmin: () => void;
}

const chatbotMenu: { id: ChatbotTab; label: string; icon: LucideIcon }[] = [
  { id: 'test', label: 'Preview', icon: Sparkles },
  { id: 'knowledge', label: 'Knowledge', icon: BookOpen },
  { id: 'install', label: 'Install', icon: Rocket },
  { id: 'chats', label: 'Conversations', icon: MessageSquare },
];

const workspaceMenu = [
  { id: 'analytics', label: 'Insights', icon: BarChart3, path: '/analytics' },
  { id: 'api-docs', label: 'API Docs', icon: Code2, path: '/api-docs' },
  { id: 'users', label: 'User Admin', icon: UserCog, path: '/admin/users', adminOnly: true },
] as const;

function moduleTitle(route: AppRoute) {
  if (route.kind === 'crm') return 'Customers';
  if (route.kind === 'bugs') return 'Open Issues';
  if (route.kind === 'analytics') return 'Insights';
  if (route.kind === 'api-docs') return 'API Docs';
  if (route.kind === 'users') return 'User Admin';
  if (route.kind === 'assistant') {
    return chatbotMenu.find((item) => item.id === (route.tab ?? 'test'))?.label ?? 'Preview';
  }
  return 'Workspace';
}

export default function AdminShell({
  children,
  chatbots,
  selectedChatbot,
  route,
  user,
  onChatbotChange,
  onCreateChatbot,
  onLogout,
  isImpersonating,
  onReturnToAdmin,
}: AdminShellProps) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();
  const activeChatbotTab = route.kind === 'assistant' ? route.tab ?? 'test' : 'test';

  // The recrawl request itself returns almost instantly (it just queues a background job), so
  // its mutation-pending state alone is too brief to show. Poll the source list while a crawl is
  // actually running and treat either signal as "still updating" for the header spinner.
  const chatbotIdForRecrawl = selectedChatbot?._id ?? '';
  const recrawlRequesting = useIsMutating({ mutationKey: recrawlMutationKey(chatbotIdForRecrawl) }) > 0;
  const sourcesQuery = useSources(chatbotIdForRecrawl, {
    enabled: !!chatbotIdForRecrawl,
    refetchInterval: (sources) => (sources ?? []).some((s) => isSourceInProgress(s.status)) ? 2000 : false,
  });
  const sourcesInProgress = (sourcesQuery.data ?? []).some((s) => isSourceInProgress(s.status));
  const recrawling = recrawlRequesting || sourcesInProgress;

  useEffect(() => setMobileOpen(false), [location.pathname]);

  const sidebar = (
    <div className="flex h-full flex-col bg-slate-950 text-slate-200">
      <div className="flex h-20 items-center justify-between border-b border-white/10 px-5">
        <Link to="/" className="flex items-center gap-3" aria-label="Back to the Knotbase home page">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-white shadow-sm">
            <img src="/logo.png" alt="" className="h-8 w-8 object-contain" />
          </span>
          <div>
            <div className="font-semibold tracking-tight text-white">Knotbase</div>
            <div className="text-[11px] text-slate-400">Admin workspace</div>
          </div>
        </Link>
        <button className="rounded-lg p-2 text-slate-400 hover:bg-white/10 hover:text-white lg:hidden" onClick={() => setMobileOpen(false)} aria-label="Close navigation">
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="border-b border-white/10 p-4">
        <div className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-500">
          Current tenant
        </div>
        <div className="relative">
          <select
            aria-label="Current tenant"
            value={selectedChatbot?._id ?? ''}
            onChange={(event) => onChatbotChange(event.target.value)}
            disabled={chatbots.length === 0}
            className="h-11 w-full appearance-none truncate rounded-lg border border-white/10 bg-white/5 py-2 pl-3 pr-9 text-sm font-medium text-white outline-none transition hover:bg-white/10 focus:border-indigo-400 focus:ring-2 focus:ring-indigo-500/30 disabled:opacity-60"
          >
            {chatbots.length === 0 && <option value="">No assistants yet</option>}
            {chatbots.map((chatbot) => (
              <option key={chatbot._id} value={chatbot._id} className="bg-slate-900 text-white">
                {chatbot.name}
              </option>
            ))}
          </select>
          <ChevronDown className="pointer-events-none absolute right-3 top-3.5 h-4 w-4 text-slate-400" />
        </div>
        <button
          onClick={onCreateChatbot}
          className="mt-2 flex w-full items-center justify-center gap-2 rounded-lg border border-dashed border-white/20 px-3 py-2 text-xs font-medium text-slate-300 transition hover:border-white/40 hover:bg-white/5 hover:text-white"
        >
          <Plus className="h-3.5 w-3.5" /> New assistant
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-5" aria-label="Admin navigation">
        {chatbotMenu.map((tab) => {
          const TabIcon = tab.icon;
          const active = route.kind === 'assistant' && activeChatbotTab === tab.id;
          return (
            <Link
              key={tab.id}
              to={selectedChatbot ? assistantPath(selectedChatbot._id, tab.id) : '/assistants'}
              className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition ${
                active ? 'bg-indigo-500 text-white shadow-sm' : 'text-slate-300 hover:bg-white/7 hover:text-white'
              }`}
            >
              <TabIcon className="h-[18px] w-[18px]" />
              <span className="font-medium">{tab.label}</span>
            </Link>
          );
        })}

        {workspaceMenu.filter((item) => !('adminOnly' in item) || !item.adminOnly || user?.isAdmin === true).map((item) => {
          const Icon = item.icon;
          const active = route.kind === item.id;
          return (
            <Link
              key={item.id}
              to={item.path}
              className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition ${
                active ? 'bg-indigo-500 text-white shadow-sm' : 'text-slate-300 hover:bg-white/7 hover:text-white'
              }`}
            >
              <Icon className="h-[18px] w-[18px]" />
              <span className="flex-1 font-medium">{item.label}</span>
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-white/10 p-3">
        {isImpersonating && (
          <button onClick={onReturnToAdmin} className="mb-2 flex w-full items-center justify-center gap-2 rounded-lg bg-amber-400 px-3 py-2 text-sm font-semibold text-amber-950 hover:bg-amber-300">
            <UserCog className="h-4 w-4" /> Return to user admin
          </button>
        )}
        <div className="mb-2 flex items-center gap-3 rounded-lg px-3 py-2">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-indigo-500/20 text-xs font-semibold text-indigo-200">
            {(user?.email || 'U').slice(0, 1).toUpperCase()}
          </span>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-medium text-white">{user?.email || 'Account'}</div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <ThemeToggle className="border-white/10 text-slate-300 hover:bg-white/10 dark:border-white/10 dark:hover:bg-white/10" />
          <button onClick={onLogout} className="flex h-10 flex-1 items-center justify-center gap-2 rounded-lg text-sm text-slate-400 transition hover:bg-white/10 hover:text-white">
            <LogOut className="h-4 w-4" /> Log out
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 transition-colors dark:bg-slate-950 dark:text-slate-100">
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-64 lg:block">{sidebar}</aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button className="absolute inset-0 bg-slate-950/60 backdrop-blur-sm" onClick={() => setMobileOpen(false)} aria-label="Close navigation" />
          <aside className="relative h-full w-[min(19rem,86vw)] shadow-2xl">{sidebar}</aside>
        </div>
      )}

      <div className="lg:pl-64">
        <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/90 backdrop-blur dark:border-slate-800 dark:bg-slate-900/90">
          <div className="flex h-20 items-center gap-4 px-4 sm:px-6 lg:px-8">
            <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open navigation">
              <Menu className="h-5 w-5" />
            </Button>
            <div className="min-w-0 flex-1">
              <div className="truncate text-xs font-medium text-slate-500 dark:text-slate-400">{moduleTitle(route)}</div>
              <div className="flex min-w-0 items-center gap-2">
                <h1 className="truncate text-xl font-semibold tracking-tight">{selectedChatbot?.name ?? 'Workspace'}</h1>
                {recrawling && (
                  <span className="flex shrink-0 items-center gap-1 text-sm text-indigo-600 dark:text-indigo-400" title="Updating from your website…">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" /> Updating…
                  </span>
                )}
                {selectedChatbot?.website && (
                  <>
                    <span aria-hidden="true" className="text-slate-300 dark:text-slate-700">•</span>
                    <a
                      href={selectedChatbot.website}
                      target="_blank"
                      rel="noreferrer"
                      className="truncate text-sm text-indigo-600 hover:underline dark:text-indigo-400"
                    >
                      {selectedChatbot.website}
                    </a>
                  </>
                )}
              </div>
            </div>
            <div className="hidden items-center gap-2 sm:flex lg:hidden">
              <ThemeToggle />
            </div>
            {isImpersonating && (
              <Button size="sm" variant="accent" onClick={onReturnToAdmin}>
                <UserCog className="h-4 w-4" /> Return to admin
              </Button>
            )}
          </div>
        </header>
        <main className="w-full px-4 py-6 sm:px-6 lg:px-8 lg:py-8">{children}</main>
      </div>
    </div>
  );
}
