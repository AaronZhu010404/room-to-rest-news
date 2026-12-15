# Room to Rest news

The existing Cargo iframe points to the GitHub Pages deployment. The carousel is at the site root and the weekly archive is at `archive.html`.

The GitHub Actions workflow queries the public GDELT DOC API once a day at 09:15 Singapore time. It uses one search covering both publishers, retains previous records, and republishes on a scheduled run only if the archive changes. A manual run is available under **Actions → Room to Rest news → Run workflow**. GDELT requires no API token, and its indexing coverage and GitHub's scheduling latency vary.

The search looks back 45 days until it has indexed entries from both publishers, then uses a 14-day window. The topic search covers safety and platform rules as well as screen time, family controls, digital well-being, online games, and AI companions for young people. The headline and URL screening still requires a youth connection and Singapore relevance. Previously archived URLs are skipped. The date for newly collected items is GDELT's indexing date in Singapore, and the archive groups those dates into Monday–Sunday weeks. Existing hand-curated items retain their verified publication dates. The carousel displays the latest five items, and its **View more** link opens the full archive. The carousel and archive load the latest deployed feed when opened. A code push deploys without querying GDELT.

To use a licensed original cover, add an `imageUrl` and any required `imageCredit` to that article's entry in `site/news.json`. The URL must be a licensed HTTPS image or relative to a licensed file under `site/`. Both pages fall back to the original topic illustration if no usable photo is available. GDELT's image field is not automatically republished. Collection preserves edited titles, image fields, and other metadata on already-archived articles.

Data discovery is provided by [The GDELT Project](https://www.gdeltproject.org/).
