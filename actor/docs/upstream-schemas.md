# Upstream actor schemas and prices

Read on 2026-11-30 from the public Apify API (`GET /v2/acts/apify~<name>` and
`/builds/default`). The actor's `Source` maps these fields in `src/normalize.py`;
prices feed `src/budget.py`. Re-check when an upstream build changes.

## apify/instagram-profile-scraper (build 0.0.711)

**Input**

| field | type | default | allowed |
|---|---|---|---|
| `usernames` (required) | array | `["humansofny"]` |  |
| `includeAboutSection` | boolean | `false` |  |

**Output fields:** `biography`, `businessAddress`, `businessCategoryName`, `error`, `errorDescription`, `externalUrl`, `externalUrlShimmed`, `externalUrls`, `facebookPage`, `fbid`, `followersCount`, `followsCount`, `fullName`, `hasChannel`, `hasPublicStory`, `highlightReelCount`, `id`, `igtvVideoCount`, `inputUrl`, `isBusinessAccount`, `isRestrictedProfile`, `joinedRecently`, `latestIgtvVideos`, `latestPosts`, `postsCount`, `private`, `profilePicUrl`, `profilePicUrlHD`, `relatedProfiles`, `requestErrorMessages`, `restrictionReason`, `searchSource`, `searchTerm`, `threadsNetProfile`, `url`, `username`, `verified`

**Pay-per-event prices (USD per event):**

| event | FREE | BRONZE (Starter) | SILVER | GOLD |
|---|---|---|---|---|
| `profile` | 0.0026 | 0.0023 | 0.002 | 0.0016 |
| `about-account` | 0.007 | 0.006 | 0.005 | 0.004 |

## apify/instagram-post-scraper (build 0.0.700)

**Input**

| field | type | default | allowed |
|---|---|---|---|
| `username` (required) | array | `["natgeo", "https://www.instagram.com/na` |  |
| `resultsLimit` | integer | `20` |  |
| `skipPinnedPosts` | boolean | `false` |  |
| `includeMusicData` | boolean | `false` |  |
| `onlyPostsNewerThan` | string | `null` |  |
| `dataDetailLevel` | string | `"detailedData"` | basicData, detailedData |

**Output fields:** `affiliate`, `alt`, `audioUrl`, `caption`, `childPosts`, `coauthorProducers`, `commentsCount`, `dimensionsHeight`, `dimensionsWidth`, `displayUrl`, `downloadedVideo`, `error`, `errorDescription`, `facebookPage`, `fbLikeCount`, `fbPlayCount`, `firstComment`, `hashtags`, `id`, `igPlayCount`, `images`, `inputUrl`, `isCommentsDisabled`, `isPinned`, `latestComments`, `likesCount`, `locationId`, `locationName`, `mentions`, `metaData`, `musicInfo`, `originalHeight`, `originalWidth`, `ownerFullName`, `ownerId`, `ownerUsername`, `paidPartnership`, `pk`, `productType`, `redirectedFromUrl`, `requestErrorMessages`, `reshareCount`, `searchSource`, `searchTerm`, `sharesCount`, `shortCode`, `sponsors`, `taggedUsers`, `threadsNetProfile`, `timestamp`, `transcript`, `type`, `url`, `videoDuration`, `videoPlayCount`, `videoUrl`, `videoViewCount`

**Pay-per-event prices (USD per event):**

| event | FREE | BRONZE (Starter) | SILVER | GOLD |
|---|---|---|---|---|
| `post` | 0.0017 | 0.0015 | 0.0013 | 0.001 |
| `post-details` | 0.001 | 0.0008 | 0.0007 | 0.0006 |
| `music-data` | 0.007 | 0.006 | 0.005 | 0.004 |

## apify/instagram-reel-scraper (build 0.0.671)

**Input**

| field | type | default | allowed |
|---|---|---|---|
| `username` (required) | array | `["natgeo"]` |  |
| `resultsLimit` | integer | `25` |  |
| `onlyPostsNewerThan` | string | `null` |  |
| `skipPinnedPosts` | boolean | `false` |  |
| `skipTrialReels` | boolean | `false` |  |
| `includeSharesCount` | boolean | `false` |  |
| `includeTranscript` | boolean | `false` |  |
| `includeDownloadedVideo` | boolean | `false` |  |

