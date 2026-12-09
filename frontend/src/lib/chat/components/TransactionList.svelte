<script lang="ts">
	import type { Transaction } from '$lib/api';
	import { formatDateLabel, toLocalDateKey } from '$lib/utils/date';

	let {
		output
	}: {
		output: {
			title: string | null;
			transactions: Omit<Transaction, 'created_at' | 'updated_at' | 'meta'>[];
		};
	} = $props();

	function money(value: number): string {
		return value.toLocaleString('en-US', { maximumFractionDigits: 2 });
	}

	function words(value: string): string {
		return value.replace(/_/g, ' ');
	}

	const spent = $derived(
		output.transactions.reduce((sum, tx) => sum + (tx.is_expense ? tx.amount : 0), 0)
	);
</script>

<div class="my-2 overflow-hidden rounded-xl border border-line bg-card">
	{#if output.title}
		<p
			class="border-b border-line px-4 py-2 font-mono text-[10px] tracking-widest text-ink-3 uppercase"
		>
			{output.title}
		</p>
	{/if}
	<ul class="max-h-[420px] divide-y divide-line overflow-y-auto">
		{#each output.transactions as tx (tx.id)}
			<li class="flex items-center gap-3 px-4 py-[9px]">
				<div class="min-w-0 flex-1">
					<p class="truncate text-[13px] text-ink">{tx.title}</p>
					<p class="truncate font-mono text-[10px] text-ink-3">
						{formatDateLabel(toLocalDateKey(tx.date))}
						{#if tx.category}· {words(tx.category)}{/if}
						{#if tx.tags.length}· {tx.tags.map((t) => `#${t}`).join(' ')}{/if}
					</p>
				</div>
				<p class="shrink-0 font-mono text-[13px] {tx.is_expense ? 'text-ink' : 'text-positive'}">
					{tx.is_expense ? '−' : '+'}NPR {money(tx.amount)}
				</p>
			</li>
		{/each}
	</ul>
	{#if output.transactions.length > 1}
		<p class="border-t border-line px-4 py-2 font-mono text-[10px] text-ink-3">
			{output.transactions.length} transactions{#if spent}&nbsp;· NPR {money(spent)} spent{/if}
		</p>
	{/if}
</div>
