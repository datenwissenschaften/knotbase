import { ArrowRight, ArrowUpRight, Bot } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { ThemeToggle } from '@/components/theme-toggle';
import SiteFooter from './SiteFooter';
import { REPOSITORY_URL } from '../repository';

interface LandingPageProps {
  authenticated: boolean;
  registrationEnabled: boolean;
  onGetStarted: () => void;
  onLogin: () => void;
}

const QUICKSTART = `git clone ${REPOSITORY_URL}.git
cd knotbase
cp .env.example .env    # set JWT_SECRET and OPENROUTER_API_KEY
docker compose up --build
# open http://localhost:8000`;

function WidgetPreview() {
  return (
    <figure className="overflow-hidden rounded-[1.75rem] border border-slate-200 bg-white p-2 shadow-2xl shadow-indigo-950/10 dark:border-slate-700 dark:bg-slate-800">
      <div className="overflow-hidden rounded-[1.25rem] bg-[#f7f8fc] dark:bg-slate-900">
        <div className="flex items-center gap-3 bg-indigo-600 px-5 py-4 text-white dark:bg-indigo-500">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-white/15"><Bot className="h-5 w-5" /></div>
          <div><p className="text-sm font-semibold">RetroSpeedLab</p><p className="text-[11px] text-indigo-100">Answers from www.retrospeedlab.com and docs.retrospeedlab.com</p></div>
        </div>
        <div className="flex flex-col gap-3 p-5 text-sm">
          <div className="ml-auto max-w-[82%] rounded-2xl rounded-br-md bg-indigo-600 px-4 py-3 leading-6 text-white">Which games does the AI speedrun on stream?</div>
          <div className="max-w-[88%] rounded-2xl rounded-bl-md bg-white px-4 py-3 leading-6 text-slate-600 shadow-sm dark:bg-slate-800 dark:text-slate-200">It plays the 8-bit games it builds itself. The docs list every game with its current route and record.</div>
        </div>
      </div>
      <figcaption className="px-3 pb-1 pt-3 text-center text-xs text-slate-500 dark:text-slate-400">The embedded widget answering from a crawled website.</figcaption>
    </figure>
  );
}

export default function LandingPage({ authenticated, registrationEnabled, onGetStarted, onLogin }: LandingPageProps) {
  return (
    <div className="min-h-screen bg-[#f7f8fc] text-slate-950 dark:bg-slate-950 dark:text-slate-50">
      <nav className="border-b border-slate-200/80 dark:border-slate-800/80">
        <div className="mx-auto flex h-[4.5rem] max-w-6xl items-center justify-between px-5 sm:px-8">
          <span className="flex items-center gap-3 font-semibold tracking-[-0.03em]"><img src="/logo.png" alt="" className="h-9 w-9 object-contain" />Knotbase</span>
          <div className="flex items-center gap-2 sm:gap-3">
            <ThemeToggle />
            <Button variant="ghost" size="sm" onClick={onLogin}>{authenticated ? 'Go to app' : 'Log in'}</Button>
            {!authenticated && registrationEnabled && <Button size="sm" onClick={onGetStarted}>Get started <ArrowUpRight className="h-4 w-4" /></Button>}
          </div>
        </div>
      </nav>

      <main className="mx-auto grid max-w-6xl items-center gap-14 px-5 py-20 sm:px-8 lg:grid-cols-2">
        <div className="space-y-6">
          <h1 className="text-4xl font-semibold leading-tight tracking-[-0.05em] sm:text-5xl">An open-source chatbot for your website, on your own server.</h1>
          <p className="text-lg leading-8 text-slate-600 dark:text-slate-300">
            Knotbase crawls your website into Markdown, answers visitor questions grounded in that knowledge with any OpenAI-compatible model, and embeds with a two-line snippet. MIT licensed.
          </p>
          <div className="flex flex-col gap-3 sm:flex-row">
            <Button size="xl" asChild><a href={REPOSITORY_URL} target="_blank" rel="noreferrer">View on GitHub <ArrowUpRight className="h-4 w-4" /></a></Button>
            <Button size="xl" variant="outline" onClick={authenticated || !registrationEnabled ? onLogin : onGetStarted}>{authenticated ? 'Go to app' : 'Sign in'} <ArrowRight className="h-4 w-4" /></Button>
          </div>
          <div>
            <h2 className="text-sm font-semibold uppercase tracking-[0.18em] text-indigo-600 dark:text-indigo-400">Quickstart</h2>
            <pre className="mt-3 overflow-x-auto rounded-xl bg-slate-950 p-4 text-xs leading-6 text-slate-100">{QUICKSTART}</pre>
          </div>
        </div>
        <WidgetPreview />
      </main>

      <SiteFooter />
    </div>
  );
}
