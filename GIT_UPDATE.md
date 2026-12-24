# Open Source Git-based Update System (v0.6.1)

AAS remains offline-first. Internet is needed only for fetch/release and one-time dependency/model setup. The repository may be public. It controls source, production frontend assets and public documentation, never personal runtime files. Public visibility does not by itself grant an open-source copyright license; preserve the existing LICENSE if there is one. No new license is assigned by this migration.

## One-time migration for repository maintainer

Use the external migration kit outside the existing AAS v0.6.0 installation, before publishing v0.6.1. Stop Studio. Repo main must be source-clean and aligned with last fetched origin/main (if configured). Known tracked runtime files may be dirty; they are removed from the index only (git rm --cached), their local bytes are verified unchanged, and .gitignore excludes them. Existing line endings and remote are retained. Staged changes and unknown tracked paths are rejected.

If legacy files exist in history, the migrator asks for HISTORY AUDITED. Public and private repositories are supported, but old commits remain visible according to repo visibility. Audit historical .env.aas, logs, backup/runtime contents locally, revoke/rotate actually exposed credentials, and stop for a separate remediation plan if non-rotatable sensitive information remains. Path checks do not guarantee that arbitrary source/history contains no secrets. Do not force-push or rewrite history using this tool.

### Publish stable version (maintainer only)

After migration succeeds and history is safe for publication, from the installed repository:
```powershell
git status
git ls-files
git remote -v
git push origin main
git push origin v0.6.1
```
The existing origin is retained. If there is no origin because this is a *new independent repository*, configure the intended empty remote after reviewing it. Never add origin again for an existing checkout, never push unrelated history, and never force push.

Optionally create a GitHub Release from the immutable v0.6.1 tag (Releases > Draft a new release > choose existing tag). The updater fetches stable Git tags, so the GitHub Releases UI is optional. It does not use paid APIs or require credentials to fetch a public repo. Publishing commits or releases still requires maintainer authorization.

## Fresh installation for new users (after v0.6.1 is published)

Clone the exact stable tag into a **new** folder, not over any existing project:
```powershell
git clone --depth 1 --branch v0.6.1 https://github.com/rochmadqolim/affiliate-auto-studio.git AffiliateAutoStudio
cd AffiliateAutoStudio
git switch -c main
if (-not (Test-Path .env.aas)) { Copy-Item .env.example .env.aas }
.\setup.bat
.\start.bat
```
Prerequisites follow setup.bat/README: Git, compatible Python (3.12 recommended), Node.js, FFmpeg/ffprobe. Setup installs dependencies/builds frontend and offers model download; the existing production dist and offline operations remain supported. The example config defaults to localhost, auth enabled, no LAN IP. Customize local .env.aas for trusted LAN only as documented; never commit it. The shallow checkout minimizes the initial history download and starts on local main at the stable tag, not detached HEAD. It does not erase or sanitize remote history. Subsequent releases are fetched by updater.

**Existing users other than the maintainer with tracked-runtime v0.6.0 clones:** do not blindly pull the first cleanup commit because Git may remove old tracked runtime paths. Do not run maintainer migration on each clone to invent independent v0.6.1 commits. A separate in-place adoption procedure would be required; use a new folder/clean clone until such a procedure is available. Preserve existing project/model/DB/local config folders.

## Normal usage on v0.6.1+

1. Stop Studio with Ctrl+C; wait for all processing to finish.
2. Run `update.bat`. Fetches stable vX.Y.Z tags on origin/main, checks fast-forward, protects source and runtime paths, checks new history for disallowed paths, snapshots SQLite/config, switches source, verifies production dist and isolated backend import/health.
3. Run `start.bat` as usual.
4. For source rollback of the last successful update, stop AAS and run `rollback.bat`. This does not restore stale SQLite data. Backups in `patch_backups/git-updates`.

Optional: `update.bat --tag v0.6.2` for a specific newer stable tag. Updater rejects tag mutation, divergence, dirty tracked files, ignored/local collisions, protected paths, unsafe example config, incompatible DB or Python dependency changes. It never invokes git clean, reset --hard, or automatic push. Git remote is the trust boundary; cryptographic signatures are not verified. A path guard is not a content/secret scanner.

