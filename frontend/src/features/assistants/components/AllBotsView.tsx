import { Bot, ArrowLeft, Globe } from 'lucide-react';
import { Chatbot } from '@/types';
import { Card, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';

const STATUS_LABEL: Record<string, string> = { draft: 'Draft', building: 'Building…', ready: 'Ready', error: 'Needs attention' };
const STATUS_VARIANT: Record<string, 'default' | 'accent' | 'success' | 'danger'> = {
  draft: 'default', building: 'accent', ready: 'success', error: 'danger',
};

interface Props {
  chatbots: Chatbot[];
  onSelectBot: (id: string) => void;
  onBack: () => void;
  onCreateRequest: () => void;
}

export default function AllBotsView({ chatbots, onSelectBot, onBack, onCreateRequest }: Props) {
  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <Button variant="outline" size="sm" onClick={onBack}>
          <ArrowLeft className="w-4 h-4" /> Back
        </Button>
        <div>
          <h2 className="text-lg font-black uppercase tracking-wide">All Assistants</h2>
          <p className="text-xs opacity-70">{chatbots.length} total</p>
        </div>
      </div>

      {chatbots.length === 0 ? (
        <Card variant="flat" className="border-dashed text-center py-16">
          <Bot className="w-10 h-10 mx-auto opacity-40" />
          <div className="mt-3 text-sm font-bold">No assistants yet</div>
          <Button className="mt-4" onClick={onCreateRequest}>Create Assistant</Button>
        </Card>
      ) : (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
          {chatbots.map((bot) => (
            <Card key={bot._id} variant="interactive" onClick={() => onSelectBot(bot._id)}>
              <CardContent>
                <div className="flex justify-between items-start">
                  <div className="w-10 h-10 border-3 border-brutal rounded-brutal bg-brutal-muted flex items-center justify-center overflow-hidden">
                    {bot.avatar ? <img src={bot.avatar} alt="" className="w-full h-full object-cover" /> : <Bot className="w-5 h-5" />}
                  </div>
                  <Badge variant={STATUS_VARIANT[bot.status || 'draft']}>{STATUS_LABEL[bot.status || 'draft']}</Badge>
                </div>
                <div className="mt-3">
                  <div className="font-black truncate">{bot.name}</div>
                  {bot.website && <div className="text-xs mt-1 flex items-center gap-1 truncate opacity-70"><Globe className="w-3 h-3 shrink-0" /> {bot.website.replace(/^https?:\/\//, '')}</div>}
                  <div className="text-xs mt-1 opacity-60">
                    {bot.lastKnowledgeUpdate ? `Updated ${new Date(bot.lastKnowledgeUpdate).toLocaleDateString()}` : `Created ${new Date(bot.createdAt).toLocaleDateString()}`}
                    {' · '}{bot.conversations ?? 0} chats
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
