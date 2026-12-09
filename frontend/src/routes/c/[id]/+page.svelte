<script lang="ts">
	import ChatView from '$lib/chat/ChatView.svelte';

	let { data } = $props();
</script>

<svelte:head><title>{data.conversation.title ?? 'New chat'} · Watson</title></svelte:head>

{#key data.conversation.id}
	<ChatView id={data.conversation.id} initialMessages={data.conversation.messages} persisted />
{/key}
