# BinWise privacy policy (DRAFT, not legal advice)

Draft of 11 December 2026, for Aditya to review before publishing. It describes what the code in
this repository actually does. If the code or a provider's terms change, this draft must change too.

## Who runs BinWise

BinWise is an independent student project by Aditya Mahajan and Chaahat Prasad. It is not run by,
endorsed by or partnered with the NYC Department of Sanitation (DSNY), NYU or any other institution.

## What you can do without an account

Scanning, barcode lookup, the waste guide, the quiz, the assistant and Near me all work without an
account. Without an account, BinWise keeps your progress (quiz scores, items identified, saved
addresses, favourite sites) only in your own browser's storage.

## What we collect and why

| Data | When | Where it goes | Kept |
|---|---|---|---|
| Photo you scan | When you scan | Re-encoded on your device (which removes EXIF/GPS metadata), sent to our server and on to the AI provider. **Never stored by BinWise.** | Not stored by us. See "AI provider" below. |
| Text you type or say | When you scan or ask | Our server and the AI provider (questions answered from our verified rules don't reach the AI) | Saved only if you're signed in (your history) |
| Barcode number | When you scan a barcode | Our server and Open Food Facts (to look up the product) | Cached on our server for up to 7 days, not linked to you |
| Location | Only when you use Near me or ask "where" | Rounded on your device (about 100 m for nearby sites, about 10 m for your pickup schedule) and sent to our server; our server asks NYC's open data services for the schedule at that point | Not stored, and not written to our server logs (query strings are removed from access logs). Saved addresses are kept only if you choose "Save this address". |
| Typed address | When you search an address in Near me | Our server and NYC Planning Labs GeoSearch (to find its coordinates) | Not stored unless you save it |
| Email and password | When you create an account | Our database (Neon Postgres, US West) | Until you delete the account. Passwords are stored only as a salted scrypt hash. |
| Sign-in session | While signed in | A random token in an HttpOnly cookie; our database stores only its SHA-256 hash | Until you sign out or it expires |
| History, preferences, team | While signed in | Our database | Until you delete them or the account |

We don't use advertising, analytics or tracking cookies, and we don't sell data.

## AI provider (please read)

BinWise currently uses **Google's Gemini API on its free (unpaid) tier**. Google's Gemini API
Additional Terms (effective 23 March 2026) say that for unpaid use Google uses submitted content and
responses to provide, improve and develop its products, that **human reviewers may read, annotate
and process API input and output**, and that developers should not submit sensitive, confidential
or personal information. That means:

- **Don't photograph people, faces, documents, mail with addresses, screens or anything personal.**
  Photograph only the item you want to sort.
- BinWise doesn't send your account email or saved data to the AI, only the photo or text of the
  current question.

If BinWise moves to a paid Gemini tier, Google's terms say prompts and responses are not used to
improve its products and are logged for a limited period for abuse detection. Moving to a paid tier
costs money and needs Aditya's approval. This policy must be updated if that happens.

Backup AI providers (Anthropic Claude, OpenAI) are supported by the code but have no keys configured
today. If one is turned on, this section must describe that provider's terms before it's used.

## Age

Google's Gemini API terms do not allow apps that are directed to, or likely to be used by, people
under 18. Until BinWise uses a different arrangement, **BinWise is for people aged 18 and over**.
This matters for any school or campus that might use it with younger students.

## Where we are and who we share with

BinWise is hosted on Render (US) with its database on Neon (AWS US West 2, Oregon). We share data
only with the services named above, and only for the purpose stated.

The EEA, UK and Switzerland: Google's terms require paid services for apps offered to users there.
BinWise is built for New York City and is not offered for users in those regions.

## Your choices and rights

- **Download your data:** Account → "Download my data" (JSON with your account, team, preferences
  and history).
- **Delete one search, all history, or the whole account:** Impact tab and Account → "Delete my
  account and history". Deleting the account removes its history, preferences, team membership and
  sessions.
- **Without an account:** clear your browser's site data for BinWise.

## Security

See `docs/security-audit-2.0.md` for what is in place: password hashing, HttpOnly/SameSite/Secure
cookies, rate limits, upload checks, a Content Security Policy and other browser security headers.

## Contact

[Aditya to add a contact email before publishing.]
