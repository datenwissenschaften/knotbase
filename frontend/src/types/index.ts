import { LucideIcon } from "lucide-react";

export type NavSection = 'overview' | 'chatbots' | 'knowledge' | 'settings';

export type AssistantStatus = 'draft' | 'building' | 'ready' | 'error';

export interface Chatbot {
  _id: string;
  name: string;
  avatar?: string;
  accentColor?: string;
  theme?: string;
  createdAt: string;
  website?: string;
  status?: AssistantStatus;
  lastKnowledgeUpdate?: string | null;
  conversations?: number;
  messages?: number;
}

export interface NavItem {
  id: NavSection;
  label: string;
  icon: LucideIcon;
}
