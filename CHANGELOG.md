# Changelog

All notable changes to Dishstash. The app (APK) and the server image are released together;
the version is the app's version.

## [1.50.0] - 2027-01-03

Update the server first; the app then offers the same version by itself.

### Added
- **Let an AI listen to your videos:** Smart import → **Who listens** → **AI**. Google Gemini writes down what's said, with the time of
  every word, so subtitles and **See it** work as before. It's for a small or rented server: the server hardly has to work. It costs
  about a third of a US cent a minute, and there is a free tier. **My server** stays the default, free and private.

## [1.49.1] - 2027-01-03

Update the server first; the app then offers the same version by itself.

### Fixed
- **An AI model that was shut down**, such as GPT-5 mini in December, no longer leaves you without AI: the newest quick, cheap one takes
  its place by itself. For ChatGPT that is GPT-6 Luna now, also when you add it new.
- **AI usage counts every token you pay for:** also Gemini's thinking, answers that were cut off, and reading steps aloud.

## [1.49.0] - 2027-01-03

Update the server first; the app then offers the same version by itself.

### Added
- **What each step needs:** the foods in a step are in colour, with their pictures under it: the amount where you use one first, its
  name after that. It follows your servings, units and language.

### Changed
- **Ingredients, Steps and Notes** each have a colour of their own, and As written, Metric and US are in the green of the ingredients.
- **The steps run down a line**, with a large number for each.

## [1.48.0] - 2027-01-03

Update the server first; the app then offers the same version by itself.

### Changed
- **The top of a recipe has colours:** calories, protein, carbs and fat each on a tile of their own (tap them for the nutrition card),
  the kind of dish and its diets with their pictures, and round buttons for Plan it, Folder, I cooked it and Cheaper. The language is
  one small line. In the app and on the web page, light and dark.

### Fixed
- **Seasoning mixes in grams:** ranch, taco and Italian seasoning, ketchup, Dijon mustard, garam masala and more spices stayed in
  spoons with Metric on.

## [1.47.1] - 2027-01-02

Update the server first; the app then offers the same version by itself.

### Fixed
- **The message with Undo** stayed on the screen until it was tapped. It goes by itself after a few seconds, or with its cross. So do
  "Did you cook it?" and "meals planned".
- **The second half of a broken line**, such as "mozzarella" under "300 g low-moisture", no longer becomes an ingredient of its own.

## [1.47.0] - 2027-01-02

Update the server first; the app then offers the same version by itself.

### Added
- **Screenshots of a message:** some messages can't be copied. ⋮ → **Paste the recipe** → **Use screenshots** takes up to 6 of them, in
  any order. What is on two of them is used once, and the recipe goes into the saved video.
- **Photos and screenshots are read by your AI** when it can look at pictures, so they can be in any language. Otherwise the server
  reads them itself, as before.

### Fixed
- Lines that a narrow screen broke in two, such as "300 g low-moisture" and "mozzarella", are one ingredient again.
- Headings with an emoji in front and an empty line under them keep their own list.

## [1.46.0] - 2027-01-02

Update the server first; the app then offers the same version by itself.

### Added
- **"Comment KEBAB and I'll send you the recipe":** such a video is now saved without its recipe, with a note of what to comment.
- **Paste the recipe** into a recipe you already saved (the ⋮ menu, or the button when it has no ingredients yet). Copy what they sent
  you, or the link in it, and it's put in order: ingredients, steps, servings and times. The video, photo, link, folders and stars stay.
  If a recipe was there already, Undo brings it back.

## [1.45.2] - 2027-01-02

Update the server first; the app then offers the same version by itself.

### Fixed
- **Several dishes in one post**, such as "1. Classic sandwich (2 pieces)", "2. Greek", "3. Italian": each now keeps its own list with
  every ingredient. They were read as one long list, of which most was lost. Save such a recipe again to get all of it.
- **Every ingredient that is written in a list under a post is kept**, dish by dish, also when the AI skips it.
- What is seen in a video is no longer taken for a heading or an ingredient when the post has the list.
- Calories and protein written under a post go to the notes.

## [1.45.1] - 2027-01-02

Update the server first; the app then offers the same version by itself.

### Fixed
- **Ingredients missing from a list in the caption:** a line like "•½ cup mayo" or "•Salt & pepper" was taken for a heading and
  dropped. Save such a recipe again to get all of it. What the AI leaves out of a written-out list is now put back too, and the log
  says so.

## [1.45.0] - 2027-01-02

Update the server first; the app then offers the same version by itself.

### Added
- **Logs with everything in them.** A change says what it was and what it is now ("favourite: no → yes", which ingredients were added
  or removed, which meal moved from when to when). A saved recipe also has the words under the post, what was said and shown in the
  video, which web pages were looked at and why one was or wasn't taken, what the AI answered, and the ingredients and steps as they
  were kept. Nutrition lists what every ingredient was counted as, with its weight and calories. The phone's and the browser's own
  logs say what changed too.
- **"Link in bio" on Provecho:** many creators keep their recipes there. A free one is taken. One that is locked for paying
  subscribers is read from the video instead, and the recipe says so, with the link to the full one.
- When Instagram doesn't show a profile, the same name is looked for on TikTok, Provecho, Linktree, Beacons and Stan.

### Fixed
- **Recipes from a web page:** the story above the recipe was sometimes read as ingredients.
- **Recipes from the creator's website** said they were partly read from the video's screen. They say which page they come from.
- **Nutrition finds more foods:** broth, breadcrumbs, mayo, chilli flakes, ground coriander, mint and seasoning mixes were left out.
- Printing from the phone left a false problem in the log.

## [1.44.1] - 2027-01-02

Update the server first; the app then offers the same version by itself.

### Fixed
- **Recipes on the creator's website:** the website is now also found when it's only said in the video or shown on the screen, and pages
  without recipe data are read by the AI. The dish is recognised by what is in it too, not only by its name.
- **Notes full of lone words:** subtitles that show the talk a word at a time were kept as notes. They are left out.
- **Cooking steps on a watch:** a Pixel Watch doesn't show silent messages, and these were silent. Each new step now gives a short buzz.

## [1.44.0] - 2027-01-02

Update the server first; the app then offers the same version by itself.

### Added
- **Home Screen widget:** tonight's dinner and your grocery list. Settings → This phone → **Home Screen widget**.
- **Nutrition for your day and week:** the meal plan adds up calories, protein and net carbs, with your own target.
- **Use it before it goes off:** tap a food under **What's at home?** and give it a date. Recipes that use it come first, and the
  reminder the evening before tells you, with a recipe to use it in.
- **Stars and your own photos** each time you cook something, and **Most stars** as an order.
- **Print or save as PDF:** a recipe as you see it, or a whole folder as a cookbook.
- **Cooking steps on your watch**, with **Next** and the step's timer, on any Wear OS watch. Nothing to install on it.
- **"Recipe on my website", "link in bio":** Dishstash looks on the creator's website for the dish and takes the full recipe from there,
  with the video.

### Changed
- What's at home is kept with your account, so the phone and the browser have the same list.

### Fixed
- **Diets know far more ingredients**, checked with 88,000 lines from real recipes. "Juice of half a lemon" counted as sugary juice and
  "serrano or jalapeño" wasn't known, so some recipes weren't keto that are. All saved recipes are sorted again after the update.
- A teaspoon or two of sugar or flour in a whole dish no longer rules out keto.

