<script lang="ts">
	import { Chat } from '@ai-sdk/svelte';
	import { DefaultChatTransport, isToolUIPart, type UIMessage } from 'ai';
	import { replaceState } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { onDestroy, onMount, tick, untrack } from 'svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import { errorMessage, steerChat, stopChat } from '$lib/api';
	import Icon from '$lib/components/Icon.svelte';
	import { conversations } from './conversations.svelte';
	import { NESTED_CALL_PART, nestedCall, foldNestedCalls } from './components';
	import Markdown from './Markdown.svelte';
	import ToolView from './ToolView.svelte';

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
			} else if (part.type === STEER_PART && part.id) {
				delivered.add(part.id);
				queued = queued.filter((q) => q.id !== part.id);
			}
		}
	});

	const busy = $derived(chat.status === 'submitted' || chat.status === 'streaming');

	// ── Steering: messages sent while Watson is replying ──
	// The server queues them into the running reply and, when Watson reads one,
	// streams a data part with the same id at that point in the reply.
	const STEER_PART = 'data-enqueued-messages';
	type Queued = { key: number; id: string | null; text: string };
	let queued = $state<Queued[]>([]);
	let nextKey = 0;
	/** Ids already delivered, in case the stream gets there before the steer response. */
	const delivered = new SvelteSet<string>();
	/** Sent just as the run ended: goes out as a normal message once the chat is idle. */
	let afterRun: string[] = [];

	async function steer(text: string) {
		const key = nextKey++;
		queued.push({ key, id: null, text });
		const id = await steerChat(chatId, text).catch(() => null);
		if (id === null) afterRun.push(text);
		const current = queued.find((q) => q.key === key);
		if (id === null || delivered.has(id)) queued = queued.filter((q) => q.key !== key);
		else if (current) current.id = id;
		// The reply may have ended while this was in flight.
		if (!busy) settle();
	}

	/** Once a reply has ended, deal with what was sent into it but never read. */
	function settle() {
		// Stopped or failed before Watson read these: hand them back.
		if (queued.length) {
			input = [...queued.map((q) => q.text), input].filter(Boolean).join('\n\n');
			queued = [];
			tick().then(resize);
		}
		if (afterRun.length) {
			const text = afterRun.join('\n\n');
			afterRun = [];
			send(text);
		}
	}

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
		if (!trimmed) return;
		input = '';
		await tick();
		resize();
		stick = true;
		if (busy) return steer(trimmed);

		if (!started) {
			started = true;
			// Shallow routing: the URL changes without remounting this component,
			// so the stream that's about to start isn't interrupted.
			replaceState(resolve('/c/[id]', { id: chatId }), {});
		}
		conversations.touch(chatId);
		// Resolves when the reply has ended, however it ended.
		await chat.sendMessage({ text: trimmed });
		settle();
	}

	// On a touch keyboard Enter is the only way to start a new line, so there
	// it does that and the button sends.
	const touch = typeof window !== 'undefined' && window.matchMedia('(pointer: coarse)').matches;

	function onKeydown(e: KeyboardEvent) {
		if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && !touch) {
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
		// On a phone this would open the keyboard over the thread.
		if (!touch) textarea?.focus();
	});
	onDestroy(() => {
		observer?.disconnect();
		if (conversations.activeId === chatId) conversations.activeId = null;
	});

	function userText(message: UIMessage): string {
		return message.parts.map((p) => (p.type === 'text' ? p.text : '')).join('');
	}

	type Part = UIMessage['parts'][number];
	type Segment = { kind: 'assistant'; parts: Part[] } | { kind: 'user'; text: string };

	/** A reply split where Watson read a steering message, so the thread reads in order. */
	function segments(message: UIMessage): Segment[] {
		const parts = foldNestedCalls(message.parts);
		const out: Segment[] = [];
		for (const part of parts) {
			if (part.type === STEER_PART) {
				const { messages } = part.data as { messages: UIMessage[] };
				for (const m of messages) {
					if (m.role === 'user') out.push({ kind: 'user', text: userText(m) });
				}
				continue;
			}
			const last = out.at(-1);
			if (last?.kind === 'assistant') last.parts.push(part);
			else out.push({ kind: 'assistant', parts: [part] });
		}
		return out;
	}

	function hasContent(parts: Part[]): boolean {
		return parts.some(
			(p) => p.type === NESTED_CALL_PART || (p.type !== 'step-start' && !p.type.startsWith('data-'))
		);
	}

	/** A refused request's error is its raw body; show FastAPI's `detail` alone. */
	const errorText = $derived(errorMessage(chat.error?.message ?? ''));

	/** True while the reply has nothing new on screen yet, to show the typing dots. */
	const waiting = $derived.by(() => {
		if (chat.status === 'submitted') return true;
		if (chat.status !== 'streaming') return false;
		const last = chat.messages.at(-1);
		if (last?.role !== 'assistant') return true;
		const tail = segments(last).at(-1);
		return tail?.kind !== 'assistant' || !hasContent(tail.parts);
	});
