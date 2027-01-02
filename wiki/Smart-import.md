**To get the most out of Dishstash, you need an AI switched on.** It can be free ([which one to pick](#which-one-to-pick)). Smart import uses it to turn messy captions, spoken videos, pasted text and scanned pages in any language into clean recipes, to work out nutrition, to translate recipes, to sort them by [category](Save-recipes#categories) and [diet](Save-recipes#diets), and to suggest cheaper ingredients. ChatGPT and Google Gemini also read the steps aloud in [hands-free cooking](Cook#hands-free). Without any AI, Dishstash still reads recipe websites and well-laid-out captions, but recipes that are only spoken in the video, or written loosely, come out incomplete.

Settings → **Smart import**. The admin sets up the server's AIs here; everyone else chooses whose AI reads their recipes ([below](#your-own-keys)).

## Which one to pick

- **Start with Google Gemini if you don't want to pay.** Its Flash models have a free tier: sign in at [Google AI Studio](https://aistudio.google.com/apikey), make a key and paste it in the app. There is a limit on how much you can ask per minute and per day; when it's reached, Smart import says Gemini is out of quota or busy, and the next AI you switched on takes over. On the free tier Google may use what you send to improve its products. It also reads the steps aloud.
- **ChatGPT or Claude: take the small, cheap model.** GPT Luna and Claude Haiku are really good at reading recipes, for a fraction of a cent each. The big, expensive models aren't worth it here, and Dishstash picks a small one for you when you paste a key. You pay the AI's own company for what you use, and you can set a spending limit in your account there. The one thing that costs more is ChatGPT's voice in hands-free: a few cents the first time a recipe is read aloud.
- **Ollama** is free and private, but needs a machine with a good graphics card; on a weak one it's slow and misses ingredients.

A good set-up is Gemini on top and a cheap ChatGPT or Claude key below it: free most of the time, and nothing stops when the free limit is reached.

## Choose your AIs

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/11_smart_import.png" width="40%" alt="Smart import">
</p>

Each AI has its own card and switch:

| AI | What you need | Reads steps aloud |
| --- | --- | --- |
| **Ollama** | Ollama running on a machine at home, and its address, e.g. `http://192.168.1.20:11434`. Free, private. | No |
| **Google Gemini** | An API key from Google AI Studio. | Yes |
| **ChatGPT** | An API key from platform.openai.com. | Yes |
| **Claude** | An API key from console.anthropic.com. | No |

Paste the key (or Ollama's address) and tap **Test**. Green means it answered: it's saved and switched on. Keys stay on your server; the app only ever shows their last four characters. Tap the model name to pick another model.

**Several at once:** the top card that is on is asked first; if it fails, the next one takes over. Drag a card by its handle (⠿) to change the order.

## Who may use your AI

Everyone on the server uses the admin's AIs, with the admin's keys, unless the admin turns **Can use my AI** off for that person in [People](People#limits). Then their recipes are still saved but read without AI, and the import says why, until they add their own keys.

## Your own keys

Anyone who isn't the admin sees two choices at the top of Smart import:

- **Server's AI**: recipes are read by the AI the admin set up. There's nothing to set. If the admin turned it off for you, this says so.
- **My own keys**: the same cards as above (Gemini, ChatGPT, Claude, Ollama, with the Test button and the order), but with your own keys. You pay your AI yourself, and the admin's daily AI limit doesn't apply. Your keys are kept on the server, apart from the admin's, and only you can change them. On someone else's recipe in a shared folder, save a copy first to work out its nutrition or find its steps in the video with your own AI; a translation is shown to you, but not kept with their recipe.

Your own Ollama has to be reachable over the internet (for example through a Cloudflare tunnel): the server never calls addresses on its own home network, such as `192.168…`, for someone else.

## AI usage

Settings → **AI usage** shows how much AI you used in the last 7, 30 or 90 days:

- **The bowl** is today. With a daily limit it empties as you go and says how many uses are left; they come back at midnight, server time.
- **The bars** are the days, or the weeks for 90 days. Tap one to read it.
- **What it went on:** reading recipes, nutrition, translations, subtitles, reading steps aloud and so on.
- **Which AI answered**, with the tokens it took: the AI's thinking, answers that were cut off and reading aloud count too, because they are paid for.

One use can take an AI several answers. The admin can pick **Everyone** or one person at the top; anybody else sees only their own. What it went on is kept since version 1.43; days before that only show the number.

## Read videos

Many posts only say "recipe in the video". With **Read videos** on, Dishstash puts the recipe together from three places:

- **The description** under the post.
- **The talk.** The server writes down what's said in each saved video.
- **The screen.** When the description doesn't have the whole recipe, your AI looks at stills from the video, about one a second, and reads the words on them ("2 tbsp paprika", "air fry 12 min") and what the cook does.

An amount that isn't written or said anywhere is left out, not guessed. When part of a recipe came from the screen, the import card says so: check the amounts against the video.

Looking at the screen needs an AI that can see. Gemini, ChatGPT and Claude can; in Ollama, pick a model that ollama.com marks with **vision**. The stills go to that AI, and such an import costs a little more than one with a full description. It still counts as one AI use. Words that are on the screen for less than a second can be missed, and in videos longer than a minute the stills are further apart.

### Who listens

- **My server** (the default): free, and the sound never leaves your server. Choose **Fastest**, **Balanced** or **Most accurate**: slower is more accurate and uses more of the server's processor.
- **AI**: Google Gemini's `gemini-transcribe-1` listens, for a small or rented server, or when many people save videos at once. Only the sound is sent, not the picture. It costs about a third of a US cent a minute on Google's paid tier (December 2026), and there is a free tier. It needs Google Gemini set up and switched on; picking it tries your key first. When Gemini doesn't answer, the server listens itself.

Gemini is the one because it tells when each word was said, which [subtitles](Cook) and **See it** need. People who use their own keys have their own Gemini listen; without one, the server does.

## Nutrition

On a recipe, tap **Nutrition** (or its coloured tiles, once it's worked out). The AI names and weighs each ingredient, and the numbers (calories, protein, carbs, fat, fiber, sugar, sodium per serving) come from the USDA FoodData Central table built into the server. Editing the recipe's ingredients or servings clears the old numbers. The − and + on the recipe page don't: the card says how many servings you're cooking and the calories for all of them. Per serving stays the same, because the ingredients grow with the servings; a recipe without servings shows the whole recipe times the amount you picked. **Ingredient by ingredient** shows the amounts you're cooking, in your units.

## Make it cheaper

On a recipe, **Cheaper** asks the AI for cheaper swaps. Switch each suggestion on or off, then apply.
