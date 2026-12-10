<script lang="ts">
	type StatCard = { label: string; value: string; detail: string | null };

	let { output }: { output: { cards: StatCard[] } } = $props();
</script>

<div class="my-2 grid grid-cols-[repeat(auto-fit,minmax(150px,1fr))] gap-2">
	{#each output.cards as card, i (i)}
		<div class="rounded-xl border border-line bg-card px-4 py-3">
			<p class="font-mono text-[10px] tracking-widest text-ink-3 uppercase">{card.label}</p>
			<p class="mt-1 font-serif text-[20px] leading-tight font-semibold text-ink">{card.value}</p>
			{#if card.detail}
				<p class="mt-1 text-[12px] text-ink-2">{card.detail}</p>
			{/if}
		</div>
	{/each}
</div>