</script>

{#snippet avatar()}
	<div
		class="mt-[2px] hidden h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-accent font-serif text-[13px] font-semibold text-white sm:flex"
	>
		W
	</div>
{/snippet}

{#snippet userBubble(text: string, pending = false)}
	<div class="flex flex-col items-end gap-1">
		<div
			class={[
				'max-w-[85%] rounded-2xl rounded-br-md bg-accent-soft px-4 py-[10px] text-[14px] whitespace-pre-wrap text-ink sm:max-w-[80%]',
				pending && 'opacity-60'
			]}
		>
			{text}
		</div>
		{#if pending}
			<p class="font-mono text-[10px] text-ink-3">Watson will read this next</p>
		{/if}
	</div>
{/snippet}

<div class="flex h-full flex-col">
	<div bind:this={scroller} onscroll={onScroll} class="flex-1 overflow-y-auto">
		<div bind:this={content} class="mx-auto w-full max-w-[760px] px-4 pt-5 pb-6 sm:px-6 sm:pt-8">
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
					<div class="mt-6 grid w-full max-w-[520px] grid-cols-1 gap-2 sm:grid-cols-2">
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
						{@render userBubble(userText(message))}
					{:else if message.role === 'assistant'}
						{#each segments(message) as segment, s (s)}
							{#if segment.kind === 'user'}
								{@render userBubble(segment.text)}
							{:else if hasContent(segment.parts)}
								<div class="flex gap-3">
									{@render avatar()}
									<div class="min-w-0 flex-1 text-[14px] text-ink">
										{#each segment.parts as part, i (i)}
											{#if part.type === 'text'}
												<Markdown text={part.text} />
											{:else if part.type === 'file' && part.mediaType.startsWith('image/')}
												<img
													src={part.url}
													alt={part.filename ?? 'Chart'}
													class="my-2 max-w-full rounded-lg border border-line bg-white"
												/>
											{:else if isToolUIPart(part)}
												<ToolView {part} />
											{:else if nestedCall(part)}
												<ToolView part={nestedCall(part)!} />
											{/if}
										{/each}
									</div>
								</div>
							{/if}
						{/each}
					{/if}
				{/each}

				{#if waiting}
					<div class="flex gap-3">
						{@render avatar()}
						<div class="flex items-center gap-1 pt-1" aria-label="Watson is thinking">
							<span class="typing-dot"></span><span class="typing-dot"></span><span
								class="typing-dot"
							></span>
						</div>
					</div>
				{/if}

				{#each queued as item (item.key)}
					{@render userBubble(item.text, true)}
				{/each}

				{#if chat.error}
					<div
						class="flex items-start gap-2 rounded-xl border border-negative/30 bg-negative-soft px-4 py-3 text-[13px] text-negative"
					>
						<Icon name="alert" size={15} class="mt-[2px]" />
						<div class="flex-1">
							<p class="font-semibold">Something went wrong</p>
							<p class="mt-[2px] font-mono text-[11px] break-words">{errorText}</p>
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
	<div
		class="border-t border-line bg-cream px-3 pt-2 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:px-6 sm:pt-3 sm:pb-5"
	>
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
				placeholder={busy ? 'Add to the reply…' : 'Message Watson…'}
				aria-label="Message Watson"
				class="max-h-[200px] min-w-0 flex-1 resize-none border-none bg-transparent px-2 py-[7px] text-[16px] text-ink placeholder:text-ink-3 focus:ring-0 sm:text-[14px]"
			></textarea>
			{#if !busy || input.trim()}
				<button
					type="submit"
					disabled={!input.trim()}
					title={busy ? 'Send to the reply' : 'Send'}
					aria-label={busy ? 'Send to the reply' : 'Send'}
					class="flex h-9 w-9 cursor-pointer items-center justify-center rounded-xl bg-accent text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
				>
					<Icon name="send" size={15} />
				</button>
			{/if}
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
			{/if}
		</form>
		<p
			class="mx-auto mt-2 hidden max-w-[760px] text-center font-mono text-[10px] text-ink-3 sm:block"
		>
			Enter to send · Shift+Enter for a new line
		</p>
	</div>
</div>
