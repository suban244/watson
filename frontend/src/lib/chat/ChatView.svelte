<script lang="ts">
	import { Chat } from '@ai-sdk/svelte';
	import { DefaultChatTransport, isToolUIPart, type UIMessage } from 'ai';
	import { replaceState } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { onDestroy, onMount, tick, untrack } from 'svelte';
	import { stopChat } from '$lib/api';
	import Icon from '$lib/components/Icon.svelte';
	import { conversations } from './conversations.svelte';
	import Markdown from './Markdown.svelte';
	import ToolChip from './ToolChip.svelte';

	let {
		id,
		initialMessages = [],
		persisted = false
	}: {
		/** The conversation's UUID; a new chat makes one up before its first message. */
		id: string;
		initialMessages?: UIMessage[];
		/** Whether the server already has this conversation (its URL is /c/{id}). */
		persisted?: boolean;
	} = $props();

	// The parent keys this component on `id`, so the initial values are all it needs.
	const chatId = untrack(() => id);
	let started = $state(untrack(() => persisted));

	const chat = new Chat({
		id: chatId,
		messages: untrack(() => initialMessages),
		transport: new DefaultChatTransport({
			api: '/api/v1/chat/',
			// The server holds the history; only the newest message goes over the wire.
			prepareSendMessagesRequest: ({ id, messages, trigger }) => ({
				body: { id, trigger, messages: messages.slice(-1) }
			})
		}),
		onData: (part) => {
			if (part.type === 'data-conversation-title') {
				conversations.setTitle(chatId, (part.data as { title: string }).title);
			}
		}
	});

	const busy = $derived(chat.status === 'submitted' || chat.status === 'streaming');

	// ── Composer ──
	let input = $state('');
	let textarea = $state<HTMLTextAreaElement | null>(null);

	function resize() {
		if (!textarea) return;
		textarea.style.height = 'auto';
		textarea.style.height = `${Math.min(textarea.scrollHeight, 200)}px`;
	}

	async function send(text: string) {
		const trimmed = text.trim();
		if (!trimmed || busy) return;
		input = '';
		await tick();
		resize();

		if (!started) {
			started = true;
			// Shallow routing: the URL changes without remounting this component,
			// so the stream that's about to start isn't interrupted.
			replaceState(resolve('/c/[id]', { id: chatId }), {});
		}
		conversations.touch(chatId);
		stick = true;
		await chat.sendMessage({ text: trimmed });
	}

	function onKeydown(e: KeyboardEvent) {
		if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
			e.preventDefault();
			send(input);
		}
	}

	async function stop() {
		// A server-side stop keeps what was written so far; aborting the request
		// is the fallback when the server has no run to stop.
		const stopped = await stopChat(chatId).catch(() => false);
		if (!stopped) await chat.stop();
	}

	const suggestions = [
		'How much did I spend this month?',
		'Where is my money going this month?',
		'Who owes me money?',
		'What reminders do I have?'
	];

	// ── Scrolling: follow the stream unless the user has scrolled up ──
	let scroller = $state<HTMLDivElement | null>(null);
	let content = $state<HTMLDivElement | null>(null);
	let stick = true;
	/** Where auto-scroll last put the thread. Only the user moves above it. */
	let autoTop = 0;

	function onScroll() {
		if (!scroller) return;
		// The scroll event lands a frame after auto-scroll, by when the reply may
		// have grown again, so "not at the bottom" alone doesn't mean the user
		// scrolled away; moving up from where auto-scroll left it does.
		if (scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 80) stick = true;
		else if (scroller.scrollTop < autoTop - 4) stick = false;
	}

	let observer: ResizeObserver | undefined;
	onMount(() => {
		conversations.activeId = chatId;
		observer = new ResizeObserver(() => {
			if (!stick || !scroller) return;
			scroller.scrollTop = scroller.scrollHeight;
			autoTop = scroller.scrollTop;
		});
		if (content) observer.observe(content);
		textarea?.focus();
	});
	onDestroy(() => {
		observer?.disconnect();
		if (conversations.activeId === chatId) conversations.activeId = null;
	});

	function userText(message: UIMessage): string {
		return message.parts.map((p) => (p.type === 'text' ? p.text : '')).join('');
	}

	/** True while the reply has nothing on screen yet, to show the typing dots. */
	const waiting = $derived.by(() => {
		if (chat.status === 'submitted') return true;
		if (chat.status !== 'streaming') return false;
		const last = chat.messages.at(-1);
		return last?.role !== 'assistant' || !last.parts.some((p) => p.type !== 'step-start');
	});
</script>

