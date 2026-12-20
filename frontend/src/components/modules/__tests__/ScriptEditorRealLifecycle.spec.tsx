import { useEffect } from 'react';
import { EditorContent, type Editor, type JSONContent } from '@tiptap/react';
import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import axios, { type AxiosAdapter } from 'axios';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { renderWithIntl } from '../../series/__tests__/test-utils';
import { useEditorSetup } from '../ScriptEditor/hooks/useEditorSetup';
import ShotPanel from '../ScriptEditor/panels/ShotPanel';
import StoryboardView from '../ScriptEditor/views/StoryboardView';
import { useAutoSave } from '../ScriptEditor/hooks/useAutoSave';
import { useEditorStore } from '@/store/editorStore';
import { activateRuntimeEnvironment, clearRuntimeEnvironment } from '@/lib/runtimeEnvironment';

function doc(text: string) {
    return { type: 'doc', content: [{ type: 'action', content: [{ type: 'text', text }] }] };
}
function envelope(projectId: string, revision: number, content: string | Record<string, unknown>) {
    return { project_id: projectId, revision, updated_at: '2026-10-15T00:00:00Z', content: typeof content === 'string' ? doc(content) : content };
}
function deferred<T>() {
    let resolve!: (value: T) => void;
    const promise = new Promise<T>(r => { resolve = r; });
    return { promise, resolve };
}
let activeEditor: Editor | null;
let adapterBefore: typeof axios.defaults.adapter;
let load: ReturnType<typeof deferred<ReturnType<typeof envelope>>>;
let writes: Array<{ url: string | undefined; body: Record<string, unknown> }>;
let heldSave: ReturnType<typeof deferred<ReturnType<typeof envelope>>> | undefined;
let saveFromEditor: ReturnType<typeof useAutoSave>['save'];

function Harness({ id }: { id: string }) {
    const { editor } = useEditorSetup();
    const state = useAutoSave(editor, id);
    const dirty = useEditorStore(s => s.isDirty);
    useEffect(() => { activeEditor = editor; }, [editor]);
    useEffect(() => { saveFromEditor = state.save; }, [state.save]);
    return <>
        <EditorContent editor={editor} />
        <output data-testid="load">{state.loadStatus}</output>
        <output data-testid="dirty">{String(dirty)}</output>
        <output data-testid="error">{state.errorKey}</output>
        <output data-testid="revision">{state.documentRevision}</output>
        <button onClick={() => void state.save()}>Save</button>
        <button onClick={() => void state.save(false, { force: false })}>Autosave</button>
    </>;
}

beforeEach(() => {
    activeEditor = null; writes = []; load = deferred(); heldSave = undefined;
    useEditorStore.getState().reset();
    adapterBefore = axios.defaults.adapter;
    const adapter: AxiosAdapter = async config => {
        let data;
        if (config.method === 'get') data = await load.promise;
        else if (config.method === 'post' && config.url?.endsWith('/document')) {
            const body = JSON.parse(config.data);
            writes.push({ url: config.url, body });
            data = heldSave ? await heldSave.promise : { ...envelope('real-edit', 4, ''), content: body.content };
        } else throw new Error(`Unexpected method ${config.method}`);
        return { data, status: 200, statusText: 'OK', headers: {}, config };
    };
    axios.defaults.adapter = adapter;
});

