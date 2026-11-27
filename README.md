# Top Notch Music AI — mobile dashboard MVP

A mobile-friendly front-end starter for the Top Notch Music AI music operation.

## Included
- Responsive iPhone/desktop dashboard
- Song brief creator with genre, vocals, mood and concept
- Local browser library for song briefs
- Daily target of 10 songs
- Publishing destination and setup-status panels

## Current limitation
This is a dashboard prototype. It does not yet generate audio, upload to social accounts, distribute to Spotify/Apple Music, or produce earnings. Those capabilities require a backend, database/storage, a paid music-generation API, platform authorizations, and a distributor.

## Production roadmap
1. Connect a commercial-use-cleared music-generation API using a server-side secret.
2. Add persistent database, audio storage and background jobs for the 10-song daily schedule.
3. Generate original cover art, metadata and promo clips.
4. Add official OAuth integrations for social accounts and complete platform app reviews.
5. Integrate a music distributor for streaming releases.
6. Add rights/provenance checks, AI disclosure metadata, logs and royalty analytics.

Unattended publishing should only run after account authorization and automated rights/compliance checks. Never publish material that fails those checks. Revenue is not guaranteed.

## Deploy on Render
Create a Render Static Site connected to this repository. Use build command `echo "No build required"` and publish directory `.`.