<div class="flex h-full flex-col">
	<div bind:this={scroller} onscroll={onScroll} class="flex-1 overflow-y-auto">
		<div bind:this={content} class="mx-auto w-full max-w-[760px] px-6 pt-8 pb-6">
			{#if chat.messages.length === 0}
				<div class="flex min-h-[55vh] flex-col items-center justify-center text-center">
					<div
						class="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-accent font-serif text-lg font-semibold text-white"
					>
						W
					</div>
					<h1 class="font-serif text-[22px] font-semibold text-ink">What can I help with?</h1>
					<p class="mt-1 text-[13px] text-ink-3">
						Spending, budgets, the ledger, reminders, your boards.
					</p>
					<div class="mt-6 grid w-full max-w-[520px] grid-cols-2 gap-2">
						{#each suggestions as suggestion (suggestion)}
							<button
								type="button"
								onclick={() => send(suggestion)}
								class="cursor-pointer rounded-xl border border-line bg-card px-4 py-3 text-left text-[13px] text-ink-2 transition-colors hover:border-accent hover:text-ink"
							>
								{suggestion}
							</button>
						{/each}
					</div>
				</div>
			{/if}

			<div class="space-y-6">
				{#each chat.messages as message (message.id)}
					{#if message.role === 'user'}
						<div class="flex justify-end">
							<div
								class="max-w-[80%] rounded-2xl rounded-br-md bg-accent-soft px-4 py-[10px] text-[14px] whitespace-pre-wrap text-ink"
							>
								{userText(message)}
							</div>
						</div>
					{:else if message.role === 'assistant'}
						<div class="flex gap-3">
							<div
								class="mt-[2px] flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-accent font-serif text-[13px] font-semibold text-white"
							>
								W
							</div>
							<div class="min-w-0 flex-1 text-[14px] text-ink">
								{#each message.parts as part, i (i)}
									{#if part.type === 'text'}
										<Markdown text={part.text} />
									{:else if part.type === 'file' && part.mediaType.startsWith('image/')}
										<img
											src={part.url}
											alt={part.filename ?? 'Chart'}
											class="my-2 max-w-full rounded-lg border border-line bg-white"
										/>
									{:else if isToolUIPart(part)}
										<ToolChip {part} />
									{/if}
								{/each}
							</div>
						</div>
					{/if}
				{/each}

				{#if waiting}
					<div class="flex gap-3">
						<div
							class="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-accent font-serif text-[13px] font-semibold text-white"
						>
							W
						</div>
						<div class="flex items-center gap-1 pt-1" aria-label="Watson is thinking">
							<span class="typing-dot"></span><span class="typing-dot"></span><span
								class="typing-dot"
							></span>
						</div>
					</div>
				{/if}

				{#if chat.error}
					<div
						class="flex items-start gap-2 rounded-xl border border-negative/30 bg-negative-soft px-4 py-3 text-[13px] text-negative"
					>
						<Icon name="alert" size={15} class="mt-[2px]" />
						<div class="flex-1">
							<p class="font-semibold">Something went wrong</p>
							<p class="mt-[2px] font-mono text-[11px] break-words">{chat.error.message}</p>
						</div>
						<button
							type="button"
							onclick={() => chat.clearError()}
							class="cursor-pointer text-[12px] font-semibold underline">Dismiss</button
						>
					</div>
				{/if}
			</div>
		</div>
	</div>

	<!-- ── Composer ── -->
	<div class="border-t border-line bg-cream px-6 pt-3 pb-5">
		<form
			class="mx-auto flex w-full max-w-[760px] items-end gap-2 rounded-2xl border border-line bg-card p-2 shadow-sm focus-within:border-accent"
			onsubmit={(e) => {
				e.preventDefault();
				send(input);
			}}
		>
			<textarea
				bind:this={textarea}
				bind:value={input}
				oninput={resize}
				onkeydown={onKeydown}
				rows="1"
				placeholder="Message Watson…"
				aria-label="Message Watson"
				class="max-h-[200px] flex-1 resize-none border-none bg-transparent px-2 py-[7px] text-[14px] text-ink placeholder:text-ink-3 focus:ring-0"
			></textarea>
			{#if busy}
				<button
					type="button"
					onclick={stop}
					title="Stop"
					aria-label="Stop"
					class="flex h-9 w-9 cursor-pointer items-center justify-center rounded-xl bg-ink text-white transition-opacity hover:opacity-90"
				>
					<Icon name="stop" size={14} />
				</button>
			{:else}
				<button
					type="submit"
					disabled={!input.trim()}
					title="Send"
					aria-label="Send"
					class="flex h-9 w-9 cursor-pointer items-center justify-center rounded-xl bg-accent text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
				>
					<Icon name="send" size={15} />
				</button>
			{/if}
		</form>
		<p class="mx-auto mt-2 max-w-[760px] text-center font-mono text-[10px] text-ink-3">
			Enter to send · Shift+Enter for a new line
		</p>
	</div>
</div>
