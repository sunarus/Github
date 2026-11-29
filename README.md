# GitHub Tools

Kumpulan tools kecil untuk GitHub, ditulis Python (stdlib + `requests` saja):

- **`backup`** — backup semua repo kamu sebagai arsip `.tar.gz`, plus `backup-manifest.json` (nama repo, SHA head, tanggal).
- **`stars`** — lacak repo yang kamu star: simpan snapshot ke `stars.json`, run berikutnya melaporkan yang baru di-star, yang sudah tidak di-star, dan pergerakan star terbesar.
- **`workflows`** — tiga workflow GitHub Actions siap pakai (lihat folder `workflows/`): auto-label issue berdasarkan kata kunci, cek link di Markdown (lychee), dan penutup issue stale dengan komentar peringatan.
- **`doctor`** — cek token dan koneksi ke GitHub.

> **English summary:** tiny GitHub automation tools — back up all your repos as tarball snapshots with a manifest, track your starred repos and report changes, and ship three ready-made GitHub Actions workflows. Read-only by default; nothing here deletes a repo, force-pushes, or edits issues (except the stale workflow's own comments, which run inside GitHub Actions itself).

## Setup

```bash
git clone https://github.com/sunarus/Github.git github-tools
cd github-tools
pip install -r requirements.txt
```

Buat **fine-grained personal access token** di GitHub (Settings > Developer settings > Personal access tokens > Fine-grained tokens), dengan izin minimum:

- **Contents: Read** — untuk mengunduh arsip tarball repo (backup).
- **Metadata: Read** — wajib untuk semua token fine-grained.

Lalu:

```bash
export GITHUB_TOKEN=<token>
```

Alternatif token klasik: scope `public_repo` sudah cukup untuk repo publik. Token **tidak pernah** ditulis ke file di repo ini — hanya lewat environment variable.

## Penggunaan

```bash
# Cek token & koneksi
python -m ghtool doctor

# Backup semua repo kamu ke folder backup/
python -m ghtool backup
python -m ghtool backup --out ~/backup-github --include-archived
python -m ghtool backup --org nama-organisasi

# Lacak starred repos (snapshot pertama, lalu bandingkan tiap run)
python -m ghtool stars
python -m ghtool stars --file ~/stars.json

# Lihat workflow bawaan / pasang ke sebuah repo
python -m ghtool workflows list
python -m ghtool workflows install stale.yml --into /path/ke/repo
```

## Yang TIDAK dilakukan tools ini

- ❌ Tidak pernah menghapus repo, branch, atau file di GitHub.
- ❌ Tidak pernah force-push.
- ❌ Tidak pernah mengedit/menutup issue atau PR — kecuali workflow `stale.yml`, yang berjalan di dalam GitHub Actions dan hanya berkomentar/menutup issue stale sesuai aturannya sendiri.
- ❌ Tidak pernah meminta atau menyimpan token di file — `GITHUB_TOKEN` hanya dibaca dari environment.

## Pemilik / Owner

Dibuat oleh pemilik wallet publik `0xbb7ae3f19aafe374eecedec0d65611d445921826` (wallet mint NFT, profil OpenSea `defisniper`).

## Lisensi

MIT — lihat `LICENSE`.
