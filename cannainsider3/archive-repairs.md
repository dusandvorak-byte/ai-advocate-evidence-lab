# Archive repair overlay

This is the Cloudflare mirror of already published, reviewed GitHub archive
repairs. It does not publish private originals or approve replacements.

1. Complete the normal trusted GitHub audit and exact authorized gh-pages
   deployment. Confirm the new public registry has the exact repair_history.
2. Run `python cannainsider3/prepare-archive-repairs.py --expected-gh-pages <current-commit> --output <new-private-working-dir>`.
   It checks exact Git blob identity, both live registry/marker aliases and both
   PDF aliases, and never reads the private archive. It refuses to drop
   previously activated repairs or replace foreign/nonfrozen IDs.
3. Validate the generated descriptor using `validateRepairs()`. Upload ONLY
   the exported already-public PDF bytes to existing PUBLIC_PDF R2 keys
   `legacy-public-mirror/<sha256>.pdf`. Read back and hash all objects before
   replacing the compiled `archive-repairs.json` manifest. Keep its prior
   descriptor for unchanged objects. A PR and independent review must cover
   the exact new manifest before deploying it with the existing Worker.
4. Verify the exact deployed Worker version, both domains and both PDF aliases,
   actual SHA-256 and size, canonical and unified registries, Justice Slalom
   recipients, unchanged original dates/titles/IDs and unchanged snapshot.
   No missing or corrupt object may be treated as a successful replacement.

The static compiled manifest is the public index, as with frozen archive
assets. Registry requests do not read hundreds of R2 objects; each PDF
request independently verifies its content-addressed bytes and returns 503,
never the obsolete live PDF, on missing/corrupt replacement. The explicit
/snapshot/ archive is unchanged. Specialized legacy provenance records,
native D1 publications, inconsistent historical registry hashes and nonfrozen
IDs require their own reviewed migration; never bypass identity checks.
