'use client';

import { useState, useMemo, useCallback } from 'react';
import { useTranslations } from 'next-intl';
import { motion, AnimatePresence } from 'framer-motion';
import { GripVertical, Film, Clock, CheckCircle2 } from 'lucide-react';
import type { Editor } from '@tiptap/react';
import { closeHistory } from '@tiptap/pm/history';
import type { PipelineStatus } from '../extensions/ShotBlock';
import { useShotBlocks } from '../hooks/useShotBlocks';

export interface StoryboardViewProps {
  editor: Editor | null;
  onShotClick: (shotId: string) => void;
}

function formatDuration(seconds: number): string {
  if (seconds < 60) return `${seconds}s`;
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return s > 0 ? `${m}m${s}s` : `${m}m`;
}

const STATUS_LABELS = {
  suggested: 'views.statusDraft',
  reviewing: 'panels.shotStatusReviewing',
  confirmed: 'views.statusConfirmed',
  queued: 'panels.shotStatusQueued',
  generating: 'panels.shotStatusGenerating',
  done: 'views.statusRendered',
  failed: 'panels.shotStatusFailed',
} as const satisfies Record<PipelineStatus, string>;

const STATUS_COLORS: Partial<Record<PipelineStatus, string>> = {
  confirmed: 'bg-blue-900/60 text-blue-300',
  done: 'bg-emerald-900/60 text-emerald-300',
};

