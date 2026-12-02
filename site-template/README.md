# Website template

A minimal static site (Astro) with the content type the Content Machine Kit pipeline writes.
Copy this folder into its own git repository. See `docs/setup.md` in the kit.

- Settings: `src/site.json` (title, address, base path, series names).
- Posts: `src/content/writing/`, written by the pipeline.
- Social files: `public/social/`, added and removed by the pipeline.
- Deploy: `.github/workflows/deploy.yml` (GitHub Pages). Any static host that builds on push also works.

Custom domain: add `public/CNAME` containing your domain.

    npm ci
    npm run dev
    npm run build