## [1.43.0] - 2027-01-01

Update the server first; the app then offers the same version by itself.

### Added
- **AI usage**, in Settings in the app and on the web page: how much AI you used in 7, 30 or 90 days, day by day, what it went on
  (reading recipes, nutrition, translations and more), which AI answered and how many tokens it took. With a daily limit you see
  what is left today: the bowl empties as you go.
- **The admin** sees the same for everyone together and for each person; also from **People** → ⋮ → **AI usage**.

Days from before this version show how much was used, not yet on what.

## [1.42.0] - 2027-01-01

Update the server first; the app then offers the same version by itself.

### Added
- **Settings → Updates:** which version this phone and your server have, a **Check for updates** button, and what happens when your
  server has a new one: **Tell me**, **Download on Wi-Fi, then ask**, or **Install automatically**.
- **A notification when there is an update**, also when Dishstash is closed: the phone asks your server a few times a day. The admin is
  also told when there is a newer version than the server has. Each comes once and without a sound; **Check automatically** turns it off.
- **Show what's new after an update** can be switched off.
- The phone's log says what each look for an update found.

### Changed
- The switch **Update by itself** is now **Install automatically** under Settings → Updates. If it was on, it stays on.
- The admin hears of a new version half an hour after it came out, no longer an hour.

### Fixed
- A short look at a video was marked as a problem in the log ("5 s of video took 5 s"), and so was the server noting it down.
- The version at the top of the GitHub page could be an old one.

## [1.41.1] - 2027-01-01

Update the server first; the app then offers the same version by itself.

### Fixed
- **Diets of recipes in another language.** Dishstash knew its foods in English and left a German or Spanish recipe to the AI's guess, so
  a doner of beef, spices and one onion wasn't keto. It now goes by what each ingredient is in English, and works out your saved recipes
  again when the server starts. Diets you picked yourself stay.
- A big recipe counted as one serving is no longer refused as keto when its carbs are next to nothing beside the meat.

## [1.41.0] - 2026-12-31

Update the server first. This version of the app has to be installed by hand once more; from then on it can update itself.

### Added
- **The app updates itself.** Once your server has a newer version, a card on the Recipes tab offers the same one: tap **Update**. It never
  gets ahead of your server.
- **Update by itself**, a switch on that card and under Settings → About: it downloads on Wi-Fi and installs while you're not using
  the app (Android 12 or newer).
- **Server update available:** the admin sees it when there is a newer version than the server has, in the app and on the web page. The
  server asks GitHub for that at most every six hours; `DISHSTASH_UPDATE_CHECK=false` turns it off.

## [1.40.0] - 2026-12-31

### Changed
- **Every recipe has the language switch** above its ingredients, steps and notes, also one that is in your own language: tap **Any
  language** and pick one of 18.

### Fixed
- **Calories are per serving everywhere.** For a recipe that doesn't say how many it serves, the top showed one serving and the button
  the whole recipe.

## [1.39.0] - 2026-12-31

Update the server first, then the app on every phone.

### Added
- **Cancel** on a recipe that is being saved, in the app and on the web page. The download and the listening stop, nothing is kept, and
  it doesn't count as an AI use.
- **What's new shows by itself, once, after every update**, in the app and on the web page. It's also under Settings → About, as before.

## [1.38.0] - 2026-12-31

From using it for real: a choppy video, a recipe in another language, and a log that didn't say why. And the four points of a sixth
audit. Update the server first, then the app on every phone.

### Added
- **A language switch right above the ingredients and steps**, such as **Deutsch | English**, in the app and on the web page. A recipe
  opens the way you last read it.
- **The log says how a video ran** when somebody watched it: whether it ran slow, how often it stopped to wait, how many pictures a
  browser skipped, and what kind of video it is.
- **The log says where the time went** when a recipe is saved, what kind of video was saved, which language the recipe is in, and which
  ingredients have no amount.
- **Translating, subtitles, nutrition and finding the steps in a video** are each one entry in the log with their steps, like saving a
  recipe, and say how they ended.

### Fixed
- **Videos with 50 or 60 pictures a second were choppy in the app** on some phones, Pixels above all, and looked like slow motion. They
  are shown by Android itself now (Android 12 and newer).
- **YouTube videos could be far bigger than the limit** when YouTube sends them in many small parts. They are measured now, and a
  download stops at the limit. The limit is 400 MB instead of 150.
- **Nutrition left out the main ingredient** when its exact name isn't in the food table, and showed far too few calories. It takes the
  nearest food now, and says so when there is none.
- **German spoons and packs** (EL, TL, Esslöffel, Packung, Scheiben and more) go with the amount.
- **Ingredient pictures** also show in a recipe in another language, once it has a translation or nutrition.
- **A translation made with your own AI of somebody else's recipe** stays on the screen.
- **The last three undo copies are the last three**, also when the clock was put back while the server was off. The message for a
  restore that can't go back names the backup to restore.
- **A grocery tick counts as arrived only when your server says so itself.** An answer from something in between doesn't take it away.
- **When the server asks for a pause**, what you tick meanwhile waits too.
- **Two grocery ticks that fail with one in between that works** don't hold up the rest.

## [1.37.0] - 2026-12-31

A fifth audit, of 1.36: four things put right. After that, restoring and grocery ticks were tested with everything going wrong at
random, which found some more. Update the server first, then the app on every phone.

### Fixed
- **Restoring a backup** counts as done from the moment the data is replaced. A problem with clearing up after that can't let old
  work write into the restored data any more, and doesn't say that the restore failed.
- **A restore that fails or is refused** doesn't cost you an older backup. An uploaded file only takes a place among the kept ones
  once it was restored, and so does the copy for undoing.
- **A grocery tick after the clock was put right** counts, also when an older tick was made with a clock that was ahead.
- **One grocery tick that gets no answer** doesn't hold up the others. It goes to the back and is tried again later.
- **On a Wi-Fi with a sign-in page of its own**, the web page took that page for an answer of the server, and a tick could be lost.
- **When the server is stopped in the middle of a backup**, the half-made copy is removed at the next start.
- **When the server's clock was put back**, a new backup could be the one that was removed for being the oldest.

### Changed
- When it isn't certain that a tick from before an update arrived, the list says **Check these on the list**.

## [1.36.0] - 2026-12-31

A fourth audit, of 1.35: five more things put right. Update the server first, then the app on every phone.

### Fixed
- **Two restores at once:** when the first is done, the second is refused, because whoever asked for it is signed out by then.
  Before, it silently replaced the first one.
- **Undoing a restore that fails** leaves the two weeks for kept sign-ins as they were. Before, they started again.
- **An old grocery tick in a browser that couldn't save** can't come back as the newest one after the page is opened again.
- **Two tabs of the web page** can't lose each other's grocery ticks. Each tick is saved by itself now.
- **Ticking without a connection on the phone** is saved at once. Before, a tick could be lost when the app was stopped within
  half a second. When the phone is too full to save it, the list tells you to keep the app open.

## [1.35.0] - 2026-12-31

A third audit, of 1.34: five more things put right. Update the server first, then the app on every phone.

### Fixed
- **Saving something while a backup is restored** can't get lost any more. What was saved just before is in the undo copy. Anything
  sent during the restore waits for a moment or is told to try again, and never says it was saved when it wasn't. Work that was
  still going on for the old data stops.
