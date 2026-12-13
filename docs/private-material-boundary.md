# Handling private material

This repository is for reviewed source code, public-safe documentation, and synthetic fixtures. A private repository is not a secret store.

| Material | Where it belongs |
| --- | --- |
| API keys, credentials, and production configuration values | An approved secret manager; commit configuration names and synthetic examples only. |
| Personal records, recovery notes, and raw exports | Access-controlled storage outside this checkout. Do not copy them into fixtures, support artifacts, or agent context. |
| Wallet seeds, private keys, keystores, and wallet backups | A dedicated wallet or custody system outside the repository. Keep private transaction or account records in separately controlled storage. |
| Crypto-related source code or tests | Review separately. Commit only approved source and synthetic fixtures, without live addresses, account data, or signing material. |

Prefer storage outside the working tree. For temporary local sorting only, `.private-untracked/` at the repository root is ignored. The ignore rule is not encryption, does not prevent forced adds, and does not remove files already tracked. Do not include that folder in local bundles, Docker contexts, shared archives, or uploads.

Before pushing, review staged paths and inspect staged changes locally. Review release artifacts separately rather than packaging a whole working directory:

```sh
git check-ignore -v -- .private-untracked/placeholder.txt
git diff --cached --name-status
```

If you find tracked confidential data, don't paste it into an issue, PR, or chat. Pause publication, record the affected location privately, and escalate to the owner. Rotate or revoke exposed credentials as applicable. Removal from the current checkout does not clean Git history or copies; any history cleanup or publication requires separate review.