describe('real editor draft ownership across destroyed and recreated editors', () => {
    const A = '11111111-1111-4111-8111-111111111111';
    const B = '22222222-2222-4222-8222-222222222222';
    async function open(id: string, text: string, revision = 3) {
        load = deferred();
        const view = renderWithIntl(<Harness id={id} />);
        await waitFor(() => expect(screen.getByTestId('load')).toHaveTextContent('loading'));
        await act(async () => { load.resolve(envelope(id, revision, text)); });
        return view;
    }
    it.each(['same-project', 'other-project', 'other-environment'] as const)('preserves A without lending its dirty flag to %s', async scenario => {
        const id = `remount-${scenario}`;
        const first = await open(id, 'A remote');
        expect(screen.getByTestId('load')).toHaveTextContent('ready');
        act(() => { activeEditor!.commands.setContent(doc('A unsaved real content')); });
        // The gate clears identity before unmounting its old children.
        if (scenario === 'other-environment') clearRuntimeEnvironment();
        first.unmount();
        if (scenario === 'other-environment') activateRuntimeEnvironment({ schema_version: 1, storage_id: B });
        const nextId = scenario === 'other-project' ? id + '-B' : id;
        const second = await open(nextId, scenario === 'same-project' ? 'A remote' : 'B remote', scenario === 'same-project' ? 3 : 7);
        if (scenario !== 'same-project') {
            expect(screen.getByTestId('load')).toHaveTextContent('ready');
            expect(screen.getByTestId('dirty')).toHaveTextContent('false');
            expect(activeEditor!.getText()).toBe('B remote');
            act(() => { activeEditor!.commands.setContent(doc('B separate draft')); });
            second.unmount();
            if (scenario === 'other-environment') activateRuntimeEnvironment({ schema_version: 1, storage_id: A });
            await open(id, 'A remote');
        }
        expect(screen.getByTestId('load')).toHaveTextContent('recovered-draft');
        expect(screen.getByTestId('dirty')).toHaveTextContent('true');
        expect(activeEditor!.getText()).toBe('A unsaved real content');
        expect(screen.getByTestId('revision')).toHaveTextContent('3');
        expect(writes).toEqual([]);
    });

    it('keeps a recovered draft at its old revision when the remote changed while closed', async () => {
        const id = 'remount-revision';
        const first = await open(id, 'Remote before close');
        act(() => { activeEditor!.commands.setContent(doc('Preserved older revision draft')); });
        first.unmount();
        await open(id, 'Newer remote must not be overwritten', 4);
        expect(activeEditor!.getText()).toBe('Preserved older revision draft');
        expect(screen.getByTestId('revision')).toHaveTextContent('3');
        expect(screen.getByTestId('error')).toHaveTextContent('saveConflict');
        fireEvent.click(screen.getByRole('button', { name: 'Autosave' }));
        await act(async () => {});
        expect(writes).toEqual([]);
    });

    it('does not let an old save acknowledgement clear a remounted A draft after visiting B', async () => {
        const id = 'remount-late-save';
        const first = await open(id, 'A saved');
        act(() => { activeEditor!.commands.setContent(doc('A pending save')); });
        heldSave = deferred();
        fireEvent.click(screen.getByRole('button', { name: 'Save' }));
        await waitFor(() => expect(writes).toHaveLength(1));
        clearRuntimeEnvironment(); first.unmount();
        activateRuntimeEnvironment({ schema_version: 1, storage_id: B });
        const second = await open(id, 'B saved', 7);
        expect(activeEditor!.getText()).toBe('B saved');
        second.unmount();
        activateRuntimeEnvironment({ schema_version: 1, storage_id: A });
        await open(id, 'A saved');
        await act(async () => { heldSave!.resolve(envelope(id, 4, 'A pending save')); });
        expect(activeEditor!.getText()).toBe('A pending save');
        expect(screen.getByTestId('dirty')).toHaveTextContent('true');
        expect(screen.getByTestId('revision')).toHaveTextContent('3');
        expect(writes).toHaveLength(1);
    });

    it.each(['cleared', 'replaced'] as const)('does not dispatch an old editor save after runtime identity is %s', async transition => {
        const id = `remount-stale-save-${transition}`;
        await open(id, 'A saved');
        act(() => { activeEditor!.commands.setContent(doc('A draft must remain local')); });
        if (transition === 'cleared') clearRuntimeEnvironment();
        else activateRuntimeEnvironment({ schema_version: 1, storage_id: B });
        await act(async () => { await expect(saveFromEditor(false, { force: false })).resolves.toBeUndefined(); });
        expect(writes).toEqual([]);
        expect(activeEditor!.getText()).toBe('A draft must remain local');
        expect(screen.getByTestId('dirty')).toHaveTextContent('true');
    });
});
afterEach(() => { axios.defaults.adapter = adapterBefore; });

