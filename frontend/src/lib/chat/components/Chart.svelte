<script lang="ts">
	import type { Result, VisualizationSpec } from 'vega-embed';

	let { output }: { output: { spec: Record<string, unknown> } } = $props();

	let element = $state<HTMLDivElement | null>(null);
	let failed = $state<string | null>(null);

	// Theme tokens from layout.css. Vega draws in SVG, so it needs values, not classes.
	const INK = '#2c1f0e';
	const INK_2 = '#7a5e42';
	const LINE = '#e6d5be';
	const ACCENT = '#c4662a';
	// The dataviz skill's validated categorical order, for charts with several series.
	const SERIES = [
		'#257de0',
		'#f47230',
		'#00b894',
		'#f2a600',
		'#ee7fac',
		'#008a17',
		'#6a4ce2',
		'#ec4647'
	];

	const config = {
		background: 'transparent',
		font: 'DM Sans, sans-serif',
		view: { stroke: null },
		title: { color: INK, font: 'Lora, serif', fontSize: 14, anchor: 'start', offset: 12 },
		axis: {
			labelColor: INK_2,
			titleColor: INK_2,
			labelFont: 'DM Mono, monospace',
			labelFontSize: 10,
			titleFontWeight: 'normal',
			gridColor: LINE,
			gridOpacity: 0.6,
			domainColor: LINE,
			tickColor: LINE
		},
		legend: { labelColor: INK_2, titleColor: INK_2, orient: 'bottom' },
		range: { category: SERIES },
		mark: { color: ACCENT, tooltip: true },
		bar: { cornerRadiusEnd: 4 },
		line: { strokeWidth: 2 },
		point: { size: 64, filled: true }
	};

	/** The model's spec, fitted to the chat column and styled to match it. */
	function prepare(spec: Record<string, unknown>): VisualizationSpec {
		// A single view can stretch to the column; a concat or facet keeps its own sizes.
		const single = 'mark' in spec || 'layer' in spec;
		return {
			...spec,
			...(single && { width: 'container', autosize: { type: 'fit-x', contains: 'padding' } }),
			config: { ...config, ...(spec.config as object | undefined) }
		} as VisualizationSpec;
	}

	$effect(() => {
		const target = element;
		// A plain copy: Vega clones the spec, and a reactive proxy can't be cloned.
		const spec = prepare($state.snapshot(output.spec));
		if (!target) return;
		let result: Result | undefined;
		let cancelled = false;
		// Loaded on first use, so the chat doesn't carry Vega until a chart appears.
		import('vega-embed')
			.then(({ default: embed }) =>
				embed(target, spec, { actions: false, renderer: 'svg', mode: 'vega-lite' })
			)
			.then((embedded) => {
				if (cancelled) embedded.finalize();
				else result = embedded;
			})
			.catch((error: unknown) => {
				failed = error instanceof Error ? error.message : String(error);
			});
		return () => {
			cancelled = true;
			result?.finalize();
		};
	});
</script>

{#if failed}
	<p
		class="my-2 rounded-lg border border-negative/30 bg-negative-soft px-3 py-2 font-mono text-[11px] text-negative"
	>
		Couldn't draw this chart: {failed}
	</p>
{:else}
	<div class="my-2 rounded-xl border border-line bg-card p-3 sm:p-4">
		<div bind:this={element} class="w-full"></div>
	</div>
{/if}
