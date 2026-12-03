import { useEffect, useState } from 'react';
import { FileText, Loader2, Plus, Save, Trash2 } from 'lucide-react';
import MDEditor, { commands } from '@uiw/react-md-editor/common';
import '@uiw/react-md-editor/markdown-editor.css';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  useCreateKnowledgeFile, useDeleteKnowledgeFile, useKnowledgeFiles, useUpdateKnowledgeFile,
} from '../hooks';

interface KnowledgeFilesEditorProps {
  chatbotId: string;
}

const EMPTY_NAME = 'new-knowledge.md';

export default function KnowledgeFilesEditor({ chatbotId }: KnowledgeFilesEditorProps) {
  const filesQuery = useKnowledgeFiles(chatbotId);
  const createFile = useCreateKnowledgeFile(chatbotId);
  const updateFile = useUpdateKnowledgeFile(chatbotId);
  const deleteFile = useDeleteKnowledgeFile(chatbotId);
  const files = filesQuery.data ?? [];
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draftName, setDraftName] = useState('');
  const [draftContent, setDraftContent] = useState('');
  const [isNew, setIsNew] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [message, setMessage] = useState('');

  const selectedFile = files.find((file) => file.id === selectedId);

  useEffect(() => {
    if (isNew || dirty) return;
    if (selectedId && !selectedFile) return;
    const file = selectedFile ?? files[0];
    if (!file) return;
    setSelectedId(file.id);
    setDraftName(file.name);
    setDraftContent(file.content);
  }, [dirty, files, isNew, selectedFile]);

  const selectFile = (id: string) => {
    const file = files.find((item) => item.id === id);
    if (!file) return;
    setSelectedId(file.id);
    setDraftName(file.name);
    setDraftContent(file.content);
    setIsNew(false);
    setDirty(false);
    setMessage('');
  };

  const startNewFile = () => {
    setSelectedId(null);
    setDraftName(EMPTY_NAME);
    setDraftContent('# New knowledge\n\nAdd the information your assistant should know.');
    setIsNew(true);
    setDirty(true);
    setMessage('');
  };

  const saveFile = async () => {
    if (!draftName.trim() || !draftContent.trim()) {
      setMessage('Add a file name and some Markdown content first.');
      return;
    }
    setMessage('');
    try {
      if (isNew) {
        const file = await createFile.mutateAsync({ name: draftName, content: draftContent });
        setSelectedId(file.id);
        setDraftName(file.name);
        setDraftContent(file.content);
        setIsNew(false);
      } else if (selectedId) {
        const file = await updateFile.mutateAsync({ id: selectedId, name: draftName, content: draftContent });
        setSelectedId(file.id);
        setDraftName(file.name);
        setDraftContent(file.content);
      }
      setDirty(false);
      setMessage('Saved. The assistant will use this Markdown immediately.');
    } catch (error: unknown) {
      setMessage((error as Error).message || 'Could not save this file.');
    }
  };

  const removeFile = async () => {
    if (!selectedId || !confirm(`Delete ${draftName}?`)) return;
    try {
      await deleteFile.mutateAsync(selectedId);
      const next = files.find((file) => file.id !== selectedId);
      if (next) selectFile(next.id);
      else {
        setSelectedId(null);
        setDraftName('');
        setDraftContent('');
      }
      setMessage('File deleted.');
    } catch (error: unknown) {
      setMessage((error as Error).message || 'Could not delete this file.');
    }
  };

  const saving = createFile.isPending || updateFile.isPending;

  return (
    <section className="rounded-brutal border-3 border-brutal bg-brutal-bg p-5 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="font-semibold flex items-center gap-2"><FileText className="w-4 h-4" /> Custom Knowledge</h3>
          <p className="text-xs opacity-70 mt-1">Add and edit information that is not available on your website.</p>
        </div>
        <Button type="button" size="sm" onClick={startNewFile}><Plus className="w-3.5 h-3.5" /> New file</Button>
      </div>

      {filesQuery.isLoading ? (
        <div className="flex items-center gap-2 text-sm opacity-70"><Loader2 className="w-4 h-4 animate-spin" /> Loading knowledge files…</div>
      ) : filesQuery.isError ? (
        <p className="text-sm text-brutal-destructive">{(filesQuery.error as Error).message}</p>
      ) : (
        <div className="grid gap-4 md:grid-cols-[minmax(180px,0.35fr)_minmax(0,1fr)]">
          <div className="space-y-2">
            {files.length === 0 && !isNew && <p className="text-xs opacity-60 py-4">No Markdown files yet.</p>}
            {files.map((file) => (
              <button
                key={file.id}
                type="button"
                onClick={() => selectFile(file.id)}
                className={`w-full text-left rounded-brutal border-3 border-brutal px-3 py-2 text-xs font-medium flex items-center gap-2 ${selectedId === file.id ? 'bg-brutal-primary' : 'bg-brutal-muted hover:bg-brutal-accent/30'}`}
              >
                <FileText className="w-3.5 h-3.5 shrink-0" />
                <span className="truncate">{file.name}</span>
              </button>
            ))}
          </div>

          {(selectedFile || isNew || selectedId) && (
            <div className="space-y-3">
              <div className="space-y-1.5">
                <Label htmlFor="knowledge-file-name">File name</Label>
                <Input id="knowledge-file-name" value={draftName} onChange={(event) => { setDraftName(event.target.value); setDirty(true); }} placeholder={EMPTY_NAME} />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="knowledge-file-content">Markdown content</Label>
                <div data-color-mode={document.documentElement.classList.contains('dark') ? 'dark' : 'light'}>
                  <MDEditor
                    data-color-mode={document.documentElement.classList.contains('dark') ? 'dark' : 'light'}
                    value={draftContent}
                    onChange={(value) => { setDraftContent(value ?? ''); setDirty(true); }}
                    preview="edit"
                    commands={commands.getCommands()}
                    extraCommands={[]}
                    highlightEnable
                    height={420}
                    visibleDragbar={false}
                    textareaProps={{ id: 'knowledge-file-content', 'aria-label': 'Markdown content', spellCheck: false }}
                  />
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button type="button" onClick={saveFile} disabled={saving || deleteFile.isPending}><Save className="w-4 h-4" /> {saving ? 'Saving…' : 'Save changes'}</Button>
                {!isNew && <Button type="button" variant="danger" onClick={removeFile} disabled={saving || deleteFile.isPending}><Trash2 className="w-4 h-4" /> Delete file</Button>}
                {message && <span className="text-xs opacity-70">{message}</span>}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
