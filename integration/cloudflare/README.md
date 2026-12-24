# Estrenes + Ranking — preview (not deployed)

This is an isolated integration prototype. The public GitHub repository contains only the bridge, the deterministic preview builder and tests. The original Cloudflare Worker, private configuration, APK signing key, D1 export and user preferences are not committed.

- Keep GitHub Actions, source scripts and the JSON feed unchanged.
- Keep existing Cloudflare hostname, existing Worker code and D1 binding.
- Merge the public Estrenes feed into Ranking's public catalogue in memory; no D1 migration or writes are performed by reading the feed. Keep native IDs and existing dated values; new scores fill missing fields only on the same review date. Never automatically match ambiguous identities by fuzzy title. Added rows are explicitly not independently verified. RT and Metacritic remain accessible in the original Estrenes weekly view, including its original import/export.
- The original weekly HTML is embedded at /estrenes/ using the reviewed source snapshot, with a link back. It retrieves the same weekly public JSON as the catalogue. The old Ranking homepage, PWA assets, private admin and authentication remain present; the Android WebView can continue opening the same URL.
- Ranking browser preferences retain their original localStorage key and their IDs. Estrenes uses its original, separate key. Browser/device data is not automatically transferred across origins. A user export must be made from each original browser/Android installation before migration. No automatic fuzzy matching or replacement of private notes is implemented. D1 preferences for additions are writable only via the authenticated old preference endpoint.
- The bridge has a five-minute per-isolate memory cache and falls back to native Ranking if the feed cannot be read. The live published GitHub feed is still needed for new catalogue data.

## Local validation

From the repository root:

    python -m unittest discover -s scripts
    node scripts/test_client.js
    node integration/cloudflare/test-catalog-bridge.mjs
    python integration/cloudflare/build-preview.py --ranking-worker /private/path/worker.mjs --output /private/path/preview.mjs
    node --check /private/path/preview.mjs
    node integration/cloudflare/test-preview.mjs /private/path/worker.mjs /private/path/preview.mjs /private/path/d1-fixture.json data/estrenos.json

The preview fixture must be extracted from the private D1 backup into JSON containing arrays for catalog, preferences and sync_receipts (rows as objects). Never commit it, the generated Worker or a private Android signing material.

## Before production

1. Confirm baseline Worker version, source digest, and existing D1 export/restore. Export local personal data from both apps. Reconcile title variants (report unresolved; never silently duplicate or assign notes). 
2. Deploy only to an isolated test Worker with synthetic data or a private test D1 binding after explicit approval. Test actual browser filters, public and authenticated editing, local export/import, poster URLs, and the Android wrapper. Confirm secrets are configured privately and authentication remains fail-closed.
3. Review with owner before updating the production Worker. Keep original version and D1 unchanged; revert Worker deployment on failure. Do not remove prior hosting or the prior automation until live checks confirm the replacement.
4. Only after verifying every feature and migration on real devices, build the definitive private restoration archive. Do not expose keys in this public repository.