**Output fields:** `affiliate`, `alt`, `audioUrl`, `caption`, `childPosts`, `coauthorProducers`, `commentsCount`, `dimensionsHeight`, `dimensionsWidth`, `displayUrl`, `downloadedVideo`, `error`, `errorDescription`, `facebookPage`, `fbLikeCount`, `fbPlayCount`, `firstComment`, `hashtags`, `id`, `igPlayCount`, `images`, `inputUrl`, `isCommentsDisabled`, `isPinned`, `latestComments`, `likesCount`, `locationId`, `locationName`, `mentions`, `metaData`, `musicInfo`, `originalHeight`, `originalWidth`, `ownerFullName`, `ownerId`, `ownerUsername`, `paidPartnership`, `pk`, `productType`, `redirectedFromUrl`, `requestErrorMessages`, `reshareCount`, `searchSource`, `searchTerm`, `sharesCount`, `shortCode`, `sponsors`, `taggedUsers`, `threadsNetProfile`, `timestamp`, `transcript`, `type`, `url`, `videoDuration`, `videoPlayCount`, `videoUrl`, `videoViewCount`

**Pay-per-event prices (USD per event):**

| event | FREE | BRONZE (Starter) | SILVER | GOLD |
|---|---|---|---|---|
| `reel` | 0.0026 | 0.0023 | 0.0014 | 0.001 |
| `actor-start` | 0.001 | 0.001 | 0.001 | 0.001 |
| `shares-count` | 0.007 | 0.006 | 0.005 | 0.004 |
| `transcript` | 0.048 | 0.041 | 0.034 | 0.027 |
| `video-download` | 0.02 | 0.015 | 0.012 | 0.01 |

## apify/instagram-search-scraper (build 0.1.608)

**Input**

| field | type | default | allowed |
|---|---|---|---|
| `search` (required) | string | `"restaurant, restaurant prague"` |  |
| `searchType` | string | `"place"` | place, user, hashtag, popular |
| `searchLimit` | integer | `1` |  |
| `liveSearch` | boolean | `null` |  |

**Output fields:** `address`, `biography`, `businessAddress`, `businessCategoryName`, `city`, `error`, `errorDescription`, `externalUrl`, `externalUrlShimmed`, `externalUrls`, `facebookPage`, `facebookPlacesId`, `fbid`, `followersCount`, `followsCount`, `frequent`, `fullName`, `hasChannel`, `hasPublicStory`, `highlightReelCount`, `hours`, `id`, `igtvVideoCount`, `inputUrl`, `isBusinessAccount`, `isRestrictedProfile`, `joinedRecently`, `lat`, `latestIgtvVideos`, `latestMedia`, `latestPosts`, `lng`, `location_id`, `mediaCount`, `name`, `phone`, `posts`, `postsCount`, `private`, `profilePicUrl`, `profilePicUrlHD`, `related`, `relatedProfiles`, `requestErrorMessages`, `restrictionReason`, `searchSource`, `searchTerm`, `shortName`, `threadsNetProfile`, `topPosts`, `url`, `username`, `verified`, `website`

**Pay-per-event prices (USD per event):**

| event | FREE | BRONZE (Starter) | SILVER | GOLD |
|---|---|---|---|---|
| `result` | 0.0027 | 0.0023 | 0.0019 | 0.0015 |
| `live-search-result` | 0.0027 | 0.0023 | 0.0019 | 0.0015 |

## apify/instagram-hashtag-scraper (build 0.0.762)

**Input**

| field | type | default | allowed |
|---|---|---|---|
| `hashtags` (required) | array | `["natgeo"]` |  |
| `keywordSearch` | boolean | `null` |  |
| `resultsType` | string | `"posts"` | posts, reels, stories |
| `resultsLimit` | integer | `20` |  |

**Output fields:** `affiliate`, `alt`, `audioUrl`, `caption`, `childPosts`, `coauthorProducers`, `commentsCount`, `dimensionsHeight`, `dimensionsWidth`, `displayUrl`, `error`, `errorDescription`, `facebookPage`, `fbLikeCount`, `fbPlayCount`, `firstComment`, `hashtags`, `id`, `igPlayCount`, `images`, `inputUrl`, `isCommentsDisabled`, `isPinned`, `latestComments`, `likesCount`, `locationId`, `locationName`, `mentions`, `musicInfo`, `originalHeight`, `originalWidth`, `ownerFullName`, `ownerId`, `ownerUsername`, `paidPartnership`, `productType`, `reshareCount`, `searchSource`, `searchTerm`, `sharesCount`, `shortCode`, `sponsors`, `taggedUsers`, `threadsNetProfile`, `timestamp`, `type`, `url`, `videoDuration`, `videoPlayCount`, `videoUrl`, `videoViewCount`

**Pay-per-event prices (USD per event):**

| event | FREE | BRONZE (Starter) | SILVER | GOLD |
|---|---|---|---|---|
| `result` | 0.0026 | 0.0023 | 0.0021 | 0.0019 |

## Notes

- Hidden likes: `likesCount` is `-1`; the actor stores `null`.
- No actor returns an email; only search `place` results carry `phone`. Contacts come from the bio and the account's website (DECISIONS D-12).
- `includeAboutSection` (profile scraper, paid plans) adds country of origin at the `about-account` price; not used by default.
