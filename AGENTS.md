# Carousel Studio agent workflow

1. Start from the author's approved source. Do not invent facts, figures, units, quotations, photo captions or credits. Note uncertainty outside the final carousel.
2. Plan one thought per slide. Aim for 6–8 slides where appropriate; data-card allows 1–3. Prefer short heads, no more than 10 words (12 for quotes), body up to 40, up to three bullets of 18 words, and kicker up to five.
3. Write the storyboard and useful alt text (10–300 characters). Flag up to four nonredundant slides for Bluesky and use at most 300 graphemes for its teaser. Skip fake enthusiasm, corporate clichés and serial long dashes. Keep text readable when rendered at phone scale.
4. Run `python -m carousel_studio validate --input storyboard.json --strict-style`, then `python -m carousel_studio package --input storyboard.json --out out --strict-style`. Inspect rendered PNGs and manifest before handing them to the user. Fix the content on overflow; do not disable QA or shrink the entire slide.
5. Run `pytest -q` and the CLI smoke test before opening a PR. Keep supplied private material, credentials, real drafts and artifacts out of Git. No paid/external APIs during rendering and no auto-posting, auto-merge or force-push.
