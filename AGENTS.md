# B’s choice corporate-site — standard development and QA workflow

Scope: https://bs-choice.com/ only; repository `bschoice/bs-choice-corporate-site`. Do not edit the separate EC storefront.

## Standard operating procedure
- Production is `main`. Never push an unapproved preview or QA-only changes to production, and never deploy from a QA branch.
- Use `qa/corporate-site-validation` as the maintained QA template. Read the current branch and compare it with `main` before starting. Create each new redesign preview on a dedicated `qa/<topic>` branch based on the maintained template with current production site content (bring in the latest `main` as appropriate; avoid overwriting work in progress). Keep the `qa/` scripts and `.github/workflows/corporate-qa.yml` intact.
- Work from the current website files, check desktop and mobile, and provide an inspectable preview before changing production. Published page text, imagery, SEO metadata, existing URLs (including /oem/), analytics, contact and shop links remain intact unless the user specifies changes.
- Push preview changes to the QA branch; GitHub Actions automatically runs **Corporate website QA (non-deploying)**. Use its latest run for that exact commit. It runs Python 3.12 + pinned Playwright Chromium, exercises good and intentionally broken fixtures, and audits every content HTML page at 320, 375, 390, 430, 768, and 1440 px. It checks internal links/anchors, metadata, duplicate IDs, images, overflow, browser errors, and takes full-page screenshots.
- Require test engine self-test and site audit to succeed, with zero static errors, no unexpected warnings and no browser issues. Review the `website-qa` artifact (report.json and screenshots), visually inspect the actual layouts, and repeat after any correction. Do not weaken or suppress tests to obtain a green check. If the service is unavailable or validation is incomplete, disclose it and do not claim a pass.
- Search Console token files are excluded only when their content matches the verified token format. In Chromium allow only read-only Google Fonts requests in addition to local preview requests; no external navigation, submissions, or deployment.
- Maintain the official GitHub Actions dependencies on a supported runtime (currently Node.js 24-compatible actions); review release notes and validate all updates on this QA branch.
- Only when explicitly approved by the user, apply the reviewed *site* changes to production; do not merge the entire QA branch or its tooling into main. Check the deployed URLs and production rendering after publication.

## Running locally
From a disposable copy outside production, use Python 3.12 with Playwright 1.62.0 and matching Chromium:
```sh
python -m pip install playwright==1.62.0
python -m playwright install chromium
python qa/corporate_qa.py "$PWD" --out "$(mktemp -d)" --browser --allow-google-fonts
```
Reports must be outside the site root. Follow the same pass criteria locally; a local pass does not replace recording the latest GitHub Actions run when GitHub is available.
