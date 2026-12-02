// @ts-check
import { defineConfig } from 'astro/config';
import site from './src/site.json' with { type: 'json' };

// Custom domain or <user>.github.io: base "/". Project page (<user>.github.io/<repo>): base "/<repo>".
export default defineConfig({
  site: site.url,
  base: site.base,
  trailingSlash: 'ignore',
  build: { format: 'directory' },
  devToolbar: { enabled: false },
});
