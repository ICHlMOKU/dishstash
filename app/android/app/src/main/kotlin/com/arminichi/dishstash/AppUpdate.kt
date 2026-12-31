package com.arminichi.dishstash

import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.net.Uri
import android.os.Build
import android.os.SystemClock
import android.provider.Settings
import java.io.File
import java.io.IOException

/**
 * Installs a newer Dishstash that the app downloaded. Android only takes it when it is this same app, newer, and signed with
 * the same key. The first time the person allows Dishstash to install apps; from Android 12 on, an app that updates itself can
 * do it without being asked again. Without a tap it only happens a while after the app was left.
 */
object AppUpdate {
    private const val KEPT = "update"
    private const val CHANNEL = "updates"
    private const val NOTE_ID = 1_900_000_100
    private const val AWAY = 10 * 60 * 1000L
    const val ACTION_STATUS = "com.arminichi.dishstash.UPDATE_STATUS"
    const val ACTION_LATER = "com.arminichi.dishstash.UPDATE_LATER"

    /** Tells the app that is open how it goes. */
    var tell: ((String) -> Unit)? = null

    fun prefs(context: Context) = context.getSharedPreferences(KEPT, Context.MODE_PRIVATE)

    fun allowed(context: Context): Boolean =
        Build.VERSION.SDK_INT < Build.VERSION_CODES.O || context.packageManager.canRequestPackageInstalls()

    /** The phone's page where Dishstash is allowed to install apps. */
    fun permissionPage(context: Context): Intent =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${context.packageName}"))
        } else {
            Intent(Settings.ACTION_SECURITY_SETTINGS)
        }

    /** Hands [file] to Android. [asked]: the person tapped Update and is looking, so Android may ask them something. */
    @Throws(IOException::class)
    fun install(context: Context, file: File, asked: Boolean) {
        val installer = context.packageManager.packageInstaller
        for (old in installer.mySessions) {
            try {
                installer.abandonSession(old.sessionId)
            } catch (e: SecurityException) {
                // it ended meanwhile
            }
        }
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL).apply {
            setAppPackageName(context.packageName) // this app and no other
            setSize(file.length())
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
            }
        }
        val id = installer.createSession(params)
        try {
            installer.openSession(id).use { session ->
                session.openWrite("dishstash", 0, file.length()).use { out ->
                    file.inputStream().use { it.copyTo(out, 1 shl 16) }
                    session.fsync(out)
                }
                prefs(context).edit().putBoolean("asked", asked).putLong("at", System.currentTimeMillis()).commit()
                val back = PendingIntent.getBroadcast(
                    context, id,
                    Intent(context, UpdateReceiver::class.java).setAction(ACTION_STATUS).putExtra("asked", asked),
                    PendingIntent.FLAG_UPDATE_CURRENT or (if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) PendingIntent.FLAG_MUTABLE else 0),
                )
                session.commit(back.intentSender)
            }
        } catch (e: Exception) {
            try {
                installer.abandonSession(id)
            } catch (gone: SecurityException) {
                // it ended already
            }
            throw if (e is IOException) e else IOException(e.message ?: e.javaClass.simpleName, e)
        }
    }

    private fun alarm(context: Context) = PendingIntent.getBroadcast(
        context, NOTE_ID, Intent(context, UpdateReceiver::class.java).setAction(ACTION_LATER),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )

    /** The app was left: installs [path] in ten minutes, unless somebody comes back before. */
    fun later(context: Context, path: String) {
        prefs(context).edit().putString("later", path).apply()
        context.getSystemService(AlarmManager::class.java)
            .setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, SystemClock.elapsedRealtime() + AWAY, alarm(context))
    }

    /** Somebody is using the app. */
    fun notNow(context: Context) {
        if (!prefs(context).contains("later")) return
        prefs(context).edit().remove("later").commit()
        context.getSystemService(AlarmManager::class.java).cancel(alarm(context))
    }

    /** Android closed the app to put the new one in its place, and doesn't let it open again by itself. */
    fun sayUpdated(context: Context) {
        val manager = context.getSystemService(NotificationManager::class.java)
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            manager.createNotificationChannel(
                NotificationChannel(CHANNEL, "Updates", NotificationManager.IMPORTANCE_DEFAULT).apply {
                    description = "When an update you started is done"
                },
            )
            Notification.Builder(context, CHANNEL)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(context)
        }
        manager.notify(
            NOTE_ID,
            builder
                .setSmallIcon(R.drawable.ic_timer)
                .setContentTitle("Dishstash is updated")
                .setContentText("Tap to open it.")
                .setContentIntent(CookTimers.openApp(context))
                .setAutoCancel(true)
                .build(),
        )
    }
}

class UpdateReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            AppUpdate.ACTION_STATUS -> status(context, intent)
            AppUpdate.ACTION_LATER -> later(context)
            Intent.ACTION_MY_PACKAGE_REPLACED -> replaced(context)
        }
    }

    private fun status(context: Context, intent: Intent) {
        when (val status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                if (intent.getBooleanExtra("asked", false)) {
                    @Suppress("DEPRECATION")
                    val question = intent.getParcelableExtra<Intent>(Intent.EXTRA_INTENT) ?: return
                    context.startActivity(question.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                } else {
                    // nobody is looking, so it waits for a tap; the app offers it the next time it's opened
                    val id = intent.getIntExtra(PackageInstaller.EXTRA_SESSION_ID, -1)
                    try {
                        context.packageManager.packageInstaller.abandonSession(id)
                    } catch (e: SecurityException) {
                        // it ended meanwhile
                    }
                    AppUpdate.prefs(context).edit().putBoolean("needsTap", true).apply()
                }
            }
            PackageInstaller.STATUS_SUCCESS -> Unit
            PackageInstaller.STATUS_FAILURE_ABORTED -> AppUpdate.tell?.invoke("cancelled")
            else -> {
                // by itself it would only fail the same way each time the app is left, so from now on it waits for a tap
                if (!intent.getBooleanExtra("asked", false)) AppUpdate.prefs(context).edit().putBoolean("needsTap", true).apply()
                AppUpdate.tell?.invoke(
                    when (status) {
                        PackageInstaller.STATUS_FAILURE_STORAGE -> "storage"
                        PackageInstaller.STATUS_FAILURE_CONFLICT, PackageInstaller.STATUS_FAILURE_INCOMPATIBLE -> "conflict"
                        PackageInstaller.STATUS_FAILURE_BLOCKED -> "blocked"
                        else -> intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) ?: "error $status"
                    },
                )
            }
        }
    }

    private fun later(context: Context) {
        val path = AppUpdate.prefs(context).getString("later", null) ?: return
        AppUpdate.prefs(context).edit().remove("later").commit()
        val file = File(path)
        if (!file.isFile || !AppUpdate.allowed(context)) return
        val pending = goAsync() // copying it takes a moment
        Thread {
            try {
                AppUpdate.install(context.applicationContext, file, asked = false)
            } catch (e: IOException) {
                // the app offers it again the next time it's opened
            } finally {
                pending.finish()
            }
        }.start()
    }

    private fun replaced(context: Context) {
        val prefs = AppUpdate.prefs(context)
        val justNow = System.currentTimeMillis() - prefs.getLong("at", 0) in 0..15 * 60 * 1000L
        when {
            !justNow -> Unit // installed by hand
            !prefs.getBoolean("asked", false) -> UpdateWatch.sayInstalled(context)
            CookTimers.mayNotify(context) -> AppUpdate.sayUpdated(context)
        }
        UpdateWatch.again(context)
        prefs.edit().clear().apply()
        File(context.noBackupFilesDir, "update").deleteRecursively()
    }
}
