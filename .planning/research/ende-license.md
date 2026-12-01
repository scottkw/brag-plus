# ende.app license evidence (recorded 2026-11-29)

Spike S3 evidence for the five bundled "Happy Beats & Business Moves" tracks by Sascha Ende. Gathered without a human step (CONTEXT "Music sourcing").

## Sources used

**(a) /brag v0.6.0's bundled music README** (path inside that plugin: `skills/brag/assets/music/README.md`). Its "## License" paragraph, quoted unchanged:

> The tracks are "Happy Beats / Business Moves" (Vol. 1, 9, 10, 11, 12) by Sascha Ende ([ende.app](https://ende.app/en)), licensed under [CC BY 4.0](https://ende.app/en/standard-license). They are not covered by the repo's MIT license. Credit: "Music: Sascha Ende, ende.app (CC BY 4.0)".

**(b) The CC BY 4.0 legal code**, https://creativecommons.org/licenses/by/4.0/legalcode.en, fetched this session (with curl; the WebFetch tool was not available to the executor). Two passages:

- Section 1(a), Adapted Material: "...where the Licensed Material is a musical work, performance, or sound recording, Adapted Material is always produced where the Licensed Material is synched in timed relation with a moving image."
- Section 3(a)(1), Attribution: "If You Share the Licensed Material (including in modified form), You must: retain the following if it is supplied by the Licensor with the Licensed Material: identification of the creator(s)..., a copyright notice; a notice that refers to this Public License; ... a URI or hyperlink to the Licensed Material to the extent reasonably practicable; indicate if You modified the Licensed Material...; and indicate the Licensed Material is licensed under this Public License, and include the text of, or the URI or hyperlink to, this Public License."

**(c) Not re-read: the ende.app license page** (https://ende.app/en/standard-license). It answers automated clients with a Cloudflare challenge (RESEARCH Pitfall 6), and the owner chose no manual step (CONTEXT "Music sourcing").

## Provenance

The five files are byte-for-byte copies (`cmp` clean) of the tracks bundled in /brag v0.6.0. /brag's README names ende.app ("Happy Beats / Business Moves" series) as their source. The files carry no embedded ID3 tags (ffprobe format_tags is empty for all five), so there is no embedded notice to retain.

| File | Title | sha256 |
|------|-------|--------|
| happy-beats-business-moves-vol-1-by-ende-dot-app.mp3 | Happy Beats & Business Moves Vol. 1 | aa56ab1cdcbef6b05566c6a7c114323078580ccf6a740a9e6c6b6c4b40b4389f |
| happy-beats-business-moves-vol-9-by-ende-dot-app.mp3 | Happy Beats & Business Moves Vol. 9 | f5793597e520aa8fa9cce91086816fc1e15e3aac0128bcf375df51ba70c0dc63 |
| happy-beats-business-moves-vol-10-by-ende-dot-app.mp3 | Happy Beats & Business Moves Vol. 10 | f9912f2c962ada1e579f5ccc5a7d854d67e5e81ee96a7dd8c885a8480ae58d09 |
| happy-beats-business-moves-vol-11-by-ende-dot-app.mp3 | Happy Beats & Business Moves Vol. 11 | 364a546834db4c0c2e3b3240eb6df03e98b7362230154b04c5c614442f6660d7 |
| happy-beats-business-moves-vol-12-by-ende-dot-app.mp3 | Happy Beats & Business Moves Vol. 12 | 5888d4bd2ba0119b87a94e502ae2cc401c08192945cc5e5c2f8e8a33aa47a0a1 |

## Interpretation for brag-plus

- The music is CC BY 4.0. brag-plus always gives attribution, whatever ende.app says about voluntary credit, because s3(a)(1) requires it when sharing and this is the strictest reading.
- A video that syncs music to moving images is Adapted Material (s1(a)), so every credit says the track was edited.
- The credit keeps /brag's wording elements (Sascha Ende, ende.app, CC BY 4.0) and adds the title, the license link and the edited statement: `Music: "TITLE" by Sascha Ende (https://ende.app), licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Edited: trimmed, faded and mixed under voice-over.`

## Residual risk

Any extra terms on the ende.app page itself (for example Content ID notes, or statements about AI-assisted tracks) were not seen. The owner accepted this second-hand evidence on 2026-11-29 (01-CONTEXT.md "Music license evidence"); no page re-read is required. Provenance is second-hand: the license grant is taken from /brag's README, not from ende.app directly.

**Verdict:** CC BY 4.0 — attribution required in every brag-plus credit, with an edited-use statement in every video credit