- **Grocery ticks that arrive late or twice** change nothing. Every tick has a number now, so on a bad connection an old one can't
  undo your newer one. When two people tick the same thing, the last tick to arrive counts.
- **Ticks from very old apps** could land on another item with the same number. The server only takes a tick that says exactly which
  item it's for.
- **A browser with no room left to save** could lose a grocery tick, or send the same one over and over. It's sent once now, and the
  page tells you to keep it open when a tick is waiting that it can't save.
- **Sign-ins kept for undoing a restore** go after two weeks, as promised. Another restore started the two weeks again, and with
  nightly backups switched off they never went.

### Good to know
- **An app from before 1.33 can't tick grocery items any more** and asks to be updated. Everything else in it still works.

## [1.34.0] - 2026-12-31

A second audit, of 1.33. Most of it had one cause: a deleted recipe, list item or account left its number free, and the next new
one got it. Numbers are now only ever given out once. Update the server and the app together.

### Fixed
- **Numbers are never used twice**, also not after restoring a backup. Work that was still under way for a deleted recipe can't end
  up on a new one any more: nutrition, steps and categories check that it's still the same recipe, and otherwise the AI's
  turn is given back.
- **A restore that fails changes nothing.** The server goes back to exactly how it was, with everyone's keys and their Instagram,
  TikTok and Facebook sign-ins. Before, those sign-ins could be deleted.
- **Undoing a restore** also brings back the Instagram, TikTok and Facebook sign-ins of people who weren't in the backup, for two weeks.
- **A recipe that was being imported during a restore** isn't saved for somebody else.
- **Switching between your own AI and the server's** at the moment a job starts can't mix the two up any more.
- **Grocery ticks arrive in the order you made them.** Without a connection, or with a slow one, an older tick could undo a newer one.
- **An amount that isn't known isn't hidden:** "1 cup rice" from one recipe and "rice" from another are two rows, whichever was
  added first. Before, one order gave a single row of 1 cup.
- **Shopping for:** a new recipe isn't mistaken for a deleted one that was on the list.
- **Shared lists:** every change shows up for the others, also two in the same instant and a new name or photo.

### Good to know
- Ticks made without a connection in a version before 1.33, and not sent yet, don't say for certain which item they were for. They
  aren't guessed: the list shows their names once and asks you to tick them again.

## [1.33.0] - 2026-12-31

An audit of 1.32: thirteen things put right, most of them in restoring backups and shared grocery lists. Update the server and the
app together.

### Fixed
- **Restoring a backup** could give one person's own AI key, storage or Instagram sign-in to somebody else, when an account had been
  deleted and a new one made since. They now stay with the account they belong to, and you're told who has to connect theirs again.
- **Two restores or backups in the same minute** used the same file, so the first undo copy was lost. Each has its own now. Older
  backups are still listed and can be restored.
- **Subtitles, steps and nutrition** asked for with the server's AI aren't made with your own if you switch while they wait. Before,
  what your own AI wrote could be shown to the others.
- **A tick made without a connection** can't land on another item any more, when the one you ticked was deleted meanwhile. And it isn't
  lost when the server is in trouble for a moment: it's sent again until the server has it.
- **Two people adding to a list at once**: both amounts count. A tick and a changed amount at the same moment both stay.
- **A recipe or list changed twice within a second** is up to date on every phone.
- **A deleted video's words** are deleted with it, also when its steps were being looked for at that moment.
- **Subtitles** stop asking when the recipe is gone or the server stays away, and say so. In very long videos they go to the end.
- **Old grocery lists**: "rice" from two recipes is one row in the right aisle, whichever was added first.
- **Shopping for**: a new dish has its photo also when its ingredients were on the list already, and lists for more than 40 dishes know
  them all.

### Good to know
- After the update every phone and browser fetches its copy of your recipes once more.

## [1.32.0] - 2026-12-31

Subtitles for your recipe videos, in your language. Update the server and the app together.

### Added
- **Subtitles.** Play a recipe's video, tap **Subtitles** and pick a language: what is said appears under the picture, in time with the
  video. In any of 18 languages, or as spoken, for watching without sound. Also when you look at one step with **See it**, and on
  the web page.
- They are made once, by your server and your AI, and then kept. The language you picked comes by itself with the next video that
  has it.

### Changed
- What the server heard in a video is kept, so finding the steps in it later doesn't listen to it again.

## [1.31.1] - 2026-12-30

The guide caught up with the last few versions, in the app, on the web page and in the wiki.

### Changed
- **Logs** shows an opened recipe with its steps, and the list of common problems explains what to do when the AI didn't answer or a
  restart cut something off.
- **Save recipes** says how foods said as a joke are written, and where to see how a recipe was read.

## [1.31.0] - 2026-12-30

A new log, one you can read. Update the server and the app together.

### Added
- **Saving a recipe is one entry** in Settings → Logs, with how it went: Saved, Check it, Already saved or Not saved, and why. Tap it
  for every step on the way and how many seconds in it was. **Copy this one** copies just that, to send to whoever helps you.
- **Search** in the app's log, as on the web page, and a filter for saved recipes only.

### Changed
- The server's log is still there after an update or a restart. Before, the screen started empty each time.
- Reasons come first and in plain words: "Claude gave no answer within 160 seconds" instead of "ReadTimeout".
- **Problems** shows what really went wrong. A recipe that was saved after a second try isn't there any more; one that was saved
  without its video or without ingredients is.

- What the server is (AIs, disk, versions) is one line above the log until you tap it, and the lines the web server writes at every
  start are gone.

