package com.arminichi.dishstash

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.BitmapShader
import android.graphics.Canvas
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Shader
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.View
import android.widget.RemoteViews
import org.json.JSONException
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.Executors

/**
 * The Home Screen widget: tonight's dinner with its photo, and what's still on the grocery list. It asks the person's server
 * every half hour, and whenever the app is left. Without a connection it shows what it knew last.
 */
class KitchenWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        draw(context)
        val waiting = goAsync()
        refresh(context) { waiting.finish() }
    }

    override fun onAppWidgetOptionsChanged(context: Context, manager: AppWidgetManager, id: Int, options: Bundle) = draw(context)

    companion object {
        private val work = Executors.newSingleThreadExecutor()
        private val ROWS = intArrayOf(
            R.id.item1, R.id.item2, R.id.item3, R.id.item4, R.id.item5, R.id.item6, R.id.item7, R.id.item8, R.id.item9, R.id.item10, R.id.item11, R.id.item12,
        )

        private fun ids(context: Context): IntArray =
            AppWidgetManager.getInstance(context)?.getAppWidgetIds(ComponentName(context, KitchenWidget::class.java)) ?: IntArray(0)

        private fun kept(context: Context) = context.getSharedPreferences("kitchen_widget", Context.MODE_PRIVATE)
        private fun photo(context: Context) = File(context.noBackupFilesDir, "widget.jpg")
        private fun today() = SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date())

        /** What the app itself keeps: the server, and the grocery list that was open last. */
        private fun app(context: Context) = context.getSharedPreferences("FlutterSharedPreferences", Context.MODE_PRIVATE)

        fun canAdd(context: Context) = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && AppWidgetManager.getInstance(context)?.isRequestPinAppWidgetSupported == true

        /** The phone asks whether it may be put on the Home Screen. */
        fun add(context: Context): Boolean = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && canAdd(context) &&
            AppWidgetManager.getInstance(context).requestPinAppWidget(ComponentName(context, KitchenWidget::class.java), null, null)

        fun refresh(context: Context, done: () -> Unit = {}) {
            if (ids(context).isEmpty()) return done()
            work.execute {
                try {
                    look(context)
                    draw(context)
                } finally {
                    done()
                }
            }
        }

        private fun look(context: Context) {
            val server = app(context).getString("flutter.server", null)
            val token = SecureStore.get(context, "token")
            if (server.isNullOrEmpty() || token == null) { // signed out: nobody's dinner stays on the Home Screen
                kept(context).edit().clear().commit()
                photo(context).delete()
                return
            }
            try {
                val list = (app(context).all["flutter.grocery_list"] as? Number)?.toLong() ?: 0L
                val said = JSONObject(String(fetch("$server/api/widget?day=${today()}&list_id=$list", token, 200_000)))
                val image = said.optJSONArray("dinner")?.optJSONObject(0)?.optString("image")?.takeIf { it.startsWith("/") }
                val plain = image?.substringBefore('?') ?: ""
                if (plain.isEmpty()) {
                    photo(context).delete()
                } else if (plain != kept(context).getString("photo", "") || !photo(context).isFile) {
                    try {
                        keepPhoto(context, fetch("$server$image", null, 12_000_000))
                    } catch (e: IOException) {
                        photo(context).delete() // never the photo of another dish
                    }
                }
                kept(context).edit().putString("said", said.toString()).putString("photo", if (photo(context).isFile) plain else "").commit()
            } catch (e: IOException) {
                // no connection: what it knew last stays
            } catch (e: JSONException) {
                // something else answered, such as a hotel's sign-in page
            }
        }

        private fun fetch(address: String, token: String?, most: Int): ByteArray {
            val connection = try {
                URL(address).openConnection() as HttpURLConnection
            } catch (e: RuntimeException) {
                throw IOException(e.message ?: "that address can't be opened", e)
            }
            try {
                connection.connectTimeout = 3_500
                connection.readTimeout = 4_000 // Android gives a widget ten seconds in all
                connection.instanceFollowRedirects = token == null // the sign-in goes to this server and nowhere else
                connection.setRequestProperty("User-Agent", "Dishstash")
                if (token != null) {
                    connection.setRequestProperty("Accept", "application/json")
                    connection.setRequestProperty("Authorization", "Bearer $token")
                }
                if (connection.responseCode != 200) throw IOException("error ${connection.responseCode}")
                return connection.inputStream.use { from ->
                    val out = java.io.ByteArrayOutputStream()
                    val some = ByteArray(1 shl 14)
                    while (true) {
                        val more = from.read(some)
                        if (more < 0) break
                        if (out.size() + more > most) throw IOException("too much")
                        out.write(some, 0, more)
                    }
                    out.toByteArray()
                }
            } finally {
                connection.disconnect()
            }
        }

        /** Small and square: a widget's pictures have little room. */
        private fun keepPhoto(context: Context, data: ByteArray) {
            val size = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            BitmapFactory.decodeByteArray(data, 0, data.size, size)
            val options = BitmapFactory.Options().apply {
                inSampleSize = 1
                while (minOf(size.outWidth, size.outHeight) / (inSampleSize * 2) >= SIDE) inSampleSize *= 2
            }
            val whole = BitmapFactory.decodeByteArray(data, 0, data.size, options) ?: throw IOException("not a photo")
            val side = minOf(whole.width, whole.height)
            val square = Bitmap.createBitmap(whole, (whole.width - side) / 2, (whole.height - side) / 2, side, side)
            photo(context).outputStream().use { Bitmap.createScaledBitmap(square, SIDE, SIDE, true).compress(Bitmap.CompressFormat.JPEG, 88, it) }
        }

        private const val SIDE = 240

        private fun rounded(context: Context): Bitmap? {
            val whole = BitmapFactory.decodeFile(photo(context).path) ?: return null
            val out = Bitmap.createBitmap(whole.width, whole.height, Bitmap.Config.ARGB_8888)
            val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { shader = BitmapShader(whole, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP).apply { setLocalMatrix(Matrix()) } }
            val corner = whole.width * 0.2f
            Canvas(out).drawRoundRect(0f, 0f, whole.width.toFloat(), whole.height.toFloat(), corner, corner, paint)
            return out
        }

        fun draw(context: Context) {
            val manager = AppWidgetManager.getInstance(context) ?: return
            val said = try {
                kept(context).getString("said", null)?.let { JSONObject(it) }
            } catch (e: JSONException) {
                null
            }
            val image = if (said?.optString("day") == today()) rounded(context) else null
            for (id in ids(context)) manager.updateAppWidget(id, view(context, said, image, manager.getAppWidgetOptions(id)))
        }

        private fun view(context: Context, said: JSONObject?, image: Bitmap?, options: Bundle): RemoteViews {
            val view = RemoteViews(context.packageName, R.layout.widget_kitchen)
            view.setOnClickPendingIntent(R.id.widget, open(context, "plan", 1))
            if (said == null) {
                val signedIn = !app(context).getString("flutter.server", null).isNullOrEmpty() && SecureStore.get(context, "token") != null
                view.setTextViewText(R.id.dinner, if (signedIn) "Looking for tonight's dinner" else "Sign in to Dishstash")
                view.setTextViewText(R.id.minutes, if (signedIn) "" else "Tap to open the app.")
                view.setViewVisibility(R.id.minutes, if (signedIn) View.GONE else View.VISIBLE)
                view.setViewVisibility(R.id.photo, View.GONE)
                view.setViewVisibility(R.id.groceries, View.GONE)
                for (row in ROWS) view.setViewVisibility(row, View.GONE)
                return view
            }
            // yesterday's dinner isn't tonight's
            val dinner = if (said.optString("day") == today()) said.optJSONArray("dinner") else null
            val first = dinner?.optJSONObject(0)
            view.setTextViewText(R.id.dinner, first?.optString("title") ?: "Nothing planned yet")
            val minutes = first?.optInt("total_minutes") ?: 0
            val others = (dinner?.length() ?: 0) - 1
            val under = listOfNotNull(
                if (minutes > 0) (if (minutes >= 60) "${minutes / 60} h" + (if (minutes % 60 > 0) " ${minutes % 60} min" else "") else "$minutes min") else null,
                if (others > 0) "and $others more" else null,
                if (first == null) "Tap to pick something." else null,
            ).joinToString(", ")
            view.setTextViewText(R.id.minutes, under)
            view.setViewVisibility(R.id.minutes, if (under.isEmpty()) View.GONE else View.VISIBLE)
            if (image != null && first != null && !first.isNull("image")) {
                view.setImageViewBitmap(R.id.photo, image)
                view.setViewVisibility(R.id.photo, View.VISIBLE)
            } else {
                view.setViewVisibility(R.id.photo, View.GONE)
            }
            val recipe = if (first != null && !first.isNull("id")) first.optLong("id") else 0L
            if (recipe > 0) view.setOnClickPendingIntent(R.id.widget, open(context, "recipe/$recipe", 1))

            val list = said.optJSONObject("groceries")
            val items = list?.optJSONArray("items")
            val left = list?.optInt("left") ?: 0
            view.setViewVisibility(R.id.groceries, if (list == null) View.GONE else View.VISIBLE)
            view.setTextViewText(R.id.list_name, list?.optString("name") ?: "")
            view.setTextViewText(R.id.left, if (left == 0) "Nothing to buy" else "$left to buy")
            view.setOnClickPendingIntent(R.id.groceries, open(context, "groceries", 2))
            view.setOnClickPendingIntent(R.id.items, open(context, "groceries", 2))
            // as many as fit: the dinner and the list's name take about 150, each item 23
            val high = options.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT).takeIf { it > 0 } ?: 250
            val fits = ((high - 150) / 23).coerceIn(0, ROWS.size)
            ROWS.forEachIndexed { i, row ->
                val item = if (i < fits) items?.optJSONObject(i) else null
                view.setViewVisibility(row, if (item == null) View.GONE else View.VISIBLE)
                if (item != null) {
                    val amount = item.optString("amount")
                    view.setTextViewText(row, item.optString("name") + if (amount.isEmpty()) "" else "  $amount")
                }
            }
            return view
        }

        private fun open(context: Context, where: String, number: Int): PendingIntent = PendingIntent.getActivity(
            context, 1_900_000_120 + number,
            Intent(Intent.ACTION_VIEW, Uri.parse("dishstash://open/$where"), context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
    }
}
