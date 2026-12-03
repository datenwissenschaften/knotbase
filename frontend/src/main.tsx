import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClientProvider } from '@tanstack/react-query';
import App from './app/App.tsx';
import { ThemeProvider } from './components/theme-provider.tsx';
import { queryClient } from './lib/queryClient.ts';
import './index.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <ThemeProvider>
        <QueryClientProvider client={queryClient}>
          <Routes>
            <Route path="/" element={<App />} />
            <Route path="/auth/callback" element={<App />} />
            <Route path="/assistants" element={<App />} />
            <Route path="/assistants/all" element={<App />} />
            <Route path="/assistants/:assistantId" element={<App />} />
            <Route path="/assistants/:assistantId/:tab" element={<App />} />
            <Route path="/crm" element={<App />} />
            <Route path="/bugs" element={<App />} />
            <Route path="/analytics" element={<App />} />
            <Route path="/api-docs" element={<App />} />
            <Route path="/admin/users" element={<App />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </QueryClientProvider>
      </ThemeProvider>
    </BrowserRouter>
  </StrictMode>,
);
