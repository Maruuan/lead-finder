/**
 * Default values for the `settings` table, inserted on first start if missing.
 * Prices are deliberately editable data, never constants in code (DECISIONS D-15).
 * Sources/dates for prices: docs/COST_MODEL.md.
 */
import { ANALYTICS_DEFAULTS } from "./analytics";

export const SETTINGS_DEFAULTS: Record<string, unknown> = {
  cache_window_days: 7,
  maturing_hours: 72,
  scoring_weights: { engagement: 0.5, views: 0.3, conversation: 0.2 },
  models: {
    post_analysis: { provider: "gemini", model: "gemini-3.8-flash" },
    report: { provider: "gemini", model: "gemini-3.8-flash" },
    lead_qualification: { provider: "gemini", model: "gemini-3.8-flash" },
    keyword_suggest: { provider: "gemini", model: "gemini-3.8-flash" },
    // M2: clinic research sends personal data (class P) → must stay on local AI (Ollama).
    // No model here on purpose: the worker uses OLLAMA_MODEL from .env (default gpt-oss:20b).
    clinic_research: { provider: "ollama" },
  },
  // M2 lead score (100 points). Edit targets/specialty values here; then "Recompute scores".
  clinic_scoring: {
    targets: [{ city: "Cairo", areas: [] }, { city: "Giza", areas: [] }],
    specialty_value: {},
  },
  model_prices: {
    "gemini-3.8-flash": { in_per_m: 0.75, out_per_m: 3.75, note: "until 2026-12-31; then 1.50/7.50" },
    "gemini-3.5-flash-lite": { in_per_m: 0.3, out_per_m: 2.5 },
    "gemini-3.1-pro-preview": { in_per_m: 2.0, out_per_m: 12.0 },
  },
  apify_prices: {
    plan: "free",
    per_1k: { profile: 2.6, post: 2.7, reel: 2.6, search: 2.7, hashtag: 2.6 },
    compute_unit_usd: 0.4,
  },
  budget: { monthly_cap_usd: 50, per_job_cap_usd: 5, confirm_above_usd: 1 },
  serp_provider: "serper",
  serp_prices_per_1k: { serper: 1.0, serpapi: 25.0, decodo: 1.25 },
  retention: { lead_contact_days: 180 },
  // M6: cost assumptions and monthly pilot targets (edit on the Analytics page). See lib/analytics.ts.
  analytics: ANALYTICS_DEFAULTS,
  branding: { agency_name: "", logo_path: null, primary: "#111827", secondary: "#6366f1" },
  whisper_model: "small",
  dork_templates: [
    'site:instagram.com "{{niche}}" "{{city}}" -inurl:p -inurl:reel -inurl:explore',
    'site:instagram.com "{{niche}}" "{{city}}" "@gmail.com"',
  ],
};
