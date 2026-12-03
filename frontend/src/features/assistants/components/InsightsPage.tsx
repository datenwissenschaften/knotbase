import { useMemo, useState } from 'react';
import {
  ArrowDown,
  CalendarDays,
  Clock,
  Code2,
  Eye,
  Globe2,
  MessageCircle,
  MousePointerClick,
  Send,
  Users,
} from 'lucide-react';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import type { Chatbot } from '@/types';
import type { InsightTopItem, InsightsChannel, InsightsCounts, InsightsResponse } from '../api';
import { useInsights } from '../hooks';

type Preset = '24h' | '7d' | '28d' | 'custom';

interface DateRange {
  from: Date;
  to: Date;
}

const PRESETS: { value: Preset; label: string }[] = [
  { value: '24h', label: 'Last 24 hours' },
  { value: '7d', label: 'Last 7 days' },
  { value: '28d', label: 'Last 28 days' },
  { value: 'custom', label: 'Custom' },
];

function presetRange(preset: Exclude<Preset, 'custom'>): DateRange {
  const to = new Date();
  const duration = preset === '24h' ? 24 * 60 * 60 * 1000 : Number.parseInt(preset, 10) * 24 * 60 * 60 * 1000;
  return { from: new Date(to.getTime() - duration), to };
}

function inputDate(date: Date): string {
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 10);
}

function formatRate(value: number): string {
  return `${value.toLocaleString(undefined, { maximumFractionDigits: 1 })}%`;
}

function formatDuration(ms: number): string {
  if (ms < 1000) return `${Math.round(ms)}ms`;
  return `${(ms / 1000).toLocaleString(undefined, { maximumFractionDigits: 1 })}s`;
}

// One hue (amber), light-to-dark for magnitude — a separate step per mode so the ramp still
// reads against each surface, rather than relying on Tailwind's automatic dark: inversion.
const LATENCY_BAR_SHADES = [
  'bg-amber-200 dark:bg-amber-950',
  'bg-amber-300 dark:bg-amber-900',
  'bg-amber-400 dark:bg-amber-800',
  'bg-amber-400 dark:bg-amber-700',
  'bg-amber-500 dark:bg-amber-700',
  'bg-amber-500 dark:bg-amber-600',
  'bg-amber-600 dark:bg-amber-600',
  'bg-amber-700 dark:bg-amber-500',
  'bg-amber-800 dark:bg-amber-400',
  'bg-amber-900 dark:bg-amber-300',
] as const;

function LatencyChart({ deciles }: { deciles: number[] }) {
  const [hovered, setHovered] = useState<number | null>(null);

  if (!deciles.length) {
    return (
      <div className="mt-6 border-t border-slate-200 pt-5 text-sm text-slate-500 dark:border-slate-800 dark:text-slate-400">
        No completed replies with a recorded response time in this period.
      </div>
    );
  }

  const max = Math.max(...deciles, 1);
  const median = deciles[4];
  const p90 = deciles[8];

  return (
    <div className="mt-6 border-t border-slate-200 pt-5 dark:border-slate-800">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
            <Clock className="h-4 w-4 text-amber-600 dark:text-amber-400" /> Reply time
          </h3>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Each bar is the response time that percentage of full replies beat, from fastest to slowest.
          </p>
        </div>
        <div className="flex gap-4 text-right">
          <div>
            <div className="text-[10px] font-medium uppercase tracking-wide text-slate-500">Median</div>
            <div className="text-lg font-semibold tabular-nums text-slate-900 dark:text-white">{formatDuration(median)}</div>
          </div>
          <div>
            <div className="text-[10px] font-medium uppercase tracking-wide text-slate-500">Slowest 10%</div>
            <div className="text-lg font-semibold tabular-nums text-slate-900 dark:text-white">{formatDuration(p90)}</div>
          </div>
        </div>
      </div>

      <div className="mt-5 flex h-36 items-end gap-1">
        {deciles.map((value, index) => (
          <div key={index} className="relative flex h-full flex-1 flex-col items-center justify-end">
            {hovered === index && (
              <div className="absolute -top-8 z-10 whitespace-nowrap rounded-md bg-slate-900 px-2 py-1 text-xs font-medium text-white shadow-sm dark:bg-slate-700">
                {formatDuration(value)}
              </div>
            )}
            <button
              type="button"
              onMouseEnter={() => setHovered(index)}
              onMouseLeave={() => setHovered(null)}
              onFocus={() => setHovered(index)}
              onBlur={() => setHovered(null)}
              aria-label={`${(index + 1) * 10}th percentile: ${formatDuration(value)}`}
              className={`w-full rounded-t transition-[height] duration-300 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-600 ${LATENCY_BAR_SHADES[index]}`}
              style={{ height: `${Math.max(4, (value / max) * 100)}%` }}
            />
          </div>
        ))}
      </div>
      <div className="mt-1.5 flex gap-1 text-center text-[10px] font-medium text-slate-500 dark:text-slate-400">
        {deciles.map((_, index) => (
          <div key={index} className="flex-1 tabular-nums">p{(index + 1) * 10}</div>
        ))}
      </div>
    </div>
  );
}

