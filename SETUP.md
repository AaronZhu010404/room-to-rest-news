# Room to Rest — teen online safety news

A standalone, embeddable news carousel for the right column of the Cargo homepage. The seed feed contains two articles reviewed on 12 December 2026. Cards use original topic illustrations. Select a card to open the publisher’s page.

## GitHub Pages

1. Commit these files at the root of the widget repository, with `main` as the default branch.
2. In **Settings → Pages**, choose **GitHub Actions** as the source. In **Actions → Room to Rest news**, run the workflow once. This deploys the seed cards without a search subscription.
3. Use the Pages deployment URL as the iframe source. In the existing Cargo draft, replace the right-column news section with this embed inside the grid. The left gallery stays in its own column.

   ```html
   <iframe
     src="REPLACE_WITH_THE_PAGES_DEPLOYMENT_URL"
     title="Teen Online Safety in the News"
     loading="lazy"
     style="display:block; width:100%; height:455px; border:0;">
   </iframe>
   ```

4. For automatic publication, use a Brave Search plan that permits the intended storage of results and confirm rights for the publisher fields you plan to display. Add the key as the repository Actions secret `BRAVE_SEARCH_API_KEY`. Then set the repository Actions variable `NEWS_AUTO_REFRESH` to `true` and run the workflow again to verify collection and deployment.
5. Scheduled collection runs Mondays at 9:15 a.m. Singapore time, querying both publishers with a 14-day lookback and deduplicating by article URL. Search-derived page dates can reflect modification dates. The carousel labels them as page dates. A failed update leaves the existing feed and published widget intact.

Keep the API key in repository Secrets. The published site serves only static files. To curate the section manually while automatic publishing is disabled, edit `site/news.json` and push the commit to `main`.

A protected default branch that disallows Actions commits needs a separate storage or pull-request flow. The workflow as supplied expects its repository token to be able to commit feed changes to `main`.
