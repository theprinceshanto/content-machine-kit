import { getCollection } from 'astro:content';
import site from './site.json';

const base = import.meta.env.BASE_URL.replace(/\/$/, '');

/** Prefix an internal path with the configured base. */
export const href = (path: string) => `${base}${path}`;

// Skip the lookup while there are no posts, so a new site builds without "empty collection" warnings.
const hasPosts = Object.keys(import.meta.glob('./content/writing/**/[!_]*.md')).length > 0;

export async function getPosts() {
  return hasPosts ? await getCollection('writing', (post) => !post.data.draft) : [];
}

export const seriesName = (key?: string) => (key ? ((site.series as Record<string, string>)[key] ?? key) : '');

export const formatDate = (d: Date) =>
  new Intl.DateTimeFormat(site.language, { dateStyle: 'long', timeZone: 'UTC' }).format(d);