## Developer release process

Use source-only commits. Build frontend in a development checkout when frontend changes (`npm ci`, `npm run build`); commit production dist index and referenced assets. For v0.6.1 frontend code is unchanged and prior dist verified/reused. Run regression tests, update backend/package version metadata and release.json, then tag a tested release. Keep schema_epoch unchanged only for compatible DB schema/data. Dependency/schema changes require a separately designed migration. Use immutable tags vX.Y.Z on main and only publish tested releases. GitHub Releases can reference the same tag. Never commit .env.aas, runtime, personal media, model weights, credentials, or backup. Do not use git add . for initial migration. Choose an appropriate LICENSE only with owner approval. Preserve all third-party notices/licenses; a future project license must not override dependencies, bundled fonts, or other third-party materials.


## Release & Backup Management (v0.6.2)

Release History membaca CHANGELOG.md melalui API lokal yang terautentikasi.
Indikator versi baru disimpan di localStorage setiap browser.

Application Backup di Storage Management mencakup seluruh patch_backups,
termasuk folder yang belum dikenali. Cleanup legacy manual hanya menawarkan
folder backup patch dengan nama dan records.json yang dikenali, status selesai,
tanpa link/junction/hardlink, tanpa file asing dan tanpa update pending.
Backup v0.6.0 dipertahankan selama transisi; backup migrasi Git selalu dilindungi.
Tambahkan file kosong bernama .pinned pada folder backup yang ingin dipertahankan.
Untuk melepas pin, hapus marker tersebut secara manual saat Studio berhenti.
Folder yang tidak dikenali tidak dihapus.

Updater v0.6.2 dan versi berikutnya mempertahankan dua backup Git terbaru yang
dikenali, ditambah backup aktif/pinned/transition yang lebih lama. Cleanup
berjalan di bawah lock setelah release berhasil divalidasi dan pending journal
dihapus. Kegagalan cleanup hanya memberi peringatan, tidak membatalkan update.
Ref Git backup dan history tidak dihapus. Backup rollback tanpa marker yang
dibuat updater lama tidak diasumsikan aman untuk dihapus.

Update pertama v0.6.1 -> v0.6.2 masih menjalankan script updater v0.6.1 yang
sudah dimuat sebelum pergantian source. Retensi Git otomatis mulai pada update
sukses berikutnya yang dijalankan oleh updater v0.6.2; instalasi v0.6.1 biasanya
baru memiliki backup migrasi dan satu backup update yang dilindungi.
Cleanup legacy manual tersedia segera setelah v0.6.2 dijalankan.

Ukuran yang dilaporkan adalah byte logis snapshot, bukan jaminan byte fisik
yang direklamasi pada semua filesystem. Jangan mengubah folder backup saat
cleanup berjalan. Simpan salinan data penting terpisah.


## Legacy Backup Compatibility (v0.6.3)

The verified early installers (v0.2.0–v0.4.3) used a flat records.json map of
source paths to booleans indicating whether a previous file existed. These
backups lack recorded completion status and checksums. Manual cleanup accepts
only known installer versions, exact source file/folder correspondence, and
allowlisted source paths. It transparently identifies this format in preview
and confirmation. The v0.5.5 installer record for newly created .env.aas is
accepted only when before is null and no source/.env.aas copy is present.
Checksummed records still require completed status and matching checksums.
Pin, transition, pending, unsafe path/link and active-runtime guards remain.
The Cleanup panel lists reasons for skipped legacy backup folders.
Version v0.6.3 uses the existing three-component stable tag convention.


## Legacy Snapshot Compatibility (v0.6.4)

Boolean-era backups can also contain the exact root-level names
studio.sqlite3 and visual_templates.json, verified on the installed backups.
They are optional snapshots, not the live database or configuration. These
old records do not provide checksums for the snapshots. Unlisted source
files, other root files, nested lookalikes, links and protected paths stay
ineligible. Cleanup still needs a current preview token and explicit
confirmation; there is no automatic legacy deletion. No frontend,
dependency or database schema changes.
