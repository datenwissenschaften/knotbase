import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import ChatbotDashboard from '@/features/assistants/components/ChatbotDashboard';
import Overview from '@/features/assistants/components/Overview';
import BotCreationWizard from '@/features/assistants/components/BotCreationWizard';
import KnowledgeSection from '@/features/assistants/components/KnowledgeSection';
import LandingPage from '@/features/landing/components/LandingPage';
import Auth from '@/features/auth/components/Auth';
import MagicLinkCallback from '@/features/auth/components/MagicLinkCallback';
import { useAuthConfig, useSession } from '@/features/auth/hooks';
import {
  useAssistants, useDeleteAssistant, usePatchAssistantCache,
  useAddUrlSource,
} from '@/features/assistants/hooks';
import { Chatbot } from '@/types';
import { assistantPath, parseAppRoute, shouldShowLanding } from './routes';
import AdminShell from './AdminShell';
import ModulePlaceholder from './ModulePlaceholder';
import UserAdminPage from '@/features/admin/UserAdminPage';
import InsightsPage from '@/features/assistants/components/InsightsPage';
import ApiDocsPage from '@/features/assistants/components/ApiDocsPage';

const SELECTED_TENANT_KEY = 'knotbase_selected_tenant';

export default function App() {
  const { user, signIn, signOut, isImpersonating, startImpersonation, returnToAdmin } = useSession();
  const location = useLocation();
  const navigate = useNavigate();
  const route = parseAppRoute(location.pathname);
  const [showAuth, setShowAuth] = useState(false);
  const [showBotWizard, setShowBotWizard] = useState(false);
  const [forceWizardFor, setForceWizardFor] = useState<string | null>(null);
  const [selectedTenantId, setSelectedTenantId] = useState(() => localStorage.getItem(SELECTED_TENANT_KEY));

  const routeBotId = route.kind === 'assistant' ? route.assistantId : null;

  const assistantsQuery = useAssistants(!!user);
  const chatbots = assistantsQuery.data ?? [];
  const selectedBot = chatbots.find((b) => b._id === (routeBotId ?? selectedTenantId))
    ?? chatbots[0]
    ?? null;

  const deleteAssistant = useDeleteAssistant();
  const patchAssistantCache = usePatchAssistantCache();
  const addUrlSource = useAddUrlSource(selectedBot?._id ?? '');
  const authConfigQuery = useAuthConfig();
  const registrationEnabled = authConfigQuery.data?.registrationsEnabled ?? false;

  const openBotWizard = () => setShowBotWizard(true);

  const handleAuthSuccess = (authedUser: Parameters<typeof signIn>[0], accessToken: string, refreshToken: string) => {
    signIn(authedUser, accessToken, refreshToken);
    setShowAuth(false);
    navigate('/assistants', { replace: true });
  };

  const handleLogout = () => {
    signOut();
    setForceWizardFor(null);
    navigate('/', { replace: true });
  };

  const deleteBot = async (id: string) => {
    if (!window.confirm('Delete this assistant and everything it knows?')) return;
    await deleteAssistant.mutateAsync(id);
    navigate('/assistants');
  };

  const updateChatbot = (id: string, updates: Partial<Chatbot>) => patchAssistantCache(id, updates);

  useEffect(() => {
    if (!assistantsQuery.isFetched) return;

    const routeChatbot = routeBotId ? chatbots.find((bot) => bot._id === routeBotId) : null;
    const savedChatbot = selectedTenantId ? chatbots.find((bot) => bot._id === selectedTenantId) : null;
    const preferredChatbot = routeChatbot ?? savedChatbot ?? chatbots[0] ?? null;

    if (preferredChatbot && preferredChatbot._id !== selectedTenantId) {
      setSelectedTenantId(preferredChatbot._id);
      localStorage.setItem(SELECTED_TENANT_KEY, preferredChatbot._id);
    }

    if (route.kind === 'assistant' && !routeChatbot) {
      navigate(preferredChatbot ? assistantPath(preferredChatbot._id) : '/assistants', { replace: true });
      return;
    }

    if ((route.kind === 'assistants' || route.kind === 'all-assistants') && preferredChatbot) {
      navigate(assistantPath(preferredChatbot._id), { replace: true });
    }
  }, [assistantsQuery.isFetched, chatbots, navigate, route.kind, routeBotId, selectedTenantId]);

  const selectTenant = (id: string) => {
    if (!id) return;
    setSelectedTenantId(id);
    localStorage.setItem(SELECTED_TENANT_KEY, id);
    if (route.kind === 'assistant') {
      navigate(assistantPath(id, route.tab ?? 'test'));
    } else if (route.kind === 'assistants' || route.kind === 'all-assistants') {
      navigate(assistantPath(id));
    }
  };

  if (route.kind === 'auth-callback') {
    const token = new URLSearchParams(location.search).get('token');
    return (
      <MagicLinkCallback
        token={token}
        onSuccess={handleAuthSuccess}
        onCancel={() => navigate('/', { replace: true })}
      />
    );
  }

  if (shouldShowLanding(route, !!user)) {
    return (
      <>
        <LandingPage
          authenticated={!!user}
          registrationEnabled={registrationEnabled}
          onGetStarted={() => user ? navigate('/assistants') : setShowAuth(true)}
          onLogin={() => user ? navigate('/assistants') : setShowAuth(true)}
        />
        {!user && showAuth && (
          <Auth
            registrationEnabled={registrationEnabled}
            onClose={() => setShowAuth(false)}
          />
        )}
      </>
    );
  }

  const content = route.kind === 'users' ? (
    user?.isAdmin === true ? (
      <UserAdminPage onImpersonate={(target, accessToken) => {
        startImpersonation(target, accessToken);
        navigate('/assistants', { replace: true });
      }} />
    ) : (
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">Administrator access required.</div>
    )
  ) : route.kind === 'analytics' ? (
    <InsightsPage chatbot={selectedBot} />
  ) : route.kind === 'api-docs' ? (
    <ApiDocsPage chatbot={selectedBot} />
  ) : route.kind === 'crm' || route.kind === 'bugs' ? (
    <ModulePlaceholder module={route.kind} chatbot={selectedBot} />
  ) : route.kind === 'assistant' && selectedBot ? (
          <ChatbotDashboard
            chatbot={selectedBot}
            activeTab={route.kind === 'assistant' ? route.tab ?? 'test' : 'test'}
            onTabChange={(tab) => navigate(assistantPath(selectedBot._id, tab))}
            onDeleteBot={deleteBot}
            onChatbotUpdate={updateChatbot}
          />
  ) : assistantsQuery.isLoading ? (
    <div className="text-sm text-slate-500">Loading workspace…</div>
  ) : (
    <Overview chatbots={chatbots} onCreateRequest={openBotWizard} onSelectBot={(id) => navigate(assistantPath(id))} onViewAll={() => navigate('/assistants/all')} />
  );

  return (
    <AdminShell
      chatbots={chatbots}
      selectedChatbot={selectedBot}
      route={route}
      user={user}
      onChatbotChange={selectTenant}
      onCreateChatbot={openBotWizard}
      onLogout={handleLogout}
      isImpersonating={isImpersonating}
      onReturnToAdmin={() => {
        returnToAdmin();
        navigate('/admin/users', { replace: true });
      }}
    >
      {content}

      {showBotWizard && (
        <BotCreationWizard
          onCreated={(bot) => {
            setShowBotWizard(false);
            setForceWizardFor(bot._id);
            navigate(assistantPath(bot._id, 'knowledge'));
          }}
          onCancel={() => setShowBotWizard(false)}
        />
      )}
      {forceWizardFor && selectedBot && (
        <KnowledgeSection
          chatbotId={selectedBot._id}
          businessName={selectedBot.name}
          skipIntake
          onAddUrl={(url) => addUrlSource.mutateAsync(url)}
          onDashboard={() => setForceWizardFor(null)}
          onCancel={() => setForceWizardFor(null)}
        />
      )}
    </AdminShell>
  );
}
