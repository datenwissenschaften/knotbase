import { Bot, MessageSquare, Users, Plus, ArrowUpRight, Globe } from 'lucide-react';
import { Chatbot } from '@/types';
import { Card, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { useGlobalStats } from '../hooks';

const STATUS_LABEL: Record<string, string> = { draft: 'Draft', building: 'Building…', ready: 'Ready', error: 'Needs attention' };
const STATUS_VARIANT: Record<string, 'default' | 'accent' | 'success' | 'danger'> = {
  draft: 'default', building: 'accent', ready: 'success', error: 'danger',
};

interface OverviewProps {
  chatbots: Chatbot[];
  onCreateRequest: () => void;
  onSelectBot: (id: string) => void;
  onViewAll: () => void;
}

export default function Overview({ chatbots, onCreateRequest, onSelectBot, onViewAll }: OverviewProps) {
  const { data: globalStats } = useGlobalStats();

  const stats = [
    { label: 'Assistants', value: chatbots.length.toString(), icon: Bot },
    { label: 'Total messages', value: globalStats ? globalStats.totalMessages.toString() : '—', icon: MessageSquare },
    { label: 'Active now', value: globalStats ? globalStats.activeSessions.toString() : '—', icon: Users },
  ];

  return (
    <div className="space-y-8">
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {stats.map((stat) => (
          <Card key={stat.label}>
            <CardContent>
              <div className="flex items-center gap-2 opacity-70">
                <stat.icon className="w-4 h-4" />
                <span className="text-xs font-bold uppercase tracking-wide">{stat.label}</span>
              </div>
              <div className="mt-3 text-2xl font-black">{stat.value}</div>
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="space-y-4">
        <div className="flex justify-between items-center">
          <h2 className="text-sm font-black uppercase tracking-wide">Your Assistants</h2>
          {chatbots.length > 0 && (
            <button onClick={onViewAll} className="text-xs font-bold uppercase flex items-center gap-1 hover:underline">
              View all <ArrowUpRight className="w-3 h-3" />
            </button>
          )}
        </div>

        {chatbots.length > 0 ? (
          <div className="grid md:grid-cols-2 gap-4">
            {chatbots.slice(0, 4).map((bot) => (
              <Card key={bot._id} variant="interactive" onClick={() => onSelectBot(bot._id)}>
                <CardContent>
                  <div className="flex justify-between items-start">
                    <div className="w-10 h-10 border-3 border-brutal rounded-brutal bg-brutal-muted flex items-center justify-center overflow-hidden">
                      {bot.avatar ? <img src={bot.avatar} alt="" className="w-full h-full object-cover" /> : <Bot className="w-5 h-5" />}
                    </div>
                    <Badge variant={STATUS_VARIANT[bot.status || 'draft']}>{STATUS_LABEL[bot.status || 'draft']}</Badge>
                  </div>
                  <div className="mt-4">
                    <h3 className="font-black truncate">{bot.name}</h3>
                    {bot.website && (
                      <p className="text-xs mt-1 flex items-center gap-1 truncate opacity-70"><Globe className="w-3 h-3 shrink-0" /> {bot.website.replace(/^https?:\/\//, '')}</p>
                    )}
                    <p className="text-xs mt-1 opacity-60">
                      {bot.lastKnowledgeUpdate ? `Knowledge updated ${new Date(bot.lastKnowledgeUpdate).toLocaleDateString()}` : `Created ${new Date(bot.createdAt).toLocaleDateString()}`}
                      {' · '}{bot.conversations ?? 0} chats
                    </p>
                  </div>
                  <div className="mt-4 text-xs font-bold flex items-center gap-1">
                    Open <ArrowUpRight className="w-3 h-3" />
                  </div>
                </CardContent>
              </Card>
            ))}
            <Card
              variant="flat"
              className="border-dashed flex flex-col items-center justify-center gap-3 py-10 cursor-pointer hover:bg-brutal-muted"
              onClick={onCreateRequest}
            >
              <Plus className="w-7 h-7" />
              <span className="text-sm font-bold uppercase">New assistant</span>
            </Card>
          </div>
        ) : (
          <Card variant="flat" className="border-dashed text-center py-16 flex flex-col items-center gap-3">
            <Bot className="w-10 h-10 opacity-40" />
            <h3 className="font-black">No assistants yet</h3>
            <p className="text-sm max-w-xs opacity-70">Create your first assistant to start helping your customers.</p>
            <Button onClick={onCreateRequest} className="mt-2">Create Assistant</Button>
          </Card>
        )}
      </div>
    </div>
  );
}
