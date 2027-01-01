package com.arminichi.dishstash

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build

/**
 * The step being cooked, as a quiet message with a Next button. Android shows a phone's messages and their buttons on the
 * watch that goes with it, so this is how the steps and timers get to the wrist. (A message that can't be swiped away would
 * stay on the phone, so this one can.)
 */
object CookSteps {
    // Silent messages aren't shown on a Pixel Watch, so each new step gives a short buzz. A channel can't be changed once the phone
    // has it, so this is a new one.
    private const val CHANNEL = "cook_steps_2"
    private const val SILENT_ONE = "cook_steps"
    private const val NOTE_ID = 1_900_000_110
    private const val AT_MOST = 4 * 60 * 60 * 1000L
    const val ACTION = "com.arminichi.dishstash.COOK_STEP"

    /** The cooking screen, while it is open: "next" or "timer". */
    @Volatile var tell: ((String) -> Unit)? = null

    /** [timer] is what the second button says, such as "Start 10 min"; [ends] when a running timer rings, or 0. */
    fun show(context: Context, title: String, text: String, next: String, timer: String, ends: Long, buzz: Boolean) {
        if (!CookTimers.mayNotify(context)) return
        val manager = context.getSystemService(NotificationManager::class.java)
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            manager.deleteNotificationChannel(SILENT_ONE)
            manager.createNotificationChannel(
                NotificationChannel(CHANNEL, "Cooking steps", NotificationManager.IMPORTANCE_DEFAULT).apply {
                    description = "The step you're at while you cook, also on your watch. A short buzz, without a sound."
                    setSound(null, null)
                    enableVibration(true)
                    vibrationPattern = longArrayOf(0, 60)
                    lockscreenVisibility = Notification.VISIBILITY_PUBLIC
                },
            )
            Notification.Builder(context, CHANNEL).setTimeoutAfter(AT_MOST)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(context)
        }
        builder
            .setSmallIcon(R.drawable.ic_timer)
            .setContentTitle(title)
            .setContentText(text)
            .setStyle(Notification.BigTextStyle().bigText(text))
            .setCategory(Notification.CATEGORY_STATUS)
            .setVisibility(Notification.VISIBILITY_PUBLIC)
            .setOnlyAlertOnce(!buzz)
            .setContentIntent(CookTimers.openApp(context))
            .addAction(Notification.Action.Builder(null, next, button(context, "next", 1)).build())
        if (timer.isNotEmpty()) builder.addAction(Notification.Action.Builder(null, timer, button(context, "timer", 2)).build())
        if (ends > System.currentTimeMillis()) {
            builder.setShowWhen(true).setWhen(ends).setUsesChronometer(true).setChronometerCountDown(true)
        } else {
            builder.setShowWhen(false)
        }
        manager.notify(NOTE_ID, builder.build())
    }

    fun hide(context: Context) = context.getSystemService(NotificationManager::class.java).cancel(NOTE_ID)

    private fun button(context: Context, what: String, number: Int): PendingIntent = PendingIntent.getBroadcast(
        context, NOTE_ID + number, Intent(context, StepReceiver::class.java).setAction(ACTION).putExtra("what", what),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )
}

class StepReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != CookSteps.ACTION) return
        // the app was closed in between: then there's no step to turn
        CookSteps.tell?.invoke(intent.getStringExtra("what") ?: "") ?: CookSteps.hide(context)
    }
}
