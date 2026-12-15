# Security

## Reporting a vulnerability

Please report security problems privately via
[GitHub Security Advisories](https://github.com/michalsiman/kreeket/security/advisories/new)
rather than a public issue.

## How updates are protected

KREEKET updates itself from [GitHub Releases](https://github.com/michalsiman/kreeket/releases).
The goal: even someone who takes over the GitHub account, the CI or the network
must not be able to make KREEKET install different software.

1. **Signed manifest.** Each release has `kreeket-update.json` listing, for every
   platform, the package name, size and SHA-256, plus `kreeket-update.json.sig`
   — an **Ed25519** signature of the manifest's exact bytes.
2. **Offline key.** The manifest is signed on the publisher's own computer with
   `tools/release.py`. The private key is never stored on GitHub or in CI.
   CI only builds the packages into a *draft* release, and the release is
   published after it is signed.
3. **Built-in public keys.** The app trusts only the keys in
   `chirp/okui/updater.py` (`TRUSTED_KEYS`): a primary key and an offline
   backup key for key loss or rotation.
4. **Checks before installing.** KREEKET ignores a release unless:
   - the signature is valid for a trusted key;
   - the signed version equals the release tag and is *newer* than the running
     version, so a signed old (possibly vulnerable) build can't be replayed;
   - the downloaded package has exactly the signed size and SHA-256. The
     download stops as soon as it exceeds the signed size.
5. **Transport.** HTTPS only, with certificate verification (certifi), to
   GitHub hosts only (`api.github.com`, `github.com`,
   `*.githubusercontent.com` release storage), also after redirects.
6. **Safe unpacking.** Archive entries with absolute paths, `..`, links
   pointing outside the target folder or special files are rejected. The new
   version is unpacked next to the installation, swapped in by renaming, and
   the old copy is restored if the swap fails.
7. **No code in data.** Channel blocks downloaded from
   [kreeket-blocks](https://github.com/michalsiman/kreeket-blocks) are plain
   JSON. Online blocks can only name a provider built into the app.

### Public keys

| Key | Ed25519 public key (base64) | SHA-256 of raw key |
|---|---|---|
| primary | `AbSYle/iWrPc51cB+NBLPnROmR4sDmjV8vNAtsUlwT4=` | `c3eb6d9649501d1fde3115375be2859141178fcd0f7b1f8c165b0cd978da3f9b` |
| backup | `oav4aaRmt/slMuoi7kmtdHRB+Lhd6EhoyfDnbTF2Asc=` | `16f1c299ce183dca8091364efc36283fc989e1c3fb0ed31af96f81ef17d9b5a1` |

### Verifying a download manually

```bash
sha256sum -c SHA256SUMS.txt --ignore-missing
python tools/release.py verify v0.2.0-beta.1   # checks the manifest signature
```

### Limits

The packages are **not** code-signed by Apple or Microsoft (no paid developer
certificates), so Windows SmartScreen and macOS Gatekeeper warn on the first
manual start. The updater's own Ed25519 check does not depend on those
certificates.
