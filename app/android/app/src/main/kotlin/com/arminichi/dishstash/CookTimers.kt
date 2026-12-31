package com.arminichi.dishstash

import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.ActivityNotFoundException
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.os.Build
import android.provider.AlarmClock

/**
 * Cooking timers. Android's alarm clock service wakes [TimerReceiver] at the right moment, whether the app is open,
 * closed or the phone is asleep; the notification then rings like an alarm until it's stopped (five minutes at most).
 */
object CookTimers {
    private const val CHANNEL = "cook_timers"
    const val ACTION_RING = "com.arminichi.dishstash.TIMER_RING"
    const val ACTION_STOP = "com.arminichi.dishstash.TIMER_STOP"

    fun mayNotify(context: Context): Boolean =
        context.getSystemService(NotificationManager::class.java).areNotificationsEnabled()

    fun start(context: Context, id: Int, label: String, endsAt: Long) {
        channel(context)
        if (endsAt > lastEnds(context)) prefs(context).edit().putLong("ends", endsAt).apply()
        val alarms = context.getSystemService(AlarmManager::class.java)
        val ring = intent(context, ACTION_RING, id, label)
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S || alarms.canScheduleExactAlarms()) {
            alarms.setAlarmClock(AlarmManager.AlarmClockInfo(endsAt, openApp(context)), ring)
        } else {
            alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, endsAt, ring)
        }
    }

    private fun prefs(context: Context) = context.getSharedPreferences("timers", Context.MODE_PRIVATE)

    /** When the last of the timers that were started ends, also one that was cancelled: no update installs before. */
    fun lastEnds(context: Context): Long = prefs(context).getLong("ends", 0L)

    fun cancel(context: Context, id: Int) {
        context.getSystemService(AlarmManager::class.java).cancel(intent(context, ACTION_RING, id, ""))
        context.getSystemService(NotificationManager::class.java).cancel(id)
    }

    /** The phone's own Clock app, for someone who doesn't allow this app notifications. */
    fun startInClock(context: Context, label: String, seconds: Int): Boolean = try {
        context.startActivity(
            Intent(AlarmClock.ACTION_SET_TIMER)
                .putExtra(AlarmClock.EXTRA_LENGTH, seconds)
                .putExtra(AlarmClock.EXTRA_MESSAGE, label)
                .putExtra(AlarmClock.EXTRA_SKIP_UI, true),
        )
        true
    } catch (e: ActivityNotFoundException) {
        false
    } catch (e: SecurityException) {
        false
    }

    fun ring(context: Context, id: Int, label: String) {
        channel(context)
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(context, CHANNEL).setTimeoutAfter(5 * 60 * 1000L)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(context)
                .setSound(sound(), attributes())
                .setPriority(Notification.PRIORITY_MAX)
                .setVibrate(longArrayOf(0, 600, 400, 600))
        }
        val stop = intent(context, ACTION_STOP, id, label)
        val notification = builder
            .setSmallIcon(R.drawable.ic_timer)
            .setContentTitle("Time's up")
            .setContentText(label)
            .setCategory(Notification.CATEGORY_ALARM)
            .setVisibility(Notification.VISIBILITY_PUBLIC)
            .setContentIntent(openApp(context))
            .setDeleteIntent(stop)
            .setAutoCancel(true)
            .addAction(Notification.Action.Builder(null, "Stop", stop).build())
            .build()
        notification.flags = notification.flags or Notification.FLAG_INSISTENT // rings until stopped
        context.getSystemService(NotificationManager::class.java).notify(id, notification)
    }

    private fun sound() = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM)
        ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)

    private fun attributes() = AudioAttributes.Builder()
        .setUsage(AudioAttributes.USAGE_ALARM)
        .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
        .build()

    private fun channel(context: Context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val channel = NotificationChannel(CHANNEL, "Cooking timers", NotificationManager.IMPORTANCE_HIGH).apply {
            description = "Rings when a timer you started in a recipe is up"
            setSound(sound(), attributes())
            enableVibration(true)
            vibrationPattern = longArrayOf(0, 600, 400, 600)
            lockscreenVisibility = Notification.VISIBILITY_PUBLIC
        }
        context.getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
    }

    fun openApp(context: Context): PendingIntent = PendingIntent.getActivity(
        context, 0,
        Intent(context, MainActivity::class.java).setAction(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )

    private fun intent(context: Context, action: String, id: Int, label: String): PendingIntent = PendingIntent.getBroadcast(
        context, id,
        Intent(context, TimerReceiver::class.java).setAction(action).putExtra("id", id).putExtra("label", label),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )
}

class TimerReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val id = intent.getIntExtra("id", 0)
        when (intent.action) {
            CookTimers.ACTION_RING -> CookTimers.ring(context, id, intent.getStringExtra("label") ?: "")
            CookTimers.ACTION_STOP -> CookTimers.cancel(context, id)
        }
    }
}
