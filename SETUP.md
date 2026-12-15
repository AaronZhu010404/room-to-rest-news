# Room to Rest news

Cargo reads the repository's `site/news.json` feed. GitHub Pages hosts the standalone carousel at the site root and the weekly archive at `archive.html`.

The GitHub Actions workflow queries the public GDELT DOC API once a day at 09:15 Singapore time. It uses one search covering both publishers, retains previous records, and republishes on a scheduled run only if the archive changes. A manual run is available under **Actions → Room to Rest news → Run workflow**. GDELT requires no API token, and its indexing coverage and GitHub's scheduling latency vary.

The search looks back 45 days until it has indexed entries from both publishers, then uses a 14-day window. The topic search covers safety and platform rules as well as screen time, family controls, digital well-being, online games, and AI companions for young people. The headline and URL screening still requires a youth connection and Singapore relevance. Previously archived URLs are skipped. The date for newly collected items is GDELT's indexing date in Singapore, and the archive groups those dates into Monday–Sunday weeks. Existing hand-curated items retain their verified publication dates. The carousel displays the latest five items, and its **View more** link opens the full archive. The carousel and archive load the latest deployed feed when opened. A code push deploys without querying GDELT.

To use a licensed original cover, add an `imageUrl` and any required `imageCredit` to that article's entry in `site/news.json`. The URL must be a licensed HTTPS image or relative to a licensed file under `site/`. Both pages fall back to the original topic illustration if no usable photo is available. GDELT's image field is not automatically republished. Collection preserves edited titles, image fields, and other metadata on already-archived articles.

Data discovery is provided by [The GDELT Project](https://www.gdeltproject.org/).

## Enable the BigQuery fallback

A scheduled or manual run tries GDELT DOC first. If DOC fails and Google Cloud authentication is configured, the workflow queries GDELT's public `gdelt-bq.gdeltv2.gkg_partitioned` table for the last three Singapore calendar dates. It uses the same article filters and the same archive. Each fallback query has a 12 GiB bytes-billed limit, and existing entries are retained if collection fails. This uses another GDELT index interface, so it does not discover articles GDELT never indexed.

Use a Google Cloud project where you can enable APIs and manage IAM. BigQuery Sandbox does not require a credit card and provides 1 TiB of query processing per month. To avoid paid usage, keep the project on the sandbox without a linked billing account. Commands below can be run in [Cloud Shell](https://shell.cloud.google.com/), or with an authenticated Google Cloud CLI. Replace `your-project-id` with your project ID.

```bash
ROOM_NEWS_PROJECT=your-project-id
ROOM_NEWS_NUMBER="$(gcloud projects describe "$ROOM_NEWS_PROJECT" --format='value(projectNumber)')"
ROOM_NEWS_ACCOUNT="room-to-rest-news@${ROOM_NEWS_PROJECT}.iam.gserviceaccount.com"
ROOM_NEWS_POOL="projects/${ROOM_NEWS_NUMBER}/locations/global/workloadIdentityPools/room-to-rest"
gcloud services enable bigquery.googleapis.com iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com \
  --project="$ROOM_NEWS_PROJECT"

gcloud iam service-accounts create room-to-rest-news --project="$ROOM_NEWS_PROJECT"
gcloud projects add-iam-policy-binding "$ROOM_NEWS_PROJECT" \
  --member="serviceAccount:$ROOM_NEWS_ACCOUNT" --role=roles/bigquery.jobUser

gcloud iam workload-identity-pools create room-to-rest \
  --project="$ROOM_NEWS_PROJECT" --location=global --display-name='Room to Rest'
gcloud iam workload-identity-pools providers create-oidc github \
  --project="$ROOM_NEWS_PROJECT" --location=global --workload-identity-pool=room-to-rest \
  --display-name='Room to Rest GitHub Actions' --issuer-uri='https://token.actions.githubusercontent.com' \
  --attribute-mapping='google.subject=assertion.sub,attribute.repository_id=assertion.repository_id' \
  --attribute-condition="assertion.repository_owner_id == '96367864' && assertion.repository_id == '1493859078' && assertion.ref == 'refs/heads/main'"

gcloud iam service-accounts add-iam-policy-binding "$ROOM_NEWS_ACCOUNT" \
  --project="$ROOM_NEWS_PROJECT" --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/${ROOM_NEWS_POOL}/attribute.repository_id/1493859078"

printf 'GCP_BIGQUERY_PROJECT=%s\nGCP_WORKLOAD_IDENTITY_PROVIDER=%s/providers/github\nGCP_BIGQUERY_SERVICE_ACCOUNT=%s\n' \
  "$ROOM_NEWS_PROJECT" "$ROOM_NEWS_POOL" "$ROOM_NEWS_ACCOUNT"
```

In [GitHub Actions → Variables](https://github.com/AaronZhu010404/room-to-rest-news/settings/variables/actions), add the three printed names and values as repository variables. The workflow uses short-lived Google credentials through Workload Identity Federation, so there is no service-account key to create or upload. Wait a few minutes for new IAM permissions to propagate, then open [Room to Rest news](https://github.com/AaronZhu010404/room-to-rest-news/actions/workflows/news.yml), click **Run workflow**, leave the branch on `main`, and select `bigquery` to test the fallback directly. Automatic runs retain the daily 09:15 Singapore schedule and try DOC first.

[BigQuery Sandbox](https://docs.cloud.google.com/bigquery/docs/sandbox) · [Google's GitHub Actions authentication setup](https://github.com/google-github-actions/auth#setting-up-workload-identity-federation)