export default function StoryboardView({ editor, onShotClick }: StoryboardViewProps) {
  const t = useTranslations('scriptEditor');
  const { doc, shots } = useShotBlocks(editor);
  const [drag, setDrag] = useState<{ index: number; doc: typeof doc } | null>(null);
  const draggedIndex = drag && drag.doc === doc ? drag.index : null;
  const [dragOverIndex, setDragOverIndex] = useState<number | null>(null);

  // Statistics
  const stats = useMemo(() => {
    const totalShots = shots.length;
    const totalDuration = shots.reduce((sum, s) => sum + (s.node.attrs.duration ?? 3), 0);
    const completedShots = shots.filter((s) => s.status === 'done').length;
    return { totalShots, totalDuration, completedShots };
  }, [shots]);

  // Drag handlers (HTML5 DnD)
  const handleDragStart = useCallback((index: number) => {
    if (editor?.isEditable) setDrag({ index, doc });
  }, [doc, editor]);

  const handleDragOver = useCallback(
    (e: React.DragEvent, index: number) => {
      e.preventDefault();
      if (draggedIndex !== null && draggedIndex !== index) {
        setDragOverIndex(index);
      }
    },
    [draggedIndex]
  );

  const handleDragEnd = useCallback(() => {
    setDrag(null);
    setDragOverIndex(null);
  }, []);

  const handleDrop = useCallback(
    (index: number) => {
      handleDragEnd();
      if (!editor || editor.isDestroyed || !editor.isEditable || editor.state.doc !== doc ||
          draggedIndex === null || draggedIndex === index) return;

      // Move complete shot nodes between existing slots. Replacing backwards
      // keeps positions valid across unequal lengths and nested sections.
      const reordered = [...shots];
      const [moved] = reordered.splice(draggedIndex, 1);
      reordered.splice(index, 0, moved);
      const tr = closeHistory(editor.state.tr);
      for (let i = Math.max(index, draggedIndex); i >= Math.min(index, draggedIndex); i--) {
        const { node, pos } = shots[i];
        const next = reordered[i].node;
        tr.replaceWith(pos, pos + node.nodeSize, next.type.create(
          { ...next.attrs, shotNumber: i + 1 }, next.content, next.marks
        ));
      }
      editor.view.dispatch(tr);
    },
    [doc, draggedIndex, editor, handleDragEnd, shots]
  );

  if (shots.length === 0) {
    return (
      <div className="flex h-full flex-col items-center justify-center text-zinc-500">
        <Film size={48} className="mb-4 opacity-30" />
        <p className="text-sm">{t('views.storyboardEmpty')}</p>
        <p className="mt-1 text-xs text-zinc-600">{t('views.storyboardEmptyHint')}</p>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col overflow-hidden">
      {/* Grid content */}
      <div className="flex-1 overflow-y-auto p-6">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <AnimatePresence mode="popLayout">
            {shots.map((shot, index) => (
              <motion.div
                key={shot.id}
                layout
                initial={{ opacity: 0, scale: 0.9 }}
                animate={{
                  opacity: 1,
                  scale: 1,
                  y: dragOverIndex === index ? -4 : 0,
                }}
                exit={{ opacity: 0, scale: 0.9 }}
                transition={{ duration: 0.2 }}
                draggable
                onDragStart={() => handleDragStart(index)}
                onDragOver={(e) => handleDragOver(e, index)}
                onDrop={(e) => { e.preventDefault(); handleDrop(index); }}
                onDragEnd={handleDragEnd}
                onClick={() => onShotClick(shot.id)}
                className={`group cursor-pointer rounded-lg border transition-all ${
                  draggedIndex === index
                    ? 'border-[var(--color-primary)] opacity-50'
                    : dragOverIndex === index
                    ? 'border-[var(--color-primary)]/50 bg-white/5'
                    : 'border-white/10 hover:border-white/20 hover:bg-white/[0.03]'
                } bg-zinc-900/60`}
              >
                {/* Thumbnail placeholder */}
                <div className="relative aspect-video w-full rounded-t-lg bg-zinc-800/80">
                  {shot.node.attrs.thumbnailUrl ? (
                    <img
                      src={shot.node.attrs.thumbnailUrl}
                      alt={`Shot ${shot.shotNumber}`}
                      className="h-full w-full rounded-t-lg object-cover"
                    />
                  ) : (
                    <div className="flex h-full items-center justify-center text-zinc-600">
                      <Film size={24} />
                    </div>
                  )}
                  {/* Shot number badge */}
                  <div className="absolute left-2 top-2 rounded bg-black/70 px-1.5 py-0.5 text-[10px] font-bold text-zinc-200 backdrop-blur-sm">
                    #{shot.shotNumber}
                  </div>
                  {/* Drag handle */}
                  <div className="absolute right-2 top-2 rounded bg-black/50 p-0.5 opacity-0 backdrop-blur-sm transition-opacity group-hover:opacity-100">
                    <GripVertical size={14} className="text-zinc-400" />
                  </div>
                </div>

                {/* Card body */}
                <div className="px-3 py-2.5">
                  <p className="line-clamp-2 text-xs text-zinc-300">
                    {shot.description || t('views.noDescription')}
                  </p>
                  <div className="mt-2 flex items-center gap-2">
                    <span
                      className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${STATUS_COLORS[shot.status] ?? 'bg-zinc-700 text-zinc-300'}`}
                    >
                      {t(STATUS_LABELS[shot.status] ?? 'views.statusDraft')}
                    </span>
                    <span className="flex items-center gap-0.5 text-[10px] text-zinc-500">
                      <Clock size={10} />
                      {formatDuration(shot.node.attrs.duration ?? 3)}
                    </span>
                  </div>
                </div>
              </motion.div>
            ))}
          </AnimatePresence>
        </div>
      </div>

      {/* Bottom stats bar */}
      <div className="flex shrink-0 items-center gap-4 border-t border-white/10 bg-zinc-900/80 px-6 py-2.5 text-xs text-zinc-400">
        <span className="flex items-center gap-1">
          <Film size={12} />
          {t('views.totalShots', { count: stats.totalShots })}
        </span>
        <span className="text-white/20">|</span>
        <span className="flex items-center gap-1">
          <Clock size={12} />
          {t('views.totalDuration', { time: formatDuration(stats.totalDuration) })}
        </span>
        <span className="text-white/20">|</span>
        <span className="flex items-center gap-1">
          <CheckCircle2 size={12} />
          {t('views.completedShots', { count: stats.completedShots })}
        </span>
      </div>
    </div>
  );
}
