<script lang="ts">
	import './layout.css';
	import favicon from '$lib/assets/favicon.svg';
	import { page } from '$app/state';
	import { afterNavigate, goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { onMount, tick } from 'svelte';
	import Icon from '$lib/components/Icon.svelte';
	import type { IconName } from '$lib/components/Icon.svelte';
	import IconButton from '$lib/components/IconButton.svelte';
	import ConfirmModal from '$lib/components/ConfirmModal.svelte';
	import { conversations } from '$lib/chat/conversations.svelte';
	import type { Conversation } from '$lib/api';

	let { children } = $props();

	const pages = [
		{ href: '/dashboard', label: 'Dashboard', icon: 'dashboard' },
		{ href: '/transactions', label: 'Transactions', icon: 'transactions' },
		{ href: '/tags', label: 'Tags', icon: 'tag' },
		{ href: '/budget', label: 'Budget', icon: 'budget' },
		{ href: '/ledger', label: 'Ledger', icon: 'ledger' },
		{ href: '/analytics', label: 'Analytics', icon: 'analytics' }
	] as const satisfies { href: string; label: string; icon: IconName }[];

	onMount(() => conversations.load());

	const isChatRoute = $derived(page.url.pathname === '/' || page.url.pathname.startsWith('/c/'));

	// ── Phones: the sidebar is a drawer behind the top bar's menu button ──
	let navOpen = $state(false);
	afterNavigate(() => (navOpen = false));

	const pageTitle = $derived.by(() => {
		if (!isChatRoute) return pages.find((p) => p.href === page.url.pathname)?.label ?? 'Watson';
		const chat = conversations.items.find((c) => c.id === conversations.activeId);
		return chat?.title ?? 'Watson';
	});

	function isActiveChat(id: string) {
		return isChatRoute && conversations.activeId === id;
	}

	// ── Rename ──
	let renamingId = $state<string | null>(null);
	let renameValue = $state('');
	let renameInput = $state<HTMLInputElement | null>(null);

	async function startRename(conversation: Conversation) {
		renamingId = conversation.id;
		renameValue = conversation.title ?? '';
		await tick();
		renameInput?.select();
	}

	async function commitRename() {
		const id = renamingId;
		const title = renameValue.trim();
		renamingId = null;
		if (!id || !title) return;
		const current = conversations.items.find((c) => c.id === id);
		if (current?.title === title) return;
		try {
			await conversations.rename(id, title);
		} catch (err) {
			alert(err instanceof Error ? err.message : 'Could not rename the chat');
		}
	}

	function onRenameKey(e: KeyboardEvent) {
		if (e.key === 'Enter') commitRename();
		else if (e.key === 'Escape') renamingId = null;
	}

	// ── Delete ──
	let deleteTarget = $state<Conversation | null>(null);
	let confirmOpen = $state(false);

	function askDelete(conversation: Conversation) {
		deleteTarget = conversation;
		confirmOpen = true;
	}

	async function confirmDelete() {
		if (!deleteTarget) return;
		const id = deleteTarget.id;
		await conversations.remove(id);
		if (conversations.activeId === id) await goto(resolve('/'));
	}
</script>

<svelte:head><link rel="icon" href={favicon} /></svelte:head>

<svelte:window onkeydown={(e) => e.key === 'Escape' && (navOpen = false)} />

<div class="flex h-dvh overflow-hidden">
	{#if navOpen}
		<button
			type="button"
			aria-label="Close menu"
			onclick={() => (navOpen = false)}
			class="fixed inset-0 z-30 bg-ink/30 md:hidden"
		></button>
	{/if}

	<!-- ── Sidebar: a drawer on phones ── -->
	<nav
		class={[
			'fixed inset-y-0 left-0 z-40 flex w-[280px] flex-col overflow-hidden border-r border-line bg-card pb-[env(safe-area-inset-bottom)] transition-transform duration-200',
			'md:static md:w-[248px] md:min-w-[248px] md:translate-x-0 md:transition-none',
			navOpen ? 'translate-x-0 shadow-xl' : '-translate-x-full'
		]}
	>
		<!-- Brand -->
		<div class="flex items-center gap-[10px] px-4 pt-5 pb-4">
			<div
				class="flex h-[30px] w-[30px] items-center justify-center rounded-[9px] bg-accent font-serif text-[15px] font-semibold text-white"
			>
				W
			</div>
			<div class="font-serif text-[15px] font-semibold tracking-[0.01em] text-ink">Watson</div>
		</div>

		<!-- New chat -->
		<div class="px-3">
			<a
				href={resolve('/')}
				class="flex items-center justify-center gap-2 rounded-lg bg-accent px-3 py-[9px] text-[13px] font-semibold text-white no-underline transition-opacity hover:opacity-90"
			>
				<Icon name="plus" size={15} />
				New chat
			</a>
		</div>

		<!-- Pages -->
		<div class="mt-3 border-b border-line px-2 pb-3">
			{#each pages as item (item.href)}
				{@const active = page.url.pathname === item.href}
				<a
					href={resolve(item.href)}
					class="flex items-center gap-[10px] rounded-lg px-3 py-[6px] text-[13px] no-underline transition-colors
						{active
						? 'bg-accent-soft font-semibold text-accent'
						: 'font-medium text-ink-2 hover:bg-cream-2 hover:text-ink'}"
				>
					<Icon name={item.icon} size={15} />
					{item.label}
				</a>
			{/each}
		</div>

		<!-- Chats -->
		<p
			class="px-[18px] pt-4 pb-1 font-mono text-[10px] font-semibold tracking-widest text-ink-3 uppercase"
		>
			Chats
		</p>
		<div class="flex-1 overflow-y-auto px-2 pb-3">
			{#if conversations.error}
				<p class="px-3 py-2 font-mono text-[11px] text-negative">{conversations.error}</p>
			{:else if conversations.loaded && conversations.items.length === 0}
				<p class="px-3 py-2 text-[12px] text-ink-3">No chats yet.</p>
			{/if}

			{#each conversations.items as conversation (conversation.id)}
				{@const active = isActiveChat(conversation.id)}
				<div
					class="group relative flex items-center rounded-lg transition-colors
						{active ? 'bg-accent-soft' : 'hover:bg-cream-2'}"
				>
					{#if renamingId === conversation.id}
						<input
							bind:this={renameInput}
							bind:value={renameValue}
							onkeydown={onRenameKey}
							onblur={commitRename}
							maxlength="120"
							aria-label="Chat title"
							class="w-full rounded-lg border-accent bg-card px-3 py-[6px] text-[13px] text-ink focus:ring-accent"
						/>
					{:else}
						<a
							href={resolve('/c/[id]', { id: conversation.id })}
							title={conversation.title ?? 'New chat'}
							class="min-w-0 flex-1 truncate px-3 py-[7px] text-[13px] no-underline
								{active ? 'font-semibold text-accent' : 'text-ink-2 group-hover:text-ink'}
								{conversation.title ? '' : 'italic'}"
						>
							{conversation.title ?? 'New chat'}
						</a>
						<!-- Same colour as the row, with a fade, so the title clips under the icons. -->
						<div
							class="absolute right-0 hidden items-center rounded-r-lg pr-1 group-focus-within:flex group-hover:flex
								{active ? '[@media(hover:none)]:flex' : ''}
								{active
								? 'bg-accent-soft shadow-[-12px_0_10px_var(--color-accent-soft)]'
								: 'bg-cream-2 shadow-[-12px_0_10px_var(--color-cream-2)]'}"
						>
							<IconButton
								icon="edit"
								label="Rename chat"
								size={13}
								onclick={() => startRename(conversation)}
							/>
							<IconButton
								icon="trash"
								label="Delete chat"
								tone="negative"
								size={13}
								onclick={() => askDelete(conversation)}
							/>
						</div>
					{/if}
				</div>
			{/each}
		</div>
	</nav>

	<div class="flex min-w-0 flex-1 flex-col">
		<!-- ── Top bar, phones only ── -->
		<header
			class="flex h-12 shrink-0 items-center gap-1 border-b border-line bg-card px-1 pt-[env(safe-area-inset-top)] md:hidden"
		>
			<button
				type="button"
				aria-label="Open menu"
				aria-expanded={navOpen}
				onclick={() => (navOpen = true)}
				class="flex h-10 w-10 cursor-pointer items-center justify-center rounded-lg text-ink-2 hover:bg-cream-2"
			>
				<Icon name="menu" size={18} />
			</button>
			<p class="min-w-0 flex-1 truncate text-center font-serif text-[15px] font-semibold text-ink">
				{pageTitle}
			</p>
			<a
				href={resolve('/')}
				aria-label="New chat"
				class="flex h-10 w-10 items-center justify-center rounded-lg text-accent hover:bg-accent-soft"
			>
				<Icon name="plus" size={18} />
			</a>
		</header>

		<!-- ── Main content ── -->
		<main class="min-h-0 w-full flex-1 overflow-x-hidden overflow-y-auto bg-cream">
			{@render children()}
		</main>
	</div>
</div>

<ConfirmModal
	bind:open={confirmOpen}
	title="Delete chat"
	message="Delete “{deleteTarget?.title ?? 'New chat'}”? The messages can't be recovered."
	confirmLabel="Delete"
	onconfirm={confirmDelete}
/>
