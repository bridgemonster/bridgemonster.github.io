# Bridge importer

Every day, `.github/workflows/import-bridges.yml` reads new posts from the Bridge Monster Instagram account and Facebook Page and opens a pull request with one bridge post for each. The site changes only when you merge it.

## One-time setup

1. Make the Instagram account a Business or Creator account and link it to the Facebook Page.
2. Create an app at <https://developers.facebook.com/apps> and give it `instagram_basic`, `pages_show_list`, `pages_read_engagement` and `pages_read_user_content`. The person doing this needs a role on both the app and the Page.
3. Generate a long-lived **Page** access token from a long-lived user token ([Meta's steps](https://developers.facebook.com/documentation/facebook-login/guides/access-tokens/get-long-lived)). It has no expiry date, but Meta can still invalidate it, for example after a password change.
4. In the GitHub repository, under Settings > Secrets and variables > Actions, add `META_PAGE_ID` and `META_PAGE_TOKEN`. Never put the token in a file.
5. Under Settings > Actions > General, turn on "Allow GitHub Actions to create and approve pull requests".
6. Under Actions > Import bridge posts, choose "Run workflow" to try it.

GitHub pauses scheduled workflows in public repositories after 60 days without activity. The Actions tab has a button to resume.

## Reviewing a pull request

The description lists what to check. The location is worked out from the caption, so look there first.

- **Wrong or approximate location:** edit `lat` and `lng`, and set `approximate: false`.
- **Not a bridge, or not wanted:** delete its file from `_posts/` in the pull request and merge the rest. `seen.json` stops it coming back.
- **Someone else's photo:** set `photo_credit`. Without one, the post credits Dr Matthew Chuo.
- **LinkedIn:** add `- {"platform": "linkedin", "url": "https://..."}` under `sources`. LinkedIn only gives API access to verified organisations, so it is not imported.

## Captions that import well

The importer looks for a name such as "Tower Bridge" or "Footbridge KF124", a local-script name in brackets after it, and a place after a comma or "in". To be certain, add a line like this:

    📍 Tower Bridge, London, UK

## Files

- `import_bridges.py`: the importer. `--from-json` and `--root` run it on saved posts in another folder.
- `test_import_bridges.py`: `python3 -m unittest discover _importer`
- `../_data/bridge_references.yml`: the reading list and design standards shown under posts
- `../_layouts/bridge.html`: the bridge post page
