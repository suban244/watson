<script lang="ts">
	import { getToolName, type DynamicToolUIPart, type ToolUIPart } from 'ai';
	import Icon from '$lib/components/Icon.svelte';

	let { part }: { part: ToolUIPart | DynamicToolUIPart } = $props();

	let open = $state(false);

	const name = $derived(getToolName(part));
	const input = $derived(part.input as Record<string, unknown> | undefined);
	const running = $derived(part.state === 'input-streaming' || part.state === 'input-available');
	const failed = $derived(part.state === 'output-error');

	const label = $derived.by(() => {
		if (name === 'load_capability') {
			const id = typeof input?.id === 'string' ? input.id : null;
			return id ? `Opened ${id}` : 'Opening a toolbox';
		}
		if (name === 'run_code') return running ? 'Running code' : 'Ran code';
		if (name === 'search_tools') return 'Searched tools';
		const words = name.replace(/_/g, ' ');
		return words.charAt(0).toUpperCase() + words.slice(1);
	});

	function pretty(value: unknown): string {
		if (typeof value === 'string') return value;
		return JSON.stringify(value, null, 2);
	}

	const code = $derived(name === 'run_code' && typeof input?.code === 'string' ? input.code : null);
</script>

<div class="my-1">
	<button
		type="button"
		onclick={() => (open = !open)}
		aria-expanded={open}
		class="inline-flex cursor-pointer items-center gap-[6px] rounded-full border px-[10px] py-[3px] font-mono text-[11px] transition-colors
			{failed
			? 'border-negative/30 bg-negative-soft text-negative'
			: 'border-line bg-cream-2 text-ink-2 hover:text-ink'}"
	>
		{#if running}
			<span
				class="h-[9px] w-[9px] animate-spin rounded-full border-[1.5px] border-ink-3 border-t-transparent"
			></span>
		{:else if failed}
			<Icon name="alert" size={11} />
		{:else}
			<Icon name="check" size={11} />
		{/if}
		{label}
		<Icon name="chevronDown" size={11} class="transition-transform {open ? 'rotate-180' : ''}" />
	</button>

	{#if open}
		<div
			class="mt-[6px] space-y-2 rounded-lg border border-line bg-card p-3 font-mono text-[11px] text-ink-2"
		>
			<div>
				<p class="mb-1 font-semibold tracking-widest text-ink-3 uppercase">
					{code ? 'Code' : 'Input'}
				</p>
				<pre class="max-h-64 overflow-auto break-words whitespace-pre-wrap">{code ??
						pretty(part.input ?? {})}</pre>
			</div>
			{#if part.state === 'output-available'}
				<div>
					<p class="mb-1 font-semibold tracking-widest text-ink-3 uppercase">Output</p>
					<pre class="max-h-64 overflow-auto break-words whitespace-pre-wrap">{pretty(
							part.output
						)}</pre>
				</div>
			{:else if part.state === 'output-error'}
				<div>
					<p class="mb-1 font-semibold tracking-widest text-negative uppercase">Error</p>
					<pre
						class="max-h-64 overflow-auto break-words whitespace-pre-wrap text-negative">{part.errorText}</pre>
				</div>
			{/if}
		</div>
	{/if}
</div>
