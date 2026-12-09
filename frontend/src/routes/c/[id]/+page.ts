import { error } from '@sveltejs/kit';
import type { UIMessage } from 'ai';
import { getConversation } from '$lib/api';
import type { PageLoad } from './$types';

export const load: PageLoad = async ({ params }) => {
	try {
		return { conversation: await getConversation<UIMessage>(params.id) };
	} catch (err) {
		error(404, err instanceof Error ? err.message : 'Chat not found');
	}
};
