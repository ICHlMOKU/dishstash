package com.arminichi.dishstash

import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import org.json.JSONArray
import org.json.JSONException

/**
 * Reminders in the evening of what tomorrow's meals need (soak, marinate, thaw). The app hands over the coming ones as
 * [{"at": milliseconds, "title": …, "body": …}]; each is an ordinary alarm that shows one quiet notification. They are
 * kept, because the phone forgets alarms when it restarts.
 */
object Evenings {
    private const val CHANNEL = "evenings"
    private const val KEPT = "evenings"
    private const val FIRST_ID = 1_900_000_000 // far from the timers' ids, which stay under a billion
    private const val MOST = 31
    const val ACTION_REMIND = "com.arminichi.dishstash.EVENING"

    private fun prefs(context: Context) = context.getSharedPreferences(KEPT, Context.MODE_PRIVATE)

    fun set(context: Context, evenings: String) {
        prefs(context).edit().putString(KEPT, evenings).apply()
        schedule(context)
    }

    fun schedule(context: Context) {
        val alarms = context.getSystemService(AlarmManager::class.java)
        for (i in 0 until MOST) alarms.cancel(intent(context, i, "", ""))
        val all = try {
            JSONArray(prefs(context).getString(KEPT, "[]"))
        } catch (e: JSONException) {
            JSONArray()
        }
        val now = System.currentTimeMillis()
        for (i in 0 until minOf(all.length(), MOST)) {
            val evening = all.optJSONObject(i) ?: continue
            val at = evening.optLong("at")
            // a few minutes late is fine for this, so it needs no exact alarm
            if (at > now) {
                alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, intent(context, i, evening.optString("title"), evening.optString("body")))
            }
        }
    }

    fun show(context: Context, title: String, body: String) {
        val manager = context.getSystemService(NotificationManager::class.java)
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            manager.createNotificationChannel(
                NotificationChannel(CHANNEL, "The evening before", NotificationManager.IMPORTANCE_DEFAULT).apply {
                    description = "When tomorrow's meal has to be soaked, marinated or taken out of the freezer"
                },
            )
            Notification.Builder(context, CHANNEL)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(context)
        }
        manager.notify(
            FIRST_ID + MOST,
            builder
                .setSmallIcon(R.drawable.ic_timer)
                .setContentTitle(title)
                .setContentText(body)
                .setStyle(Notification.BigTextStyle().bigText(body))
                .setCategory(Notification.CATEGORY_REMINDER)
                .setContentIntent(CookTimers.openApp(context))
                .setAutoCancel(true)
                .build(),
        )
    }

    private fun intent(context: Context, number: Int, title: String, body: String): PendingIntent = PendingIntent.getBroadcast(
        context, FIRST_ID + number,
        Intent(context, EveningReceiver::class.java).setAction(ACTION_REMIND).putExtra("title", title).putExtra("body", body),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )
}

class EveningReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            Evenings.ACTION_REMIND -> Evenings.show(context, intent.getStringExtra("title") ?: "", intent.getStringExtra("body") ?: "")
            Intent.ACTION_BOOT_COMPLETED, Intent.ACTION_MY_PACKAGE_REPLACED -> Evenings.schedule(context)
        }
    }
}