describe('real Tiptap lifecycle with production editor setup and persistence', () => {
    it('loads an untouched remote document without inventing a local edit', async () => {
        renderWithIntl(<Harness id="real-clean" />);
        await waitFor(() => expect(screen.getByTestId('load')).toHaveTextContent('loading'));
        expect(activeEditor?.isEditable).toBe(false);
        expect(screen.getByTestId('dirty')).toHaveTextContent('false');
        await act(async () => { load.resolve(envelope('real-clean', 3, 'Remote saved document')); });
        await waitFor(() => expect(screen.getByTestId('load')).toHaveTextContent('ready'));
        expect(activeEditor?.getText()).toBe('Remote saved document');
        expect(activeEditor?.isEditable).toBe(true);
        expect(screen.getByTestId('dirty')).toHaveTextContent('false');
        expect(screen.getByTestId('error')).toBeEmptyDOMElement();
        expect(writes).toEqual([]);
    });

    it('still marks an actual document edit dirty and clears it only after save acknowledgement', async () => {
        renderWithIntl(<Harness id="real-edit" />);
        await waitFor(() => expect(activeEditor).not.toBeNull());
        await act(async () => { load.resolve(envelope('real-edit', 3, 'Saved text')); });
        await waitFor(() => expect(screen.getByTestId('load')).toHaveTextContent('ready'));
        act(() => { activeEditor!.commands.setContent(doc('Actual edited text')); });
        expect(screen.getByTestId('dirty')).toHaveTextContent('true');
        fireEvent.click(screen.getByRole('button', { name: 'Save' }));
        await waitFor(() => expect(screen.getByTestId('dirty')).toHaveTextContent('false'));
        expect(writes).toHaveLength(1);
        expect(writes[0].body).toMatchObject({ expected_revision: 3, content: doc('Actual edited text') });
    });

    it('retains a real late edit instead of replacing it with an arriving remote document', async () => {
        renderWithIntl(<Harness id="real-late" />);
        await waitFor(() => expect(screen.getByTestId('load')).toHaveTextContent('loading'));
        // A programmatic edit is still a content mutation even while readonly.
        act(() => { activeEditor!.commands.setContent(doc('Local draft during read')); });
        await act(async () => { load.resolve(envelope('real-late', 3, 'Remote must not overwrite')); });
        await waitFor(() => expect(screen.getByTestId('load')).toHaveTextContent('blocked-dirty'));
        expect(activeEditor?.getText()).toBe('Local draft during read');
        expect(screen.getByTestId('dirty')).toHaveTextContent('true');
        expect(screen.getByTestId('error')).toHaveTextContent('dirtyRemote');
        expect(writes).toEqual([]);
    });
});

