# IG Lead Finder

Analyze an Instagram account's content, and find lookalike **business accounts**
with contact details, in one Actor with a hard budget cap.

IG Lead Finder orchestrates the official Apify Instagram scrapers
(`apify/instagram-profile-scraper`, `-post-scraper`, `-reel-scraper`,
`-search-scraper`, `-hashtag-scraper`). Like them, it scrapes **logged out**:
it never uses Instagram credentials or cookies.

## What it does

| Mode | Input | Output |
|---|---|---|
| `analyze_account` | one username | the profile + up to N recent posts/reels with full metrics; images and videos are saved to the run's key-value store immediately (Instagram links expire) |
| `find_leads` | a seed username (and/or keywords, hashtags) + filters | lookalike business accounts with light metrics (last 9 posts), contact info, detected region/language and *why* each was matched |
| `enrich_leads` | a list of usernames | profile + light metrics for each, with the same filters |

### How leads are found (cheapest first)
1. **Related profiles**: accounts Instagram suggests next to the seed (depth 1; depth 2 also follows the related profiles of accepted leads).
2. **Keyword search**: only if step 1 didn't yield `maxLeads`.
3. **Hashtags**: owners of recent posts under your hashtags, only if still short.

Candidates are deduplicated, `excludeUsernames` are never looked up (so never
billed), and profile lookups stop as soon as `maxLeads` accounts pass the filters.

### Filters
Business accounts only, follower range, active within N days, region keywords,
languages, require contact. Every account that fails a filter is listed in the
run summary with the reason.

### Contact info
Instagram's public data doesn't include email addresses, so the Actor reads
contacts from the **bio** and, with `fetchWebsites` on, from the account's **own
website** (the homepage and at most 2 contact/about pages, robots.txt respected).
Each contact records where it was found.

### Region and language
Detected from the bio, business address, location tags and captions (matched
against your region keywords), the website's country domain (`.ae`, `.es`…), the
phone country code, and the language of the bio/captions. All matched signals
are listed in `matchReasons`, e.g. `region.bio:dubai`, `region.phone:+971`,
`language:ar`.

## Cost control
- **`maxBudgetUsd`** is a hard cap for the whole run, including the sub-scrapers.
  Each sub-run gets the remaining budget as its platform charge limit, and the
  Actor stops cleanly, keeping partial results, when the budget runs out.
- The run summary (`OUTPUT`) shows the real charge of every sub-run.

Typical costs at Apify Starter prices (see the sub-scrapers' pricing):
- `analyze_account`, 30 posts: about $0.07–0.14.
- `find_leads`, 50 leads from related profiles: about $0.25–0.60, more if keyword search is needed.
- `enrich_leads`: about $0.0023 per username.

## Input examples

**Analyze an account**
```json
{
  "mode": "analyze_account",
  "seedUsername": "your_brand",
  "maxPostsPerAccount": 30,
  "maxBudgetUsd": 2
}
```

**Find 50 lookalike leads in Dubai**
```json
{
  "mode": "find_leads",
  "seedUsername": "your_brand",
  "maxLeads": 50,
  "relatedDepth": 1,
  "nicheKeywords": ["specialty coffee dubai", "cafe dubai"],
  "hashtags": ["dubaicoffee"],
  "regionKeywords": ["dubai", "AE"],
  "languages": ["en", "ar"],
  "businessOnly": true,
  "minFollowers": 1000,
  "maxFollowers": 200000,
  "activeWithinDays": 30,
  "excludeUsernames": ["already_a_client"],
  "maxBudgetUsd": 3
}
```

**Enrich usernames (e.g. from a Google search)**
```json
{
  "mode": "enrich_leads",
  "usernames": ["brand_one", "https://www.instagram.com/brand_two/"],
  "businessOnly": true,
  "requireContact": false,
  "maxBudgetUsd": 1
}
```

## Output

One dataset item per account (`schemaVersion` `1.0`):

```json
{
  "schemaVersion": "1.0",
  "username": "roast_lab_dxb",
  "fullName": "Roast Lab",
  "bio": "Roastery & café · Dubai Marina · +971 4 555 0101",
  "followers": 12000,
  "following": 310,
  "postsCount": 240,
  "isBusiness": true,
  "category": "Coffee shop",
  "email": null,
  "phone": "+97145550101",
  "externalUrl": null,
  "detectedRegion": "AE",
  "detectedLanguage": "en",
  "matchReasons": ["related_to:@seed_cafe", "region.bio:dubai", "region.phone:+971", "language:en", "contact.phone:bio"],
  "source": "relatedProfiles",
  "posts": [
    {"id": "604031781000", "shortcode": "ROAS0000", "type": "image", "caption": "…",
     "timestamp": "2026-11-26T12:00:00+00:00", "likes": 120, "comments": 12, "views": null, "mediaKeys": []}
  ],
  "scrapedAt": "2026-11-30T07:26:39+00:00"
}
```

- `source`: `relatedProfiles`, `search` or `hashtag` (find_leads), `seed` (analyze_account), `input` (enrich_leads).
- `likes` / `views` are `null` when hidden or not provided, never `0`.
- `type`: `image`, `carousel`, `reel` or `video`.
- `mediaKeys` (analyze_account): keys of the saved files in the run's default key-value store; `mediaUrls` maps each key to its URL.
- Extra fields: `igUserId`, `isVerified`, `businessAddress`, `relatedUsernames`, `profilePicUrl`.

**Run summary** in the key-value store record `OUTPUT`:
`counts`, `skipped` (username + reason: private, not_business, inactive,
below/above follower range, region/language mismatch, no_contact, not_found,
excluded), `skippedByReason`, `errors`, `stoppedReason` (set when the budget
cap was reached), `estimatedCostUsd` and a per-sub-run `costBreakdown`.

## Running locally

```bash
uv sync
source .venv/bin/activate
apify run --purge -i '{"mode": "enrich_leads", "usernames": ["natgeo"], "maxBudgetUsd": 1}'
```

A real run needs `APIFY_TOKEN` (`apify login`). To try the whole pipeline
offline, with no token and no cost, point it at the bundled sample data:

```bash
IG_LEAD_FINDER_FIXTURES=$PWD/tests/fixtures apify run --purge -i '{"mode": "find_leads", "seedUsername": "seed_cafe", "maxLeads": 5}'
```

Tests: `uv run pytest`, `uv run ruff check .`, `uv run mypy`.

## Deploying

```bash
apify login
apify push
```

`requirements.txt` is exported from `uv.lock` (`uv export --no-dev --no-hashes -o requirements.txt`).
