import { REPOSITORY_URL } from '../repository';

export default function SiteFooter() {
  return (
    <footer className="border-t border-slate-200/80 px-5 py-10 dark:border-slate-800/80 sm:px-8">
      <div className="mx-auto flex max-w-6xl flex-col gap-3 text-sm text-slate-500 dark:text-slate-400 sm:flex-row sm:justify-between">
        <p>Knotbase is open source under the MIT License.</p>
        <a href={REPOSITORY_URL} target="_blank" rel="noreferrer" className="transition-colors hover:text-slate-950 dark:hover:text-white">Source code on GitHub</a>
      </div>
    </footer>
  );
}
