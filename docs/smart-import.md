# Smart import and the AIs

**Dishstash works best with an AI switched on.** Smart import uses it to turn messy captions, spoken videos, pasted text and scanned pages in any language into clean recipes, to work out nutrition, and to suggest cheaper ingredients. Without any AI, Dishstash still reads recipe websites and well-laid-out captions, but recipes that are only spoken in the video, or written loosely, come out incomplete.

Settings → **Smart import** (the admin's settings).

## Choose your AIs

Each AI has its own card and switch:

| AI | What you need |
| --- | --- |
| **Ollama** | Ollama running on a machine at home, and its address, e.g. `http://192.168.1.20:11434`. Free, private. |
| **Google Gemini** | An API key from Google AI Studio. |
| **ChatGPT** | An API key from platform.openai.com. |
| **Claude** | An API key from console.anthropic.com. |

Paste the key (or Ollama's address) and tap **Test**. Green means it answered: it's saved and switched on. Keys stay on your server; the app only ever shows their last four characters. Tap the model name to pick another model.

**Several at once:** the top card that is on is asked first; if it fails, the next one takes over. Drag a card by its handle (⠿) to change the order.

The small, cheap models (Gemini Flash, GPT mini, Claude Haiku) are good at reading recipes; each import costs a fraction of a cent.

## Listen to videos

With **Listen to videos** on, the server writes down what's said in each saved video and reads the recipe from it together with the caption. **Fastest**, **Balanced** or **Most accurate**: slower is more accurate and uses more of the server's processor.

## Nutrition

On a recipe, tap the **Nutrition** pill. The AI names and weighs each ingredient, and the numbers (calories, protein, carbs, fat, fiber, sugar, sodium per serving) come from the USDA FoodData Central table built into the server. Changing the ingredients or servings clears the old numbers.

## Make it cheaper

On a recipe, **Make it cheaper** asks the AI for cheaper swaps. Switch each suggestion on or off, then apply.
