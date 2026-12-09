<script lang="ts" module>
	import DOMPurify from 'dompurify';
	import { marked } from 'marked';

	// Model output is untrusted: everything goes through DOMPurify before
	// `{@html}`, and links open in a new tab without handing over `opener`.
	DOMPurify.addHook('afterSanitizeAttributes', (node) => {
		if (node.tagName === 'A') {
			node.setAttribute('target', '_blank');
			node.setAttribute('rel', 'noopener noreferrer');
		}
	});

	function render(text: string): string {
		const html = marked.parse(text, { gfm: true, breaks: true, async: false });
		return DOMPurify.sanitize(html);
	}
</script>

<script lang="ts">
	let { text }: { text: string } = $props();

	const html = $derived(render(text));
</script>

<!-- eslint-disable-next-line svelte/no-at-html-tags -- sanitized by DOMPurify above -->
<div class="chat-markdown">{@html html}</div>