### Fixed
- The log said "read by the AI" when the AI had only looked at the video and simple rules had read the recipe. (#2)

## [1.30.2] - 2026-12-29

Ingredients read from a video are written the way you'd write them. Update the server and the app together.

### Fixed
- **Joke names.** "Wash your sister sauce", said in a video, is now saved as Worcestershire sauce, and the AI is told to do the same
  with other foods that are clearly misheard or said as a joke. Recipes you saved before keep their words; edit them, or delete
  them and save the link again.
- **Blocks, dashes, bags and boxes** belong to the amount: "1 block" of softened cream cheese, instead of 1 of "block softened cream
  cheese". So do bottles, tubs, cartons, loaves and a few more, also after a weight, as in "340 g bag".
- The grocery list leaves them out of the name too: cream cheese, 1 block.

## [1.30.1] - 2026-12-29

Two problems with importing videos, both reported on GitHub. Update the server; the app is unchanged.

### Fixed
- **A recipe without ingredients.** When the AI didn't answer, a spoken recipe could be saved with its steps only, and saving the
  link again just said it was already there. Now a cloud AI that doesn't answer is asked once more. If it still doesn't, nothing is
  saved and the import says so, or, when the caption has the ingredients, the recipe is saved with a note to check it. (#2)
- **Facebook Reels without their video.** Facebook sometimes leaves the video out of its page. Dishstash now gets it from
  Facebook's own player instead, so a recipe that is only spoken can be read. (#1)

## [1.30.0] - 2026-12-29

The grocery list says what to buy, and what it is for. Update the server and the app together.

### Added
- **Shopping for:** the dishes on your grocery list are on top of it, with their photo and how much is still to buy. Tap one to
  see only what that dish needs; something two dishes share says so. In the app and on the web page.

### Changed
- **Plain names on the list.** A recipe's "2 cups cooked rice" goes on as rice, "freshly squeezed lemon juice" as lemon juice, and
  saffron steeped in water simply as saffron. Recipes written in a right-to-left script get the English name too, so the same food
  from two recipes is one line. What you type yourself stays as you typed it.
- Those foods now land in their aisle instead of under Other. What recipes had put on your lists already is tidied up once, when
  the server starts.

### Fixed
- The amount no longer jumps to the other side of a name that is read from the right.

## [1.29.0] - 2026-12-29

The whole guide is now inside Dishstash, in the app and on the web page. Update the server and the app together.

### Added
- **Settings → Guide:** every page of the wiki, with a search through all of it. It comes with the version you have installed and
  opens without internet; only its pictures need a connection.
- **A question mark** on Smart import, Storage, My storage, People, Backups and Logs opens the guide where it explains that screen.
- Commands in the guide have a **Copy** button.

### Fixed
- A link in the guide's list of common problems led nowhere.

## [1.28.4] - 2026-12-29

A fourth check-up. Files from Dishstash, Paprika, Mealie and Tandoor are now tested too, each with every single part of it
wrong, whenever a new version is made.

### Fixed
- **Importing recipes:** one odd thing in a file no longer stops the whole import. The rest comes in, and when nothing can be
  read, it says so in plain words. A zip with a password says that too.
- **Restoring a backup:** the file is checked completely, with a copy, before anything on the server is replaced.
- **A recipe with half an emoji in it opens.** Cutting a long text in the middle of one could make a recipe impossible to open.
- A request the server refuses leaves nothing behind. A recipe or a storage limit could be saved although it said no.
- Cooking on the web page no longer asks for an AI voice again and again when none of your AIs has one.

## [1.28.3] - 2026-12-29

A third check-up. Every address of the server is now tested by itself with thousands of wrong values, and as someone who
shouldn't get in, each time a new version is made.

### Security
- Someone in a shared folder who uses their own AI can't put what it says on your recipe any more. They can save a copy.

### Fixed
- **OneDrive and Dropbox stay connected.** Two photos or videos asked for at the same moment could make the service close the
  sign-in.
- **An AI use is given back when the AI fails**: for nutrition, the steps in a video and reading aloud too, and around midnight.
- **Hands-free in the app:** when the AI voice fails once, the phone's own voice takes over and the AI voice comes back later.
  Before, it stayed away until you left the recipe.
- A copy of someone's recipe no longer counts the video in their own cloud storage against your space.
- Wrong or damaged data sent to the server is refused with a clear answer, instead of an error or a recipe without its steps.
- The same link shared twice at once is saved once, and so is a copy tapped twice.
- After the server was updated, the app keeps its offline copy again without being restarted.
- The recipe list and the People page ask the server's database far less, which helps with thousands of recipes.

## [1.28.2] - 2026-12-29

A second check-up, and what it found put right. Update the server and the app together.

### Security
- **Only the person who saved a recipe can make a public link to it.** Someone you share a folder with can save a copy and
  share that. A link you made yourself can still be passed on.
- An import file made to keep the server busy or fill its disk is stopped sooner.

### Changed
- **Much faster with ingredients.** Adding a recipe or a whole week to a long grocery list is about 30 times quicker.
- Nutrition of a recipe in a shared folder can be worked out by anyone the first time. Working it out again is up to its owner.

### Fixed
- **Hands-free: after "ask", a command is a command again.** "Stop listening" or "timer five minutes" went to the AI as a
  question.
- Cooking a translated recipe on the web page no longer waits forever when the translation fails. It says why, and you can
  try again or cook it as written.
- On the web page, a step the AI voice couldn't read once is tried again the next time.
- Two recipes saved at the same moment can no longer both use the last AI use of the day.

## [1.28.1] - 2026-12-28

### Changed
- **Only the owner of a shared folder or grocery list can invite people** to it. Everyone in it can still see it and
  add to it. Invite links made by anyone else have stopped working.

## [1.28.0] - 2026-12-28

A check-up of the whole of Dishstash by a second pair of eyes, and everything it found put right. Update the server and the
app together.

### Security
- **Links ask first.** A link that joins a folder or a list, or saves a shared recipe, now says whose it is and waits for
  your yes. So does connecting a Google Drive, Dropbox or OneDrive account.
- **Signing out leaves nothing behind.** Recipes, photos, names and the Instagram, TikTok and Facebook sign-ins on that phone
  or in that browser are gone.
- **Passwords are typed as dots**, with an eye to show them, and the keyboard no longer learns them.
- **Taking someone out of a folder or a list** also ends its old invite links.
- The server is stricter about which files, addresses and web pages it opens, and its database and backups can only be read by
  the server itself.
- Nothing from the app goes into the phone's own cloud backup, and links and codes that let someone in are hidden in the logs.

### Changed
- **Someone else's recipe in your folder is now your own copy**, so it stays when they delete or change theirs.
- **An import or a restore goes in whole or not at all.** If something stops it halfway, nothing is half done.
- The export link works for an hour, so a download that broke off can carry on.
- The week's meal plan opens without a connection too.
- With hundreds of recipes, the web page is several times quicker to scroll and to sort.

### Fixed
- The app no longer waits forever at the start on a hotel's or a shop's Wi-Fi that wants you to sign in first.
- Closing a step's video while you cook no longer lets the screen fall asleep.
- Tapping a video without a connection says so, instead of a black screen.
- The grocery list no longer jumps back when you tick several things quickly.
- An AI use is given back when the AI didn't answer, and two taps at the same moment count as they should.
- Recipes nobody shares with you any more no longer show in your meal plan.
- Moving videos and photos to or from the cloud never removes a file before its copy has arrived.
- A recipe shared to Dishstash while it was still opening is no longer missed.

## [1.27.0] - 2026-12-28

### Added
- **Ask while you cook.** Tap **Ask** on any step ("can I use yogurt instead?", "how do I know it's done?") and your AI
  answers in a few sentences, with the recipe, your amounts and the step in front of it. Hands-free, say "ask" and your
  question, and the answer is read aloud.
- **Always at home.** Salt, pepper, oil and water, and whatever you add, stay off your grocery list when you add a recipe or
  a whole week, and never count as missing in What can I cook. The message says what was left off, and an ingredient you
  tick yourself still goes on. It's in the menu of the grocery list and in Settings.
- **The evening before.** The plan shows what has to be soaked, marinated overnight or taken out of the freezer, and a
  reminder tells you in the evening, at the time you pick. On an iPhone, put Dishstash on the home screen first.
- **Bring your recipes from Paprika, Mealie or Tandoor**, with their photos, times and notes. Paprika's and Mealie's
  categories become folders. Settings, **Import recipes**.
- All four are in the app and in the browser.

### Changed
- Salt, pepper, oil and water no longer go on the grocery list by themselves. Take them off **Always at home** to have them
  back.
- The app needs the server of this version for these.

## [1.26.0] - 2026-12-28

### Added
- **Plan my week**, on the Plan page. Pick the days, the meals, a diet and how long you want to cook, or just type it
  ("something light on Monday, eating out Friday"), and Dishstash fills the week from your own recipes. It looks for dishes
  that share fresh ingredients, so you buy less, and says which. Swap or take out any of them, then put them all on your
  plan, and the ingredients on your grocery list. An AI makes the best weeks; without one, simple rules do it.
- **See a step in the video.** Steps have a **See it** button that plays just that bit of the video, over and over, in the
  recipe and in cooking mode. New recipes with a video get it by themselves; for the ones you have, tap **Find each step in
  the video** under Steps. It needs an AI.
- Both are in the app and in the browser.

### Changed
- The app needs the server of this version for these two.

## [1.25.0] - 2026-12-28

### Added
- **Everything in the browser.** All settings are on the web page now, so someone with an iPhone can use Dishstash fully,
  and you can run the server from a computer: smart import and its AIs, people and limits, server storage, your own
  storage, backups, export and import, and what's new.
- **Logs in the browser**, with search: the server's, and one of what the browser itself did (the connection, timers, what
  hands-free heard, errors). Copy or save them; keys and passwords are hidden.
- **Without internet:** recipes, folders, the plan and grocery lists open with no signal, and ticks are sent when the
  connection is back. Signing out removes the copy from that device.
- **Timers that ring with the page closed**, once you allow notifications. On an iPhone, put Dishstash on the home screen
  first.
- **Hands-free in the browser:** say next, back, repeat, ingredients, timer or stop, with the same words as in the app.
- A tip on the iPhone for putting Dishstash on the home screen, a **Paste** button when saving, and steps for saving straight
  from Instagram's Share button.
- Sign in to Instagram, TikTok or Facebook from a computer with a cookies file; only that site's part is kept.

### Changed
- These need your server's https address: use without internet, hands-free and timers with the page closed.

## [1.24.0] - 2026-12-27

### Added
- **Dishstash in the browser.** Open your server's address on a computer, a tablet or an iPhone and sign in with the same
  username and password: your recipes with their videos, folders, meal plan and grocery lists, laid out for the screen
  you're on. On Unraid it opens with the WebUI button.
- Save from there too: paste a link anywhere on the page, or drop in photos of a cookbook page.
- Cook from there: one big step at a time, with timers, read-aloud and the arrow keys.
- Drag meals to another day in the week's plan.
- Add it to an iPhone's or tablet's home screen and it opens like an app.
- Invites and shared recipes can be opened in the browser, without the app.

### Changed
- The page a shared recipe opens on has the look of the app.

### Security
- Other websites can't use your sign-in to change anything on your server, and can't show its pages inside theirs.

## [1.23.2] - 2026-12-27

### Changed
- New sample recipes in the pictures on the GitHub page and in the guide, and one about nutrition.

## [1.23.1] - 2026-12-27

### Fixed
- An advert in a post's description ("Inside you'll get: 50 recipes made for two…") was saved as the ingredients, and the
  ones on the video's screen were left out. Adverts are now recognised and dropped, and the screen counts.
- The import card says so when no AI could look at the video.
- The server's log no longer says "Nothing logged yet" while it's loading or the server can't be reached.

## [1.23.0] - 2026-12-27

### Added
- **Recipes that are only in the video.** When the description doesn't have the whole recipe, your AI now looks at the
  video too: the words on the screen ("2 tbsp paprika") and what the cook does. Together with the description and what's
  said, that becomes the recipe. An amount nobody gives is left out, never guessed. Works with Gemini, ChatGPT, Claude,
  and Ollama models that can see.
- The import card says when part of a recipe was read from the screen, so you can check the amounts.

### Changed
- The switch **Listen to videos** in Settings → Smart import is now **Read videos**, for the talk and the screen.

## [1.22.0] - 2026-12-27

### Changed
- **Made for hundreds of recipes.** The first page shows the few you saved last, and **See all** opens the rest.
- **All recipes** is in order of name, with the kinds of dishes on top. Hold the handle at the right edge and drag: the
  letter shows where you are, so any of a thousand recipes is a second away. A long kind of dish or diet has the handle too.
- The big photo is out of focus behind the recipe's name, so words written on it don't get in the way.

## [1.21.1] - 2026-12-27

### Fixed
- "Mediterranean" in the Folders tab no longer breaks in two.

## [1.21.0] - 2026-12-27

### Added
- **Seven more diets.** **Keto carnivore**: meat, fish or eggs with only a little onion, garlic, herbs, lemon or oil, so
  grilled kebabs and skewers have a place. Also **low calorie** (400 kcal or less for a meal, once you've tapped Nutrition),
  **paleo**, **pescatarian**, **egg free**, **nut free** and **no pork or alcohol**.
- Your saved recipes are sorted into them when the server starts. The ones your AI helped with are shown to it once more.
- The gluten, dairy, egg and nut free lists remind you to check the label.

### Changed
- The big photo on the first page leaves more room for the list, and its name is easier to read.
- A folder shows one photo on its cover instead of four.

## [1.20.0] - 2026-12-27

### Changed
- **A new first page.** Your latest recipe fills the top of the screen. Under it are the search, one filter button, and a
  plain list: a small photo, the name, and how long it takes.
- **New pictures** on the GitHub page and in the guide, each showing one thing the app does.

## [1.19.0] - 2026-12-27

### Changed
- **A calmer first page.** One search, two small buttons (**What's at home?** and **Filter**), your latest save large, and
  then all the others, each shown once.
- **Filter** has everything that was spread over the page: favourites, with video, 30 minutes or less, where a recipe was
  saved from, and the order. The button says what's picked.
- Recipe cards everywhere are the photo with its name underneath, without boxes and labels on the picture. A small play
  mark means the video is kept; where a recipe came from is on its own page.

## [1.18.0] - 2026-12-27

### Added
- **Mediterranean** among the diets: vegetables with olive oil, fish, beans or nuts, and no red meat, butter, cream or
  added sugar.

## [1.17.1] - 2026-12-27

### Fixed
- **Garlic bread isn't keto.** A recipe with flour, sugar or rice in it was called keto when one small piece had few
  carbs; the carbs now also have to be a small part of the calories. And a bread, pizza, pasta or rice dish whose flour
  or rice didn't make it into the ingredients is no longer called keto or gluten free.
- Saved recipes are checked again when the server starts; what you picked yourself stays.

### Changed
- All eight diets always show in the Folders tab, also the empty ones, and an empty one says what fits it.

## [1.17.0] - 2026-12-27

### Changed
- **The Folders tab has everything in one place:** your own folders with **New folder**, then your recipes **By dish** and
  **By diet**, which fill themselves. The rows for those are gone from the top of the Recipes tab.
- Open a dish and narrow it down by diet, or open a diet and narrow it down by dish.

## [1.16.0] - 2026-12-27

### Added
- **Diets, by themselves.** Every recipe says which diets it fits: carnivore, keto, low carb, high protein, vegetarian,
  vegan, gluten free, dairy free. They have their own row on the Recipes tab and work together with the categories, so
  Keto and Sauces shows your keto sauces. Recipes you already saved get theirs too.
- They come from the ingredients, and from the nutrition numbers once you've asked for those. Tap the diets on a recipe
  to change them; what you pick stays.

### Fixed
- **Instagram videos** were left out when Instagram didn't say how long they are: the server took them for longer than
  30 minutes. They're saved now.
- A post with pictures and a video saves the video, wherever it stands among the pictures.
- A recipe saved without its video says which it was: too long, too big, or no video in the post.

## [1.15.0] - 2026-12-27

### Added
- **Categories, by themselves.** Every recipe is sorted into the kind of dish it is: rice, kebabs, stews, pizza, breads,
  sauces, cakes and more, 20 in all. They're a row at the top of the Recipes tab with how many each has; tap one to see
  only those. Recipes you already saved are sorted too. The AI that reads a new recipe picks its category; without an AI
  the title does, in several languages.
- The category is on the recipe page: tap it to pick another. What you pick stays.

## [1.14.2] - 2026-12-27

### Fixed
- **Hands-free listens all the time**, also while a step is being read or fetched. Before, "next" or "back" said during
  the reading was lost and had to be said again. Reading stops the moment a command is heard.
- **"Timer" on a step without a time** asks "How many minutes?" and starts the timer you answer with, instead of saying
  the step has no time in it. "Timer ten minutes" works in one go, and the time is said back.
- Words that sound like a command ("necks" for "next") and the phone's second guesses count too.

### Added
- "Stop the timer" by voice.
- Times written in words ("twenty-five minutes") get a timer button.
- **Much fuller logs.** Every line can have details under it: which recipe by name, how long it took, from which phone,
  why a request was refused, what an AI was asked for and how much it read, what came out of an import, everything
  hands-free heard and what it took it for, and each timer. Above the log: versions, phone, network, AIs, storage and
  free disk space, which go along when you share it. The phone keeps 1,000 lines instead of 400.

## [1.14.1] - 2026-12-27

### Added
- **A natural voice for hands-free cooking**, read by ChatGPT or Google Gemini, whichever is switched on in Smart
  import, in the recipe's language. Each step is read once and kept, and reading a whole recipe is one
  AI use. With neither (Claude and Ollama have no voice), the phone's best voice is used instead of its default one.
- **Set a timer** is always there in cooking mode, for any time, also on steps that don't say how long.
- Timer buttons in the recipe's **Steps** tab, and running timers show on the recipe page.

## [1.14.0] - 2026-12-27

### Added
- **Works without internet.** Your recipes and grocery lists are kept on the phone and open with no signal or with the
  server off. Ticks you make on a list are sent when you're back online.
- **Timers in cooking mode.** A step with a time in it gets a Start button; the timer rings with the app closed too.
- **Hands-free cooking.** The microphone in cooking mode reads each step aloud and listens for "next", "back",
  "repeat", "timer", "ingredients" and "stop".
- **What can I cook?** on the Recipes tab: type what's at home and see which recipes fit, fewest missing first. One
  tap puts what's missing on your grocery list.
- **Translate** on a recipe: read it in any of 18 languages. The original stays as it is.
- **Favourites, "I cooked it" and your own note** on every recipe, seen only by you, with a Favourites button and a
  Most cooked order on the Recipes tab.

## [1.13.7] - 2026-12-27

### Fixed
- **YouTube videos** are saved with the recipe again. YouTube keeps a video's picture and sound in separate files
  and the server only took ready-made ones; it now joins the two, up to 1080p within the size limit.
- The server has the helper program (Deno) that YouTube downloads need.

## [1.13.6] - 2026-12-27

### Fixed
- **TikTok imports**: the server told TikTok it was an Android phone, and TikTok gives phones a page without the
  video in it ("Video not available, status code 0"). It now asks as a desktop browser.
- When TikTok refuses a post to your saved sign-in, the import tries again without it.

## [1.13.5] - 2026-12-26

### Fixed
- **TikTok imports**: the server now makes its requests look like a real browser's, as TikTok expects. Without
  that, TikTok answered "Video not available" and the import failed.
- A post that couldn't be read now says what the site answered, instead of "has no caption to read the recipe
  from".
- A recipe saved without its video now says why on the import, for example "Saved without its TikTok video: the
  download failed: …".

### Added
- The phone log says how each import ended: what was saved, saved without its video and why, or why it failed.

## [1.13.4] - 2026-12-20

### Fixed
- The phone log no longer fills with "can't reach the server" and "the phone had no working internet" while
  Dishstash is behind another app (the browser during a sign-in, or the app you share the log to). The phone cuts
  a background app's internet, and the grocery list, imports, nutrition, the server log and sign-in waits kept
  asking the server anyway. They now wait until you're back, and look again straight away.

### Added
- The phone log says when Dishstash went to the background and when you came back.

## [1.13.3] - 2026-12-20

### Fixed
- Opening an invite or shared-recipe link no longer logs a crash: the app opened the link itself, and Android's
  link handling also tried to open it as a page the app doesn't have.

## [1.13.2] - 2026-12-20

### Added
- **A limit for your own storage** (Settings → My storage → Limit): the most Dishstash may put in your own Google
  Drive, Dropbox or OneDrive, so it leaves room for the rest of your account. Past it, new videos and photos stay on
  the server, and My storage says so. Type 0 for no limit.

## [1.13.1] - 2026-12-20

### Added
- Every server has a home page and a privacy policy (its address, and its address with /privacy on the end): Google
  only lets a sign-in app be published with both. The Google Drive setup steps say where to put them.

## [1.13.0] - 2026-12-20

### Added
- **Google Drive, Dropbox and OneDrive** for videos and photos. The admin can keep everyone's in one of them
  (Settings → Storage), as well as in Backblaze B2 or Cloudflare R2.
- **My storage** (Settings → My storage): anyone can connect their own Google Drive, Dropbox or OneDrive for their
  own recipes' videos and photos. It comes first for their recipes, doesn't count toward the storage limit the
  admin set, shows how full the account is, and can move their files up or bring them back.
- **Sign-in apps** (Settings → Storage): the one-time setup the server needs for each of the three, with the steps
  and the server's own address to copy. People sign in on the service's own page in the browser; Dishstash only
  uses its own folder in their account and keeps a lasting sign-in, never a password.
- Server backups go to Google Drive, Dropbox or OneDrive too when that is the server's storage.

### Changed
- Backups never hold the Google Drive, Dropbox or OneDrive sign-ins, or the sign-in apps' secrets; a restore keeps
  the ones the server has.
- Deleting a person empties their own storage of Dishstash's files; anything someone else still uses comes back
  to the server first.

## [1.12.0] - 2026-12-20

### Fixed
- **Amounts in the steps follow your units and servings.** "Brown 5 pounds of ground beef" reads "2.25 kg" in
  Metric, and doubling the servings doubles it in the steps too, on the recipe page and in cooking mode.
  Only weights and volumes change: "cut into 4 pieces" and
  "cook for 10 minutes" stay as written.
- **Nutrition follows the servings you picked.** The card says how many servings you're cooking and the calories
  for all of them; per serving stays the same, because the ingredients grow with the servings. A recipe without
  servings shows the whole recipe times the amount you picked, and "Ingredient by ingredient" shows the scaled
  amounts in your units.
- A scaled amount reads right in the singular and plural: "1 pound" doubled is "2 pounds", half of "2 cups" is
  "1 cup".

## [1.11.1] - 2026-12-19

### Changed
- About shows the developer as Armin (ICHlMOKU).

## [1.11.0] - 2026-12-19

### Added
- **About Dishstash** (Settings → About): who made it, **What's new** with every version and
  what changed in it, the guide, **Report a problem** (opens GitHub), licences, and the app's and the server's
  versions.

### Changed
- The app is signed with its own release key from this version. Coming from an older build, uninstall the old
  app once and install this one; your recipes are on the server and come straight back.

## [1.10.0] - 2026-12-19

Security, after a review of the whole app and server.

### Changed
- **The app's own signing key.** Builds are signed with a release key made once by GitHub Actions and kept only
  encrypted (with a passphrase in the owner's GitHub secret and password manager); each APK's certificate is
  checked before it is published. The old key sat in a build cache that GitHub empties after a week unused.
  Switching keys means uninstalling the old app once and installing this one (recipes are on the server).
- **Imports only open the public internet.** Recipe pages, their photos and videos are fetched only from public
  addresses, checked when each connection is made and at every redirect (never the server's own machine or the
  home network), with time and size limits. The video downloader only uses each site's own reader.
- **Instagram, TikTok and Facebook sign-ins are per person.** Anyone can sign the server in to their own
  accounts in Smart import; imports use the sign-in of the person importing. Others import public posts only,
  unless the admin switches on **Let others use my sign-ins**; then the import says whose sign-in it used.
- **Photos and videos are private.** Their addresses carry a grant from the server (good for one to two weeks,
  renewed whenever the app loads recipes) or the recipe's live share link (stops the moment sharing is off).
  They're sent so a browser can never run them as a page, and an imported "video" must really be one.
- **Backups hold no secrets.** No sessions, AI keys, storage secret or media key in backup files; a restore signs
  everyone out and keeps this server's current keys. Download links work once.
- **Limits on what's sent.** Size ceilings checked as uploads arrive, archives checked before unpacking (no
  zip bombs, room on the disk, each person's storage limit), and at most 5 imports waiting per person.
- **First setup needs the setup code** the server shows in its log (or setup-code.txt in its data folder), and
  the first account is claimed in one step. Sign-in limits per account and per address; forwarded addresses
  are believed only from proxies on this machine or the local network (TRUSTED_PROXIES to change).
- **A temporary password only lets you change it**: the server refuses everything else until you do.
- **Phone sign-in.** https by default; plain http only for home-network addresses, with a warning. The sign-in
  is kept encrypted with Android Keystore (moved there from older versions). Sessions end after 2 months
  unused or 6 months in all; the server keeps only fingerprints of them. **Signed-in phones** (Settings) lists
  each phone and signs out any of them.

## [1.9.0] - 2026-12-18

### Added
- **Choose your own password**: someone signing in with a password the admin made (a new account, or a reset)
  is asked for their own before anything else. It can't be the same as the one they were given.
- **Settings follow your account**: units are kept on the server too, so a reinstall or another phone gets
  them back when you sign in.
- **Export my recipes** (Settings → Recipes): one file with all your recipes, their photos, your folders,
  grocery lists and settings, videos if you want them, downloaded by the phone's browser. **Import recipes**
  loads it back, on this server or another; recipes you already have are skipped, so nothing doubles up.
- **Backups** (admin, Settings): the server copies its database every night after 3 am and keeps the last 7,
  plus a copy before every restore. With cloud storage connected each copy goes there too, so a dead disk
  loses nothing: a new server connected to the same storage lists them and can restore them. **Back up now**,
  **Restore** (the server goes back to that copy; the current state is backed up first), **Download** a copy
  to the phone, and **Restore from a file**. Photos and videos are files, not part of these backups.

## [1.8.1] - 2026-12-18

### Changed
- Who may use the admin's AI is now set per person: People → tap a person → **Can use my AI**. Off: their
  recipes are read without AI (the import says why) until they add their own keys; People shows "Your AI off".
  The one switch for everyone in Smart import is gone (if it was off, it is now off for each person).

### Added
- The server log has one line for everything anyone changes, with their name ("Alex deleted recipe 12"), and
  every import: who it was for, whether the AI read it, whether the video was kept, and why one failed. Failed
  sign-ins (never the password), limits used up, AI turned off for someone, and each file moved to or deleted
  from cloud storage are logged too.
- The phone's log has one line for everything you change from the phone ("Edited recipe 7", "Units: Metric",
  "Connected cloud storage"), and when you connect to or leave a server. What you type is never logged.

## [1.8.0] - 2026-12-18

### Added
- Your own AI keys: everyone can open Settings → Smart import. The admin sets up the server's AIs as before;
  anyone else picks **Server's AI** or **My own keys** (the same Gemini, ChatGPT, Claude and Ollama cards). Their
  keys are kept apart from the admin's and only they can change them. On their own keys the admin's daily AI
  limit doesn't apply; People shows "(own keys)". A person's own Ollama has to be reachable over the internet —
  the server never calls addresses on its own home network for someone else.
- **Share my AI with everyone** (admin, Smart import): turn it off and people on the server's AI get recipes
  read without AI (the import says why), until they add their own keys.
- Cloud storage for videos and photos (admin, Settings → Storage): Backblaze B2, Cloudflare R2 or any other
  S3 storage. Connecting tests the bucket first (a file is written, read back and deleted). New videos and
  photos are saved on the server, then moved up in the background; the app plays them straight from the cloud
  through short-lived links. A limit (10 GB unless changed, the free amount of both) is never passed: when it is
  full, new files stay on the server. At 80% the admin sees a warning in Settings. Everything on the server can
  be moved up, and everything in the cloud brought back, with one button. The recipes always stay on the server.
- **Remove video** on a recipe's menu: frees the space (on the server or in the cloud) and keeps the recipe.

### Fixed
- Deleting a person now also deletes the photos and videos only they used.

## [1.7.0] - 2026-12-18

### Added
- Limits per person, set by the admin in People (tap a person, or their menu → Set limits): AI uses per day
  and storage in GB. Both start as no limit, and the admin is never limited.
  - One AI use is one recipe read by the AI (listening to its video included), one nutrition estimate (also
    the one that weighs ingredients for grams) or one Make it cheaper. Over the day's limit, recipes are
    still saved but read without AI, and the import says so; nutrition and Make it cheaper say the limit is
    used up. The count starts again at midnight, server time.
  - Storage counts the person's recipe videos and photos. When it is full, new recipes are still saved,
    without their video, and the import says so.
  - Each person in People shows what they used, like "12 of 50 AI today · 320 MB of 1 GB".

## [1.6.6] - 2026-12-18

### Added
- The phone's log writes a line each time Android changes the network it uses: Wi-Fi or mobile data, whether
  the internet works through it, the Wi-Fi signal (strong, good, weak, very weak, in dBm), an app routing
  traffic such as an adblocker, the DNS servers and Private DNS, and when the network is lost. Together with
  the look-up check from 1.6.4, a dropped connection shows what dropped.

## [1.6.5] - 2026-12-18

### Fixed
- A copied or shared log starts with the newest line, like the screen. Apps that cut long messages short were
  keeping the oldest hours and dropping the newest.

## [1.6.4] - 2026-12-18

### Added
- When the phone can't look up the server's name, the phone's log now says why, in one line (at most every two
  minutes): the network (Wi-Fi, mobile data, or an app such as an adblocker routing traffic), whether a second
  try worked, whether other names (cloudflare.com) could be looked up, what Cloudflare's public DNS says the
  name points to, and the verdict: the network's DNS failed for this name, the network's DNS was down, the
  domain's record was missing, or there was no internet.

## [1.6.3] - 2026-12-18

### Changed
- **US now means ounces**, the way Metric means grams: weights in oz and lb, liquids in fl oz, and spoons and
  cups of anything that can be weighed in ounces ("1 cup flour" → "4½ oz").
  It used to turn grams into cups and spoons and leave spoons alone, which looked like it did nothing.

## [1.6.2] - 2026-12-18

### Added
- An **As written / Metric / US** switch above the ingredients on every recipe: one tap changes every amount
  there and then (and is remembered, like Settings → Units). When a recipe has no weights yet and an AI is on,
  the ingredients are weighed in the background, so teaspoons and cups of anything show in grams.
- Herbs and spices are weighed too (oregano, thyme, saffron, sumac, chilli flakes, curry powder…).

## [1.6.1] - 2026-12-18

### Fixed
- The servings buttons and Units now change ingredient lines in more languages, in their own digits and words. A line
  with two amounts in it is left as written.

### Fixed (server)
- Listening to videos failed on every post since the server image picked up PyAV 19 ("open() got an
  unexpected keyword argument 'metadata_errors'"); PyAV is held below 19 until faster-whisper catches up.
- A named ingredient group keeps its name; only a plain "Ingredients" heading has none.
- Headings about cooking time and temperature are read as method, not as ingredients.
- The AI writes every ingredient with its amount first.

## [1.6.0] - 2026-12-18

### Added
- Units, in Settings: show amounts as the recipe wrote them, in metric (g, kg, ml, L) or in US measures (oz, lb,
  cups, tbsp, tsp). Weights and liquids convert directly; cups and spoons of common ingredients (flour, sugar,
  butter, rice, spices and more) become grams and back, and anything else becomes grams when the nutrition
  estimate has weighed it. Oven temperatures in the steps switch between °C and °F. Works with the servings
  buttons, on the recipe page and in cooking mode. Only the display changes; the saved recipe stays as written.
- Without AI, recipes in Spanish, French, German, Italian, Portuguese, Turkish and other languages are read: their
  ingredient, method and tips headings, their measures (cucharada, cuillère à soupe, EL, cucchiaio, colher de
  sopa, yemek kaşığı…) and their servings ("para 4 personas", "4 kişilik").

### Fixed (server)
- Adding a recipe in some languages to the grocery list added one row instead of one per ingredient. Names in any
  language now match only themselves.
- Amounts written after the name, and shortened spoons, are read as amounts on the grocery list.
- A caption whose ingredient heading has a number ("Ingredients for 8 people:") lost its whole ingredient list, and the
  sections of its tips were read as the recipe. The numbered heading is now recognised and also sets the servings.

## [1.5.0] - 2026-12-18

### Added
- Test your server's address before connecting. The first screen, which "Use a different server" also leads to,
  has a Test button: green with the Dishstash version that answered, or red with what's wrong in plain words
  (the name can't be found, nothing answers on that port, the https connection failed, something other than
  Dishstash answered, or the tunnel or proxy works but the server behind it doesn't). Connect gives the same
  answers when it fails.
- Change the order of your AIs by dragging a card by its handle in Settings → Smart import. The top one that is
  on is asked first. This replaces the up arrow.
- Facebook reels and videos work without signing in: the server reads the page the way a browser does, which
  gives the reel's real address, its whole caption and a direct link to the video. With a Facebook sign-in, the
  video downloader is also asked for the full description.

### Changed
- The phone's log shows the same problem happening again and again (a screen retrying while the server can't be
  reached) as one line with a count and the time it started, instead of a new line every few seconds.
- Each social import says in the server log how the post was read (caption length, video or not) and when its
  video couldn't be saved.
- A new version of the app also rebuilds the server image, so both carry the same version number.

### Fixed
- Gemini: the request asks for JSON with Google's named value `APPLICATION_JSON` (the text "application/json"
  was refused with 400), and a model that doesn't know the newer request form falls back to the older one.

## [1.4.1] - 2026-12-18

### Added
- Logs, in Settings → Logs. Server (for the admin): imports, which AI answered and how long it took, AI tests
  and why one failed, nutrition, sign-ins, grocery adds, failed requests and server errors. It refreshes while
  open, so you can watch something happen. This phone: failed requests to your server and app crashes, kept
  after the app restarts. Both can be filtered to problems, copied and shared. Keys and sign-ins are hidden.
- The server also keeps its log in `/data/logs/dishstash.log` (five files of 1 MB), and says its version when it
  starts and at `/api/health`.
- Settings → About shows the app's real version.

### Fixed
- Gemini: models are read from either `supportedGenerationMethods` or `supportedActions` in Google's model list.
- A wrong Gemini key now says "refused the key" (Google answers a wrong key with 400 API_KEY_INVALID).

## [1.4.0] - 2026-12-18

### Added
- AI choices in Settings → Smart import: Ollama, Google Gemini, Claude and ChatGPT, each with its own switch.
  Paste a key and tap Test: when it works it is saved and switched on. Several can be on at once; the top one is
  asked first and the next one takes over if it fails. Move an AI up to ask it earlier; pick each one's model.
  Keys stay on the server; the app only shows their last four characters.
- Nutrition: calories, protein, carbs and fat per serving, with fiber, sugar and sodium. The AI names and weighs
  each ingredient (in any language) and picks the matching food; the numbers come from the USDA FoodData
  Central table (SR Legacy, public domain) built into the server. Shown on the recipe page and in Notes, with an
  ingredient-by-ingredient breakdown. Changing the ingredients clears the old numbers.
- Pictures in front of ingredients (Microsoft Fluent emoji, MIT licence), matched from their names.

### Changed
- The tick for picking an ingredient for the grocery list is now on the right of the row.
- "Listen to videos" and its accuracy save as soon as they are changed.

## [1.3.0] - 2026-12-18

### Added
- Facebook sign-in in Settings → Smart import, like Instagram and TikTok, so the server can read
  Facebook videos and reels and save their videos.
- Facebook share links (`facebook.com/share/r/…`, `/share/v/…`) are followed to the post, signed in
  when a Facebook sign-in is saved.
- The server image also runs on 64-bit ARM (Raspberry Pi, ARM NAS boxes).
- `docker-compose.yml` for any Docker host; the readme covers Compose, `docker run` and Unraid.

### Changed
- Release notes come from this changelog.

## [1.2.1] - 2026-12-18

### Fixed
- Adding ingredients to a grocery list from a recipe. Picking ingredients now shows an
  "Add N to groceries" button in the bottom bar, and the picks clear once they are on the list.
  Before, picking only ticked the rows and the add was a small unlabelled basket.
- More units are read as amounts on the grocery list.
- Reading without Smart import: more part headings start their own ingredient group, the steps or the notes, so no part
  is lost.

### Changed
- The grocery button on a recipe is labelled "Add all" when nothing is picked.

## [1.2.0] - 2026-12-17

### Added
- Dark mode, following the phone's setting.
- Home: round quick filters (videos, quick recipes, each source), and a row of the newest saves.
- A play mark on recipes whose video is saved.
- Languages written from right to left line up on the right.
- Each build is attached to a release on this page.

### Changed
- New look: Plus Jakarta Sans and Bricolage Grotesque; pale sage page
  with white cards; floating menu bar with a + for saving a recipe from any tab.
- Recipe page: the photo or video across the top with a play button; Ingredients, Steps and Notes
  in one switch; amounts in their own column; Start cooking fixed at the bottom.

### Server
- The recipe list says which recipes have a saved video (`has_video`).

## [1.1.0] - 2026-12-17

First public release.

### Added
- Save recipes from Instagram, TikTok, YouTube, Pinterest and recipe websites, from shared text
  and from photos of a page.
- Instagram and TikTok sign-in inside the app, so the server can save their videos.
- Videos are saved on the server and play in the app; the storage path is chosen in the container.
- Smart import with Ollama: captions read part by part, spoken words in the video written down.
- Folders, meal plan, shared grocery lists with aisles, cooking mode, scaling, cheaper swaps.
