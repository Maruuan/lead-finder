# IG Lead Finder

Analyze an Instagram account, find lookalike **business** accounts around it, and enrich lead lists, all through one Actor with a **stable, versioned output**.

Under the hood it orchestrates the official Apify Instagram scrapers:
- [Profile](https://apify.com/apify/instagram-profile-scraper)
- [Post](https://apify.com/apify/instagram-post-scraper)
- [Reel](https://apify.com/apify/instagram-reel-scraper)
- [Search](https://apify.com/apify/instagram-search-scraper)
- [Hashtag](https://apify.com/apify/instagram-hashtag-scraper)

It adds:
- **Deduplication and filtering**: business only, follower range, activity, language, region, and whether contact details exist.
- **Region and language detection**, with the reasons behind every match.
- **Contact discovery** from the bio and the account's own website.
- **Media download** (Instagram CDN links expire within hours).
- **A hard budget cap**: the run stops cleanly and returns partial results.

**Logged-out only.** This Actor never uses Instagram credentials or cookies. It only sees what a visitor who is not signed in sees.

## Modes

### 1. `analyze_account`
Gets one profile plus its newest *N* posts and reels with full metrics. Images and videos are downloaded into the run's key-value store, and each post lists `mediaKeys` and `mediaUrls`.

```json
{
  "mode": "analyze_account",
  "seedUsername": "natgeo",
  "maxPostsPerAccount": 30,
  "maxBudgetUsd": 0.5
}
```

### 2. `find_leads`
Finds lookalike business accounts for a seed account. The channels below run cheapest and most relevant first, and the run stops as soon as `maxLeads` accounts pass the filters:

1. The seed's **related profiles**, at depth 1 or 2.
2. **User search** for each combination of niche and region keyword, for example "specialty coffee Dubai".
3. Owners of recent posts under your **hashtags**.

```json
{
  "mode": "find_leads",
  "seedUsername": "some_cafe",
  "nicheKeywords": ["specialty coffee", "coffee roastery"],
  "regionKeywords": ["Dubai", "AE"],
  "hashtags": ["dubaicoffee"],
  "languages": ["en", "ar"],
  "businessOnly": true,
  "minFollowers": 1000,
  "maxFollowers": 200000,
  "activeWithinDays": 30,
  "requireContact": false,
  "maxLeads": 50,
  "relatedDepth": 1,
  "excludeUsernames": ["already_a_client"],
  "maxBudgetUsd": 2
}
```

### 3. `enrich_leads`
Gets the profile, contact details, and light metrics (the last 9 posts) for usernames you already have. No filters apply, but private and missing accounts are skipped.

```json
{
  "mode": "enrich_leads",
  "usernames": ["acme_bakery", "https://www.instagram.com/other_shop/"],
  "maxBudgetUsd": 0.5
}
```

## Output
The dataset holds **one item per account**, using `schemaVersion` `"1.0"`.

```json
{
  "schemaVersion": "1.0",
  "username": "acme_bakery",
  "fullName": "Acme Bakery",
  "bio": "Artisan bread in Dubai 🇦🇪 orders@acme.ae",
  "followers": 12400, "following": 310, "postsCount": 812,
  "isBusiness": true, "isVerified": false, "category": "Bakery",
  "email": "orders@acme.ae", "phone": "+97143334444",
  "contactSources": ["email:bio", "phone:website"],
  "externalUrl": "https://acme.ae",
  "detectedRegion": "AE", "detectedLanguage": "en",
  "matchReasons": ["source:related_to:@some_cafe (depth 1)", "email:bio", "phone:website",
                   "region:url_tld:.ae", "region:flag_emoji:AE", "region:keyword:'Dubai' in bio", "language:en (bio+captions)"],
  "source": "relatedProfiles",
  "posts": [
    { "id": "3712…", "shortcode": "DQx…", "type": "reel", "caption": "…", "timestamp": "2026-11-20T09:12:00+00:00",
      "likes": 812, "comments": 40, "views": 15230, "isPinned": false, "mediaKeys": [], "mediaUrls": [] }
  ],
  "scrapedAt": "2026-11-29T20:00:00+00:00"
}
```

How to read some of the fields:
- `likes` is `null` when Instagram hides the count. It is **never 0** for hidden counts.
- `source` is `relatedProfiles`, `search` or `hashtag` for `find_leads`, and `input` for the other two modes.
- `mediaKeys` and `mediaUrls` are only filled in `analyze_account` (or when `downloadMedia` is `true`).

### Run summary
The key-value store record `OUTPUT` contains:

```json
{
  "schemaVersion": "1.0", "mode": "find_leads",
  "counts": { "candidates_related": 64, "profiles_enriched": 64, "output": 50, "websites_scanned": 31 },
  "skipped": { "byReason": { "not_business": 9, "inactive": 4, "private": 1 }, "items": [{ "username": "…", "reason": "private" }] },
  "errors": [],
  "abortedReason": null,
  "maxBudgetUsd": 2, "estimatedCostUsd": 0.214, "subActorCostUsd": 0.2, "ownComputeEstimateUsd": 0.014,
  "subRuns": [{ "actor": "apify/instagram-profile-scraper", "run_id": "…", "items": 64, "cost_usd": 0.166, "status": "SUCCEEDED" }]
}
```

`abortedReason` is `"budget"` when the cap was reached, and `"aborted"` when the run was stopped by hand.

## Cost
You pay for the official scrapers' events at your plan's price, plus a little compute for this Actor. It runs at 512 MB and mostly waits for the sub-runs. The FREE-tier prices on 2026-11-29 were:

| Step | Price |
|---|---|
| Profile | $0.0026 |
| Post (detailed) | $0.0027 ($0.0017 + $0.001 for details) |
| Reel | $0.0026, plus $0.001 per run |
| Search result | $0.0027 |
| Hashtag result | $0.0026 |

The Actor reads the live prices at start-up and records every sub-run's **real** charge. Before each sub-run it sizes the request so the worst case still fits `maxBudgetUsd`, keeping a 10% safety margin. It then passes that amount as the sub-run's hard `max_total_charge_usd`.

Rough costs:
- `analyze_account` with 30 posts: about **$0.09**, plus media storage.
- `find_leads` with 50 leads: about **$0.2–1.0**, depending on how many candidates pass the filters.
- `enrich_leads`: about **$0.0026 per username**.

## Reliability
- Sub-runs are retried 3 times with exponential backoff.
- Configuration errors fail fast with a clear message instead of retrying. These are a missing or invalid token and invalid sub-actor input.
- One failed or missing account never stops the run. It is listed in `OUTPUT.skipped` or `OUTPUT.errors`.
- Partial results are always kept, whether the run hits the budget or is aborted.

## Contact discovery
1. The Actor first extracts the email and phone (E.164) from the bio.
2. If something is missing and `scanWebsiteForContacts` is on (the default), it fetches **one page**: the account's external link. On that page it looks for `mailto:` links, `tel:` links, WhatsApp links and plain emails.
3. The fetch respects `robots.txt`, uses a 10 s timeout, reads at most 600 KB, and skips social-network links.

`contactSources` tells you where each value came from.

## Data and privacy
Results can contain personal data such as public business emails and phone numbers. Only process them if you have a legitimate reason to, and follow the GDPR and other laws that apply to you.

## Run it locally
Log in, run the tests, then run the Actor:

```bash
apify login
```

```bash
pip install -r requirements-dev.txt && pytest && mypy src tests
```

```bash
apify run --input '{"mode":"enrich_leads","usernames":["natgeo"],"maxBudgetUsd":0.05}'
```

Deploy it to the Apify platform:

```bash
apify push
```
