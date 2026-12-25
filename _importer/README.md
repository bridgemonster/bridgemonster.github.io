# Bridge importer

Every day, `.github/workflows/import-bridges.yml` reads new posts from the Bridge Monster Instagram account and Facebook Page and opens a pull request with one bridge post for each. The site changes only when you merge it.

## One-time setup

Whoever does steps 2 to 4 needs a role on the Facebook Page. Step 6 needs the owner of the GitHub repository.

1. Make the Instagram account a Business or Creator account and link it to the Facebook Page. Without this, only Facebook posts are imported.
2. [Register as a Meta developer](https://developers.facebook.com/async/registration) while logged in to Facebook. Until then, the next link shows "the link you followed may be broken". Then create an app at <https://developers.facebook.com/apps>, with the use cases "Manage everything on your Page" and "Manage messaging and content on Instagram". It can stay unpublished, because it only reads your own accounts.
3. Get a short-lived user token in the [Graph API Explorer](https://developers.facebook.com/tools/explorer/): choose the app, then "Get User Access Token", and tick `instagram_basic`, `pages_show_list`, `pages_read_engagement`, `pages_read_user_content` and `business_management`. In the pop-up, select the Bridge Monster Page and Instagram account.
4. Turn it into a Page token that does not expire:
   1. Paste it into the [Access Token Debugger](https://developers.facebook.com/tools/debug/accesstoken/) and choose "Extend Access Token". Copy the long-lived token.
   2. Paste that into the Explorer's token box and run `me/accounts?fields=id,name,access_token,instagram_business_account`.
   3. In the Bridge Monster entry, `id` is `META_PAGE_ID` and `access_token` is `META_PAGE_TOKEN`. If `instagram_business_account` is missing, step 1 is not done. If the Page itself is missing, repeat step 3 and check that `business_management` is ticked and the Page selected.
   4. Check the Page token in the debugger. It should say it never expires. Meta can still cancel it, for example after a password change.
5. In this repository, run `gh secret set META_PAGE_ID`, then `gh secret set META_PAGE_TOKEN`, and paste each value when asked. Any collaborator can do this. Never put the token in a file.
6. Under Settings > Actions > General > Workflow permissions, tick "Allow GitHub Actions to create and approve pull requests".
7. Under Actions > Import bridge posts, choose "Run workflow" to try it. The importer reads every past post but adds at most 15 in a run, oldest first. Enter a higher limit to bring in the backlog at once.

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

Coordinates anywhere in the caption are used as they are, and a line like this one also sets the photo credit:

    📷 Dr Matthew Chuo | 📅 Mar 2025 | 📍 51.5055, -0.0754

## Files

- `import_bridges.py`: the importer. `--from-json` and `--root` run it on saved posts in another folder.
- `test_import_bridges.py`: `python3 -m unittest discover _importer`
- `../_data/bridge_references.yml`: the reading list and design standards shown under posts
- `../_layouts/bridge.html`: the bridge post page
