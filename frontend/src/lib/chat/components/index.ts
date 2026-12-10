import { isToolUIPart, type DynamicToolUIPart, type UIMessage } from 'ai';
import type { Component } from 'svelte';
import Chart from './Chart.svelte';
import StatCards from './StatCards.svelte';
import TransactionList from './TransactionList.svelte';

/** A tool whose result is drawn as a component instead of a chip. */
type Display = {
	// Each component types its own `output`; the tool name is what pairs them.
	// eslint-disable-next-line @typescript-eslint/no-explicit-any
	component: Component<{ output: any }>;
	/** Shown while the tool runs. */
	loading: string;
};

/** Tool name → component. To add one: write the tool, write the component, add it here. */
export const displays: Record<string, Display> = {
	show_stats: { component: StatCards, loading: 'Adding it up' },
	show_chart: { component: Chart, loading: 'Drawing the chart' },
	show_transactions: { component: TransactionList, loading: 'Fetching transactions' }
};

// ── Calls made inside `run_code` ──
// The server streams each one as a data part shaped like an AI SDK tool part,
// plus the `run_code` call it belongs to (see api/helpers/nested_calls.py).
export const NESTED_CALL_PART = 'data-nested-call';

type Part = UIMessage['parts'][number];
type NestedCall = Omit<DynamicToolUIPart, 'type'> & { parent: string };

export function nestedCall(part: Part): DynamicToolUIPart | null {
	if (part.type !== NESTED_CALL_PART) return null;
	return { type: 'dynamic-tool', ...(part.data as NestedCall) } as DynamicToolUIPart;
}

/**
 * Show a `run_code` as its nested calls, which say what it did, or, if it
 * failed, as its error alone: code mode keeps no record of a failed snippet's
 * calls, so they wouldn't survive a reload, and the retry shows them again.
 */
export function foldNestedCalls(parts: Part[]): Part[] {
	const failed = new Set<string>();
	const parents = new Set<string>();
	for (const p of parts) {
		if (isToolUIPart(p) && p.state === 'output-error') failed.add(p.toolCallId);
		if (p.type === NESTED_CALL_PART) parents.add((p.data as NestedCall).parent);
	}
	return parts.filter((p) =>
		p.type === NESTED_CALL_PART
			? !failed.has((p.data as NestedCall).parent)
			: !(isToolUIPart(p) && parents.has(p.toolCallId) && !failed.has(p.toolCallId))
	);
}
