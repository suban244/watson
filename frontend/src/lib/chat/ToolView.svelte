<script lang="ts">
	import { getToolName, type DynamicToolUIPart, type ToolUIPart } from 'ai';
	import { displays } from './components';
	import ToolChip from './ToolChip.svelte';

	/** A tool call, top-level or made inside `run_code`: its component if it has one, else a chip. */
	let { part }: { part: ToolUIPart | DynamicToolUIPart } = $props();

	const display = $derived(displays[getToolName(part)]);
</script>

{#if display && part.state === 'output-available'}
	<display.component output={part.output} />
{:else if display && (part.state === 'input-streaming' || part.state === 'input-available')}
	<div
		class="my-2 flex h-20 animate-pulse items-center justify-center rounded-xl border border-line bg-cream-2 font-mono text-[11px] text-ink-3"
	>
		{display.loading}…
	</div>
{:else}
	<ToolChip {part} />
{/if}