const stageConfig = [
  { key: 'uniqueUsers', label: 'Unique users', icon: Users, color: 'from-indigo-600 to-indigo-500' },
  { key: 'messages', label: 'Messages', icon: Send, color: 'from-violet-600 to-violet-500' },
  { key: 'ctaDisplayed', label: 'CTA displayed', icon: Eye, color: 'from-cyan-600 to-cyan-500' },
  { key: 'ctaClicked', label: 'CTA clicked', icon: MousePointerClick, color: 'from-emerald-600 to-emerald-500' },
] as const;

function RankedItems({ items, title, emptyLabel }: { items: InsightTopItem[]; title: string; emptyLabel: string }) {
  if (!items.length) return (
    <div className="mt-4 border-t border-white/20 pt-3">
      <div className="text-[10px] font-semibold uppercase tracking-wider text-white/70">{title}</div>
      <div className="mt-1 text-xs text-white/65">{emptyLabel}</div>
    </div>
  );
  return (
    <div className="mt-4 border-t border-white/20 pt-3">
      <div className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-white/70">{title}</div>
      <ol className="space-y-1.5">
        {items.map((item, index) => (
          <li key={`${item.label}-${item.targetUrl}`} className="flex min-w-0 items-center gap-2 text-xs">
            <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-white/15 font-semibold">{index + 1}</span>
            <span className="min-w-0 flex-1 truncate" title={item.label}>{item.label}</span>
            <span className="shrink-0 rounded-md bg-black/10 px-1.5 py-0.5 font-semibold tabular-nums">{item.count}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

function Funnel({ counts, channel, topItems, conversionRates }: {
  counts: InsightsCounts;
  channel: InsightsChannel;
  topItems: InsightsResponse['topItems'];
  conversionRates: InsightsResponse['conversionRates'];
}) {
  const stages = stageConfig.map((stage) => ({ ...stage, count: counts[stage.key] }));
  const base = Math.max(...stages.map((stage) => stage.count), 1);

  return (
    <div>
      <div className="mb-6 flex flex-col gap-3 border-b border-slate-200 pb-5 sm:flex-row sm:items-end sm:justify-between dark:border-slate-800">
        <div>
          <h2 className="text-lg font-semibold tracking-tight">
            {channel === 'widget' ? 'Website widget funnel' : channel === 'whatsapp' ? 'WhatsApp funnel' : 'REST API funnel'}
          </h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Unique users is reach; messages, CTA displays, and CTA clicks are totals, so each
            arrow is the share of the stage above it that carried through.
          </p>
        </div>
        <div className="rounded-xl bg-slate-100 px-4 py-3 text-right dark:bg-slate-800">
          <div className="text-xs font-medium uppercase tracking-wide text-slate-500">End-to-end conversion</div>
          <div className="mt-0.5 text-2xl font-semibold text-slate-900 dark:text-white">
            {formatRate(conversionRates.overall)}
          </div>
        </div>
      </div>

      <div className="mx-auto flex max-w-4xl flex-col items-center">
        {stages.map((stage, index) => {
          const Icon = stage.icon;
          const allZero = stages.every((entry) => entry.count === 0);
          const proportionalWidth = allZero ? 100 - index * 12 : 32 + (stage.count / base) * 68;
          const rankedItems = stage.key === 'messages'
            ? topItems.messages
            : stage.key === 'ctaDisplayed'
              ? topItems.ctaDisplayed
              : stage.key === 'ctaClicked' ? topItems.ctaClicked : null;
          const stageRate = stage.key === 'messages'
            ? conversionRates.messages
            : stage.key === 'ctaDisplayed'
              ? conversionRates.ctaDisplayed
              : stage.key === 'ctaClicked' ? conversionRates.ctaClicked : null;
          return (
            <div key={stage.key} className="flex w-full flex-col items-center">
              {index > 0 && (
                <div className="flex h-14 flex-col items-center justify-center text-slate-400">
                  <span className="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-semibold text-slate-700 shadow-sm dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200">
                    {formatRate(stageRate ?? 0)}
                  </span>
                  <ArrowDown className="h-4 w-4" />
                </div>
              )}
              <div
                className={`min-w-[12rem] rounded-2xl bg-gradient-to-r ${stage.color} px-4 py-5 text-white shadow-sm transition-[width] duration-300 sm:min-w-[16rem] sm:px-5`}
                style={{ width: `${Math.min(100, Math.max(32, proportionalWidth))}%` }}
              >
                <div className="flex items-center justify-between gap-4">
                  <div className="flex min-w-0 items-center gap-3">
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white/15">
                      <Icon className="h-5 w-5" />
                    </span>
                    <div>
                      <div className="font-semibold">{stage.label}</div>
                      <div className="text-xs text-white/75">
                        {stage.key === 'uniqueUsers'
                          ? channel === 'widget' ? 'People who loaded the widget' : channel === 'whatsapp' ? 'People who contacted the number' : 'External users sent by your integration'
                          : stage.key === 'messages' ? 'Total messages sent, of any intent'
                            : stage.key === 'ctaDisplayed' ? 'Total times a CTA was shown' : 'Total times a shown CTA was tapped'}
                      </div>
                    </div>
                  </div>
                  <div className="text-3xl font-semibold tabular-nums">{stage.count.toLocaleString()}</div>
                </div>
                {rankedItems && (
                  <RankedItems
                    items={rankedItems}
                    title={stage.key === 'messages' ? 'Top 5 intents' : stage.key === 'ctaDisplayed' ? 'Top 5 displayed' : 'Top 5 clicked'}
                    emptyLabel={stage.key === 'messages' ? 'No message intents in this period' : 'No CTA activity in this period'}
                  />
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default function InsightsPage({ chatbot }: { chatbot: Chatbot | null }) {
  const [channel, setChannel] = useState<InsightsChannel>('widget');
  const [preset, setPreset] = useState<Preset>('24h');
  const [range, setRange] = useState<DateRange>(() => presetRange('24h'));
  const [customFrom, setCustomFrom] = useState(() => inputDate(new Date(Date.now() - 6 * 86_400_000)));
  const [customTo, setCustomTo] = useState(() => inputDate(new Date()));

  const requestRange = useMemo(() => ({ from: range.from.toISOString(), to: range.to.toISOString() }), [range]);
  const insights = useInsights(chatbot?._id ?? '', channel, requestRange.from, requestRange.to);

  const selectPreset = (next: Preset) => {
    setPreset(next);
    if (next !== 'custom') setRange(presetRange(next));
  };

  const applyCustomRange = () => {
    if (!customFrom || !customTo) return;
    const from = new Date(`${customFrom}T00:00:00`);
    const to = new Date(`${customTo}T00:00:00`);
    to.setDate(to.getDate() + 1);
    if (from >= to) return;
    setRange({ from, to });
  };

  if (!chatbot) {
    return <div className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-900">Select an assistant to view insights.</div>;
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight">Conversion insights</h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">See how visitors move from first contact to clicking a call to action.</p>
        </div>
        <div className="flex flex-wrap gap-2" aria-label="Insights date range">
          {PRESETS.map((item) => (
            <button
              key={item.value}
              type="button"
              onClick={() => selectPreset(item.value)}
              className={`h-10 rounded-lg border px-3 text-sm font-medium transition ${
                preset === item.value
                  ? 'border-indigo-600 bg-indigo-600 text-white'
                  : 'border-slate-200 bg-white text-slate-600 hover:border-indigo-300 hover:text-indigo-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300'
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      {preset === 'custom' && (
        <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-end dark:border-slate-800 dark:bg-slate-900">
          <CalendarDays className="mb-2 hidden h-5 w-5 text-indigo-500 sm:block" />
          <label className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            From
            <input type="date" value={customFrom} max={customTo} onChange={(event) => setCustomFrom(event.target.value)} className="mt-1 block h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm font-normal normal-case text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
          </label>
          <label className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            To
            <input type="date" value={customTo} min={customFrom} onChange={(event) => setCustomTo(event.target.value)} className="mt-1 block h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm font-normal normal-case text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-white" />
          </label>
          <button type="button" onClick={applyCustomRange} className="h-10 rounded-lg bg-indigo-600 px-4 text-sm font-medium text-white hover:bg-indigo-700">Apply range</button>
        </div>
      )}

      <Tabs value={channel} onValueChange={(value) => setChannel(value as InsightsChannel)}>
        <TabsList className="w-full sm:w-auto">
          <TabsTrigger value="widget" className="flex-1 gap-2 sm:flex-none"><Globe2 className="h-4 w-4" /> Widget</TabsTrigger>
          <TabsTrigger value="whatsapp" className="flex-1 gap-2 sm:flex-none"><MessageCircle className="h-4 w-4" /> WhatsApp</TabsTrigger>
          <TabsTrigger value="api" className="flex-1 gap-2 sm:flex-none"><Code2 className="h-4 w-4" /> API</TabsTrigger>
        </TabsList>
      </Tabs>

      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-8 dark:border-slate-800 dark:bg-slate-900">
        {insights.isLoading ? (
          <div className="space-y-4" aria-label="Loading insights">
            {[100, 82, 65, 48].map((width) => <div key={width} className="mx-auto h-20 animate-pulse rounded-2xl bg-slate-100 dark:bg-slate-800" style={{ width: `${width}%` }} />)}
          </div>
        ) : insights.isError ? (
          <div className="py-16 text-center text-sm text-red-600 dark:text-red-400">{insights.error.message}</div>
        ) : insights.data ? (
          <>
            <Funnel
              counts={insights.data.counts}
              channel={channel}
              topItems={insights.data.topItems}
              conversionRates={insights.data.conversionRates}
            />
            <LatencyChart deciles={insights.data.latencyDeciles} />
          </>
        ) : null}
      </div>
    </div>
  );
}
