import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';
import { z } from 'astro/zod';

// This is the shape of the files `pipeline/content.py` writes. Files starting with "_" are never published.
const writing = defineCollection({
  loader: glob({ pattern: '**/[^_]*.md', base: './src/content/writing' }),
  schema: z.object({
    title: z.string(),
    description: z.string(),
    date: z.coerce.date(),
    category: z.string().optional(),
    series: z.string().optional(), // a series key from the kit's brand file; names are in src/site.json
    type: z.string().optional(),
    lang: z.string().default('en'),
    draft: z.boolean().default(false),
  }),
});

export const collections = { writing };
