import {
	deleteConversation,
	listConversations,
	renameConversation,
	type Conversation
} from '$lib/api';

/** The sidebar's list of chats, shared with the chat page so a new chat, a
 * title arriving mid-stream or a rename shows up everywhere at once. */
class Conversations {
	items = $state<Conversation[]>([]);
	loaded = $state(false);
	error = $state<string | null>(null);
	/** The chat open in the thread. Tracked here rather than read off the URL,
	 * because a new chat's URL changes by shallow routing mid-stream. */
	activeId = $state<string | null>(null);

	async load() {
		try {
			this.items = await listConversations();
			this.error = null;
		} catch (err) {
			this.error = err instanceof Error ? err.message : 'Could not load chats';
		} finally {
			this.loaded = true;
		}
	}

	/** A message was just sent in `id`: move it to the top, adding it if new. */
	touch(id: string) {
		const now = new Date().toISOString();
		const existing = this.items.find((c) => c.id === id);
		const updated: Conversation = existing
			? { ...existing, updated_at: now }
			: { id, title: null, channel: 'web', created_at: now, updated_at: now };
		this.items = [updated, ...this.items.filter((c) => c.id !== id)];
	}

	setTitle(id: string, title: string) {
		const conversation = this.items.find((c) => c.id === id);
		if (conversation) conversation.title = title;
	}

	async rename(id: string, title: string) {
		const updated = await renameConversation(id, title);
		this.items = this.items.map((c) => (c.id === id ? updated : c));
	}

	async remove(id: string) {
		await deleteConversation(id);
		this.items = this.items.filter((c) => c.id !== id);
	}
}

export const conversations = new Conversations();

/** A v4 UUID for a new chat. `crypto.randomUUID` only exists in secure
 * contexts, so a plain-http LAN address falls back to `getRandomValues`. */
export function newChatId(): string {
	if (typeof crypto.randomUUID === 'function') return crypto.randomUUID();
	const bytes = crypto.getRandomValues(new Uint8Array(16));
	bytes[6] = (bytes[6] & 0x0f) | 0x40;
	bytes[8] = (bytes[8] & 0x3f) | 0x80;
	const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
	return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}
