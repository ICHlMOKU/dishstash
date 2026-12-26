**Dishstash works best with an AI switched on.** Smart import uses it to turn messy captions, spoken videos, pasted text and scanned pages in any language into clean recipes, to work out nutrition, to translate recipes, and to suggest cheaper ingredients. ChatGPT and Google Gemini also read the steps aloud in [hands-free cooking](Cook#hands-free). Without any AI, Dishstash still reads recipe websites and well-laid-out captions, but recipes that are only spoken in the video, or written loosely, come out incomplete.

Settings → **Smart import**. The admin sets up the server's AIs here; everyone else chooses whose AI reads their recipes ([below](#your-own-keys)).

## Choose your AIs

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/screenshots/11_smart_import.png" width="40%" alt="Smart import">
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

The small, cheap models (Gemini Flash, GPT mini, Claude Haiku) are good at reading recipes; each import costs a fraction of a cent.

## Who may use your AI

Everyone on the server uses the admin's AIs, with the admin's keys, unless the admin turns **Can use my AI** off for that person in [People](People#limits). Then their recipes are still saved but read without AI, and the import says why, until they add their own keys.

## Your own keys

Anyone who isn't the admin sees two choices at the top of Smart import:

- **Server's AI**: recipes are read by the AI the admin set up. There's nothing to set. If the admin turned it off for you, this says so.
- **My own keys**: the same cards as above (Gemini, ChatGPT, Claude, Ollama, with the Test button and the order), but with your own keys. You pay your AI yourself, and the admin's daily AI limit doesn't apply. Your keys are kept on the server, apart from the admin's, and only you can change them.

Your own Ollama has to be reachable over the internet (for example through a Cloudflare tunnel): the server never calls addresses on its own home network, such as `192.168…`, for someone else.

## Listen to videos

With **Listen to videos** on, the server writes down what's said in each saved video and reads the recipe from it together with the caption. **Fastest**, **Balanced** or **Most accurate**: slower is more accurate and uses more of the server's processor.

## Nutrition

On a recipe, tap the **Nutrition** pill. The AI names and weighs each ingredient, and the numbers (calories, protein, carbs, fat, fiber, sugar, sodium per serving) come from the USDA FoodData Central table built into the server. Editing the recipe's ingredients or servings clears the old numbers. The − and + on the recipe page don't: the card says how many servings you're cooking and the calories for all of them. Per serving stays the same, because the ingredients grow with the servings; a recipe without servings shows the whole recipe times the amount you picked. **Ingredient by ingredient** shows the amounts you're cooking, in your units.

## Make it cheaper

On a recipe, **Make it cheaper** asks the AI for cheaper swaps. Switch each suggestion on or off, then apply.
