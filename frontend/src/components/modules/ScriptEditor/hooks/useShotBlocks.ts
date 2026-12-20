import { useCallback, useMemo, useSyncExternalStore } from 'react';
import type { Node } from '@tiptap/pm/model';
import type { Editor } from '@tiptap/react';
import type { PipelineStatus } from '../extensions/ShotBlock';

export interface DocumentShot {
  node: Node;
  pos: number;
  id: string;
  shotNumber: number;
  status: PipelineStatus;
  description: string;
}

export function useShotBlocks(editor: Editor | null) {
  // Loading a project or restoring a snapshot suppresses update, but still
  // dispatches a transaction. Selection-only changes keep the same document.
  const subscribe = useCallback((notify: () => void) => {
    editor?.on('transaction', notify);
    return () => { editor?.off('transaction', notify); };
  }, [editor]);
  const doc = useSyncExternalStore(subscribe, () => editor?.state.doc, () => undefined);
  const shots = useMemo(() => {
    const result: DocumentShot[] = [];
    doc?.descendants((node, pos) => {
      if (node.type.name !== 'shotBlock') return;
      result.push({
        node,
        pos,
        id: node.attrs.id || `shot-${pos}`,
        shotNumber: result.length + 1,
        status: node.attrs.pipelineStatus || 'suggested',
        description: node.textContent || node.attrs.description || '',
      });
    });
    return result;
  }, [doc]);

  return { doc, shots };
}
