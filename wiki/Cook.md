## The recipe page

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/03_recipe.png" width="32%" alt="A recipe">&nbsp;&nbsp;
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/04_recipe_ingredients.png" width="32%" alt="Ingredients">&nbsp;&nbsp;
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/04e_recipe_nutrition.png" width="32%" alt="Nutrition">
</p>

The photo or video, the source (tap to open the original), times, then three tabs: **Ingredients**, **Steps** and **Notes**. The coloured tiles show calories, protein, carbs and fat for one serving, and open the nutrition card. The round buttons under them are **Plan it**, **Folder**, **I cooked it** and, with an [AI](Smart-import), **Cheaper**. Under each step you see what it needs: the amount where an ingredient is used first, its name after that. When an ingredient that is a big part of the recipe isn't in the food table, the nearest food is used; if nothing is like it, the card says that the numbers are too low and what is missing.

- **Servings:** − and + scale every amount, in the ingredients and in the steps ("Brown 5 pounds of beef" becomes 10 pounds at twice the servings). Only weights and volumes in the steps change: "cut into 4 pieces" and "cook for 10 minutes" stay as written.
- **Grocery list:** **Add all** sends every ingredient; tap ingredients to tick only some, then **Add N to groceries**.
- **Pictures** in front of ingredients are matched from the ingredient's name.
- **Print or save as PDF:** in the menu (⋮). It prints what is on the screen: your servings, units and language. The same window saves it as a PDF. A whole folder prints as [a cookbook](Groceries-meal-plan-and-folders#a-folder-as-a-cookbook).

## Units

The switch under the servings on the recipe page, **As written · Metric · US**, changes the amounts straight away. The same choice is in Settings → **Units**. It is kept for every recipe, and with your account, so a new phone gets it back.

- **As written**: amounts stay the way the recipe wrote them.
- **Metric**: grams, kilograms, millilitres and litres, °C.
- **US**: ounces and pounds (fluid ounces for liquids), °F.

Weights and liquids convert directly. Cups and spoons of common ingredients (flour, sugar, butter, rice, oils, milk, spices and more) become grams or ounces; anything else is weighed by the AI the first time you switch (once per recipe, while the page says it's weighing), and spoons of things that can't be weighed stay spoons. Amounts in the steps convert the same way ("5 pounds of ground beef" reads "2.25 kg" in Metric), and oven temperatures switch between °C and °F. Only what you see changes: the saved recipe keeps its own words, and it works with the servings buttons and in cooking mode.

## Cooking mode

**Start cooking** shows one step at a time in big type and keeps the screen on. The first page lists the ingredients to get out; **Ingredients** at the top shows them again at any step.

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/05_cooking_mode.png" width="32%" alt="Cooking mode">&nbsp;&nbsp;
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/05b_cooking_timer.png" width="32%" alt="A timer running, hands-free on">&nbsp;&nbsp;
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/05c_pick_timer.png" width="32%" alt="Picking any time">
</p>

### See a step in the video

A recipe saved with its video has a **See it** button on the steps, with the time in the video. It plays just that bit, again and again, until you close it; **Play on from here** goes on with the rest. It is under **Steps** on the recipe page and in cooking mode.

Recipes you save now get this by themselves, a minute or so after they're saved. For older ones open **Steps** and tap **Find each step in the video**. Not every step is shown in every video: those have no button.

It needs an [AI](Smart-import). One that can look at pictures (ChatGPT, Gemini, Claude, or a vision model in Ollama) finds the most; it also uses what is said in the video. Finding the steps of an older recipe is one AI use.

### Subtitles

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/04p_subtitles.png" width="40%" alt="A video with subtitles in English">
</p>

A recipe video in a language you don't speak? Play it, tap **Subtitles** and pick your language: what is said appears under the picture, in time with the video. It works for the whole video and for **See it** on a step, in the app and on the web page.

- **Languages:** the same 18 as **Translate**, or **As spoken**, for watching without sound. Change it or switch it off at any time, also while the video plays.
- **The first time takes a while.** The server listens to the video (recipes saved from this version on with **Read videos** switched on were listened to already), then the AI translates. You can watch meanwhile. After that they're kept, and open at once.
- The language you picked comes by itself with the next video, if that one has it already. A new one is only made when you ask.
- **What it needs:** an [AI](Smart-import), and one AI use per video and language. **As spoken** needs neither.
- **Only what is said is translated.** For the ingredients and steps there is a [switch](#read-a-recipe-in-another-language) of their own. Words written in the picture stay as they are, and a video with only music has no subtitles. The server can mishear a word, above all with loud music.

### Ask while you cook

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/05d_ask.png" width="40%" alt="A question while cooking, and its answer">
</p>

Tap **Ask** on any step and type what you want to know: "can I use yogurt instead?", "how do I know it's done?", "can I make this ahead?". The answer is a few sentences, and goes by this recipe, the amounts you're cooking and the step you're at. You can ask on; it remembers what was said until you stop cooking.

Hands-free, say **ask** and your question in one go ("ask, can I use yogurt instead?"), or just **ask**, and it says "What do you want to know?". The answer is read aloud.

It needs an [AI](Smart-import), and each question is one AI use. An AI can be wrong: when in doubt about whether food is safe, go by its temperature.

### Timers

When a step has a time in it ("simmer for 20 minutes"), a **Start 20 min** button appears under it, in the **Steps** tab and in cooking mode, also when the time is written in words ("twenty-five minutes"). Cooking mode also always has **Set a timer** (or **Other time**), for any time you like. The timer rings like an alarm, also with Dishstash closed or the phone locked, until you tap **Stop**. For "10 to 12 minutes" it runs for 10, so you look in time. Several can run at once; they show at the bottom of the app.

The first timer asks to show notifications. If you say no, your phone's own Clock app runs the timer instead.

### On your watch

With a watch that runs Wear OS, such as a Pixel Watch, the step you're at shows on your wrist while you cook, with a **Next** button and, on a step with a time, **Start 10 min**. A running timer counts down there, and your watch tells you when it's done. There is nothing to install on the watch: it comes through the phone, so keep the phone near.

- It is on by itself once Dishstash may show notifications. Turn it off under Settings → This phone → **Cooking steps on your watch**.
- Each new step gives a short buzz: a watch doesn't show messages that come silently.
- **Nothing on your wrist?** In the watch's app on your phone, open Notifications. Dishstash has to be allowed there, and **Mute notifications from phone** off. Do Not Disturb stops it too.
- Without a watch, the same message is in the phone's notifications and on its lock screen.

### Hands-free

Tap the **microphone** at the top. Dishstash reads each step aloud and listens all the while, so you can speak at any moment, also in the middle of a step: it stops reading and does it. Say:

| Say | It does |
| --- | --- |
| **next** | the next step |
| **back** | the step before |
| **repeat** | reads it again |
| **timer** | starts the step's timer; on a step without a time it asks "How many minutes?" and you answer with a number |
| **timer ten minutes** | starts that timer straight away |
| **stop the timer** | stops the timer that ends first, or the one that is ringing |
| **ingredients** | reads the ingredients |
| **ask**, and a question | answers it aloud ([more](#ask-while-you-cook)) |
| **stop** | turns hands-free off |

It says the time of a timer back, so you notice if it misheard. Only the command on its own counts, so talking in the kitchen doesn't turn the page. While a step is being read, a word that is in that step itself doesn't count, because the phone hears its own voice too: say it again when it's quiet, or tap.

The listening is your phone's own: which languages it understands depends on the phone, and some phones beep when they start listening. No sound is ever sent to your server; only a question you ask goes there, as text, for the AI to answer. The phone's own log ([Logs](Logs-and-troubleshooting)) notes the commands it heard and anything up to three words that it didn't understand, to find out why a command didn't work; a conversation isn't written down.

**It doesn't hear you?** Turn the phone toward you and the volume down a little, so its own voice doesn't cover yours. Settings → Logs → **This phone** shows what it heard.

**The voice** is an AI's when ChatGPT or Google Gemini is switched on in [Smart import](Smart-import) (the first of the two in your order). It reads in the recipe's language. Reading a whole recipe counts as one AI use, and each step is kept on the server, so cooking it again costs nothing. ChatGPT's voice costs a few cents per recipe the first time; Gemini's is free on its free tier. ChatGPT's reading is checked against the step, so a wrong number is never read out. Claude and Ollama have no voice: with only those, or without a connection, your phone reads with the best voice it has. When the AI's voice fails, your phone reads at once instead, and the AI's voice is tried again a little later. (Better ones can be added in Android's settings under Text-to-speech output.)

## Favourites, stars, photos and your own note

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/04p_stars.png" width="32%" alt="Stars after cooking">&nbsp;&nbsp;
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/04q_when_you_cooked_it.png" width="32%" alt="Each time you cooked it">
</p>

- The **heart** at the top of a recipe makes it a favourite. To see only those, tap the **filter button** beside the search on the Recipes tab and pick **Favourites**.
- **I cooked it** counts how often you made it, and asks how it was: one to five **stars**, and a **photo** of how yours turned out. Both can wait, or stay empty. Tap it again to add another time or take the last one back.
- **Notes → When you cooked it** has every time with its stars and photo. Tap one to change it. The recipe's own stars are the average.
- **Most cooked** and **Most stars**, behind the filter button, put your regulars and your best ones first.
- **Notes → Add your own note** is for what you'd change next time.

These are yours alone, also on recipes in a shared folder, and they are part of your export. Your photos count towards your storage.

## Read a recipe in another language

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/04q_language.png" width="40%" alt="A German recipe, read in English">
</p>

Every recipe has a **language line right above its ingredients, steps and notes**. Tap a language, and the title, ingredients, steps and notes change (it needs an [AI](Smart-import)):

- A recipe in another language than yours offers yours at once: **Deutsch, English, More**.
- A recipe in your own language has **Any language** beside it.
- **More** and **Any language** open all 18.

The recipe itself doesn't change: the translation is kept beside it and opens at once the next time. Each recipe opens the way you last read it on that phone or browser. The language offered is the one you picked last, or else your phone's own. Servings, units, cooking mode and the grocery list all follow the language you're reading. If the recipe is edited, it is translated again when you ask. A translation is one AI use.

## What can I cook?

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/19_what_can_i_cook.png" width="40%" alt="What can I cook?">
</p>

The **What's at home?** button on the Recipes tab. Type what you have (**chicken, rice, onions**), and your recipes are listed with the fewest missing ingredients first. The basket button puts only what's missing on your grocery list. What is [always at home](Groceries-meal-plan-and-folders#always-at-home) is never missing (the house at the top changes that list). It uses no AI. The list is kept with your account, so it is the same on your phone and in a browser.

### Use it before it goes off

<p>
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/19b_when_it_goes_off.png" width="32%" alt="When does it go off?">&nbsp;&nbsp;
<img src="https://raw.githubusercontent.com/ICHlMOKU/dishstash/apk/framed/19c_use_it_up.png" width="32%" alt="Recipes that use it come first">
</p>

Tap a food on that list and say when it goes off: in a few days, or the day on the pack. What goes off in the next three days stands out, and the recipes that use it come first. With the [reminder the evening before](Groceries-meal-plan-and-folders#the-evening-before) switched on you're told the evening before, with one of your recipes that uses it. Eaten? Tap it and **It's gone**.

The day on a pack is a guide, not a promise: smell and look before you eat something, and throw out meat and fish past its use-by date.

## Without internet

Your recipes, your grocery lists and the week's meal plan are kept on the phone and open without a connection (in a shop with no signal, or when your server is off). Photos you've seen before show too; videos need the connection. Tick things off your list as usual: the ticks are sent when you're back online. Everything else you change needs the connection. Signing out removes the copy from the phone.
