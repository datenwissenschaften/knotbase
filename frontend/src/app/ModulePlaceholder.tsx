import { BarChart3, Bot, Bug, UsersRound, type LucideIcon } from 'lucide-react';
import type { Chatbot } from '@/types';

type ModuleName = 'crm' | 'bugs' | 'analytics';

const MODULES: Record<ModuleName, { title: string; description: string; icon: LucideIcon }> = {
  crm: {
    title: 'Customers',
    description: 'Turn assistant conversations into contacts, follow-ups, and customer history.',
    icon: UsersRound,
  },
  bugs: {
    title: 'Open Issues',
    description: 'Collect, triage, and track product issues reported in customer conversations.',
    icon: Bug,
  },
  analytics: {
    title: 'Insights',
    description: 'Understand usage, popular questions, answer quality, and knowledge gaps.',
    icon: BarChart3,
  },
};

export default function ModulePlaceholder({ module, chatbot }: { module: ModuleName; chatbot: Chatbot | null }) {
  const config = MODULES[module];
  const Icon = config.icon;

  return (
    <div className="flex min-h-[calc(100vh-10rem)] items-center justify-center">
      <div className="w-full max-w-2xl rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm sm:p-12 dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600 dark:bg-indigo-950 dark:text-indigo-300">
          <Icon className="h-7 w-7" />
        </div>
        <div className="mt-6 inline-flex items-center gap-2 rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800 dark:text-slate-300">
          <Bot className="h-3.5 w-3.5" /> {chatbot?.name ?? 'Select a tenant'}
        </div>
        <h2 className="mt-4 text-2xl font-semibold tracking-tight">{config.title} is coming soon</h2>
        <p className="mx-auto mt-3 max-w-md text-sm leading-6 text-slate-500 dark:text-slate-400">{config.description}</p>
        <div className="mt-8 rounded-xl border border-dashed border-slate-300 bg-slate-50 px-5 py-4 text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-950/60 dark:text-slate-400">
          This module will use the tenant selected in the sidebar.
        </div>
      </div>
    </div>
  );
}