describe('storyboard edits in the structured document', () => {
    const shot = (id: string, shotNumber: number) => ({
        type: 'shotBlock',
        attrs: { id, shotNumber, duration: shotNumber + 1, pipelineStatus: 'confirmed', characters: [id] },
        content: [{ type: 'text', text: id, marks: [{ type: 'bold' }] }],
    });
    const script = {
        type: 'doc',
        content: [
            shot('A', 1),
            { type: 'action', content: [{ type: 'text', text: 'Cut away' }] },
            { type: 'section', attrs: { title: 'Room' }, content: [shot('Long B', 2), shot('C', 3)] },
        ],
    };

    function storyboard() {
        const view = renderWithIntl(<StoryboardView editor={activeEditor} onShotClick={() => {}} />);
        const cards = () => Array.from(view.container.querySelectorAll('[draggable="true"]'));
        const order = () => cards().map(card => card.querySelector('p')?.textContent);
        return { ...view, cards, order };
    }

    it('adds distinct editable shot blocks without deleting selected script text', async () => {
        renderWithIntl(<Harness id="real-add-shot" />);
        await waitFor(() => expect(activeEditor).not.toBeNull());
        await act(async () => { load.resolve(envelope('real-add-shot', 3, 'Preserve this action')); });
        const editor = activeEditor!;
        const panel = renderWithIntl(<ShotPanel editor={editor} />);
        const grid = storyboard();
        act(() => { editor.commands.setTextSelection({ from: 1, to: 9 }); });
        for (const text of ['Detail', 'Wide']) {
            fireEvent.click(screen.getByRole('button', { name: '添加镜头' }));
            expect(editor.state.selection.$from.parent.type.name).toBe('shotBlock');
            act(() => { editor.commands.insertContent(text); });
        }
        expect(panel.container).toHaveTextContent('镜头 (2)');
        expect(grid.order()).toEqual(['Detail', 'Wide']);
        const [action, first, second] = editor.getJSON().content!;
        expect(action.content).toEqual([{ type: 'text', text: 'Preserve this action' }]);
        expect(first.attrs?.id).toBeTruthy();
        expect(second.attrs?.id).toBeTruthy();
        expect(first.attrs?.id).not.toBe(second.attrs?.id);
        fireEvent.dragStart(grid.cards()[1]);
        fireEvent.drop(grid.cards()[0]);
        expect(grid.order()).toEqual(['Wide', 'Detail']);
        expect(panel.container.textContent).toMatch(/#1Wide.*#2Detail/);
        expect(editor.getJSON().content?.[1].attrs?.id).toBe(second.attrs?.id);
    });

    it('moves complete shots in one undoable edit, autosaves and reopens the same nested document', async () => {
        const first = renderWithIntl(<Harness id="real-edit" />);
        await waitFor(() => expect(activeEditor).not.toBeNull());
        await act(async () => { load.resolve(envelope('real-edit', 3, script)); });
        const original: JSONContent = activeEditor!.getJSON();
        const [a, action, section, ...tail] = original.content!;
        const [b, c] = section.content!;
        const grid = storyboard();
        expect(grid.order()).toEqual(['A', 'Long B', 'C']);
        expect(screen.getAllByText('已确认')).toHaveLength(3);
        fireEvent.dragStart(grid.cards()[0]);
        fireEvent.dragOver(grid.cards()[2]);
        fireEvent.drop(grid.cards()[2]);
        expect(grid.order()).toEqual(['Long B', 'C', 'A']);
        expect(screen.getByTestId('dirty')).toHaveTextContent('true');
        const moved = activeEditor!.getJSON();
        expect(moved.content).toEqual([
            { ...b, attrs: { ...b.attrs, shotNumber: 1 } }, action,
            { ...section, content: [
                { ...c, attrs: { ...c.attrs, shotNumber: 2 } },
                { ...a, attrs: { ...a.attrs, shotNumber: 3 } },
            ] }, ...tail,
        ]);
        act(() => { activeEditor!.commands.undo(); });
        expect(activeEditor!.getJSON()).toEqual(original);
        act(() => { activeEditor!.commands.redo(); });
        expect(grid.order()).toEqual(['Long B', 'C', 'A']);

        fireEvent.click(screen.getByRole('button', { name: 'Autosave' }));
        await waitFor(() => expect(screen.getByTestId('dirty')).toHaveTextContent('false'));
        expect(writes).toHaveLength(1);
        expect(writes[0].body).toMatchObject({ expected_revision: 3, content: moved });
        grid.unmount();
        first.unmount();

        load = deferred();
        renderWithIntl(<Harness id="real-edit" />);
        await waitFor(() => expect(screen.getByTestId('load')).toHaveTextContent('loading'));
        const reopened = storyboard();
        await act(async () => { load.resolve(envelope('real-edit', 4, writes[0].body.content as typeof moved)); });
        expect(reopened.order()).toEqual(['Long B', 'C', 'A']);
        expect(activeEditor!.getJSON()).toEqual(moved);
        expect(screen.getByTestId('dirty')).toHaveTextContent('false');
    });

    it('abandons an in-flight reorder on document replacement or a read-only editor', async () => {
        renderWithIntl(<Harness id="real-readonly" />);
        await waitFor(() => expect(activeEditor).not.toBeNull());
        await act(async () => { load.resolve(envelope('real-readonly', 3, script)); });
        const grid = storyboard();
        fireEvent.dragStart(grid.cards()[2]);
        act(() => { activeEditor!.commands.setContent({
            type: 'doc', content: [shot('A', 1), { ...shot('Long B', 2), content: [{ type: 'text', text: 'B' }] }, shot('C', 3)],
        }, { emitUpdate: false }); });
        fireEvent.drop(grid.cards()[0]);
        expect(grid.order()).toEqual(['A', 'B', 'C']);
        fireEvent.dragStart(grid.cards()[2]);
        act(() => { activeEditor!.setEditable(false, false); });
        fireEvent.drop(grid.cards()[0]);
        expect(grid.order()).toEqual(['A', 'B', 'C']);
        expect(screen.getByTestId('dirty')).toHaveTextContent('false');
    });
});
