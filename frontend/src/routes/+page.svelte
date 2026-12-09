<script lang="ts">
	import { afterNavigate } from '$app/navigation';
	import ChatView from '$lib/chat/ChatView.svelte';
	import { newChatId } from '$lib/chat/conversations.svelte';

	let chatId = $state(newChatId());

	// "New chat" while already on this route (e.g. after a chat's URL moved to
	// /c/{id} by shallow routing) doesn't remount the page, so start over here.
	afterNavigate(({ from }) => {
		if (from) chatId = newChatId();
	});
</script>

<svelte:head><title>Watson</title></svelte:head>

{#key chatId}
	<ChatView id={chatId} />
{/key}
