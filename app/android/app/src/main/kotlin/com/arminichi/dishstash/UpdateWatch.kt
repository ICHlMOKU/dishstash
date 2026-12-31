package com.arminichi.dishstash

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.Build
import org.json.JSONException
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Looks for a newer Dishstash a few times a day, also when the app is closed. It asks the person's own server which version it
 * has, and says so in a message, downloads it, or installs it: whichever they picked. For the server's admin it also says when
 * there is a newer one than the server has. Every message comes once per version, without a sound.
 */
object UpdateWatch {
    private const val KEPT = "update_watch"
    private const val JOB = 4100
    private const val EVERY = 6 * 60 * 60 * 1000L
    private const val CHANNEL = "new_versions"
    private const val NOTE_ID = 1_900_000_101
    private const val NOTES = 12
    private const val RELEASES = "https://github.com/ICHlMOKU/dishstash/releases/download"

    /** Somebody is looking at the app, which looks for itself then. */
    @Volatile var inFront = false

    private fun prefs(context: Context) = context.getSharedPreferences(KEPT, Context.MODE_PRIVATE)

    /** What to do from now on. An empty [server]: nothing, nobody is signed in or it was switched off. */
    fun set(context: Context, server: String, mode: String, admin: Boolean) {
        val edit = prefs(context).edit()
        if (server.isEmpty()) edit.remove("server") else edit.putString("server", server)
        edit.putString("mode", mode).putBoolean("admin", admin).apply()
        schedule(context, server.isNotEmpty())
    }

    /** Android keeps the job, also through a restart; this puts it back should it be gone, such as after an update. */
    fun again(context: Context) = schedule(context, !prefs(context).getString("server", null).isNullOrEmpty())

    private fun schedule(context: Context, on: Boolean) {
        val jobs = context.getSystemService(JobScheduler::class.java)
        if (!on) {
            jobs.cancel(JOB)
            context.getSystemService(NotificationManager::class.java).cancel(NOTE_ID)
        } else if (jobs.getPendingJob(JOB) == null) {
            jobs.schedule(
                JobInfo.Builder(JOB, ComponentName(context, UpdateJob::class.java))
                    .setPeriodic(EVERY)
                    .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                    .setPersisted(true)
                    .build(),
            )
        }
    }

    /** The app was left with something open in it, such as a recipe being written: it isn't closed for an update then. */
    fun left(context: Context, open: Boolean) = prefs(context).edit().putLong("open", if (open) System.currentTimeMillis() else 0L).apply()

    /** The app is opened: what the message said is on its first page now. */
    fun seen(context: Context) = context.getSystemService(NotificationManager::class.java).cancel(NOTE_ID)

    /** What it did since the last time this was asked, for the phone's log. */
    fun takeNotes(context: Context): List<String> {
        val notes = prefs(context).getString("notes", null) ?: return emptyList()
        prefs(context).edit().remove("notes").apply()
        return notes.split('\n').filter { it.isNotEmpty() }
    }

    private fun note(context: Context, said: String) {
        val time = SimpleDateFormat("d MMM HH:mm", Locale.ENGLISH).format(Date())
        val before = prefs(context).getString("notes", null)?.split('\n') ?: emptyList()
        prefs(context).edit().putString("notes", (before + "$time: ${said.replace('\n', ' ')}").takeLast(NOTES).joinToString("\n")).commit()
    }

    fun look(context: Context, stopped: () -> Boolean) {
        val kept = prefs(context)
        val server = kept.getString("server", null)
        if (server.isNullOrEmpty() || inFront) return
        val mine = context.packageManager.getPackageInfo(context.packageName, 0).versionName ?: return
        val its = try {
            val said = ask("$server/api/health", null)
            if (said.optString("app") != "dishstash") return note(context, "Looked for an update: what answered isn't Dishstash")
            said.optString("version").substringBefore('-')
        } catch (e: IOException) {
            return note(context, "Looked for an update: the server didn't answer (${e.message ?: e.javaClass.simpleName})")
        } catch (e: JSONException) {
            return note(context, "Looked for an update: the server's answer made no sense")
        }
        if (isNewer(its, mine)) {
            note(context, "Looked for an update: the server has $its, this app is $mine")
            newer(context, its, kept.getString("mode", "tell") ?: "tell", stopped)
        } else {
            val latest = if (kept.getBoolean("admin", false)) newest(context, server) else ""
            note(context, "Looked for an update: the server has $its, this app is $mine" + if (latest.isEmpty()) "" else "; $latest is out")
            if (latest.isNotEmpty()) {
                tellOnce(context, "server $latest", "Dishstash $latest is out", "Update your server; this phone follows after that.")
            }
        }
    }

    private fun newer(context: Context, version: String, mode: String, stopped: () -> Boolean) {
        val file = File(context.noBackupFilesDir, "update/Dishstash-$version.apk")
        if (mode != "tell" && !file.isFile) {
            if (!onWifi(context)) return note(context, "It waits for Wi-Fi")
            try {
                download(version, file, stopped)
                note(context, "Downloaded Dishstash $version")
            } catch (e: IOException) {
                note(context, "Couldn't download it: ${e.message ?: e.javaClass.simpleName}")
            }
        }
        if (stopped() || inFront) return
        val ready = file.isFile
        if (mode == "install" && ready && mayInstallNow(context)) {
            try {
                AppUpdate.install(context, file, asked = false)
                return note(context, "Installing it")
            } catch (e: IOException) {
                note(context, "Couldn't install it: ${e.message}")
            }
        }
        if (ready) {
            tellOnce(context, "ready $version", "Dishstash $version is downloaded", "Tap to open the app and install it.")
        } else {
            tellOnce(context, "app $version", "Dishstash $version is ready", "Your server has it already. Tap to update.")
        }
    }

    /** Not while a timer runs (Android forgets alarms with an update) or a recipe is half written. */
    private fun mayInstallNow(context: Context): Boolean {
        val open = System.currentTimeMillis() - prefs(context).getLong("open", 0L) in 0..12 * 60 * 60 * 1000L
        return AppUpdate.allowed(context) && !AppUpdate.prefs(context).getBoolean("needsTap", false) && !open &&
            CookTimers.lastEnds(context) < System.currentTimeMillis()
    }

    private fun onWifi(context: Context): Boolean {
        // by what it runs over: an adblocker makes any network look like one that costs money
        val networks = context.getSystemService(ConnectivityManager::class.java)
        val now = networks.activeNetwork?.let { networks.getNetworkCapabilities(it) } ?: return false
        return now.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) || now.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)
    }

    /** The newest Dishstash when it's later than the server's, which only its admin is told; or "". */
    private fun newest(context: Context, server: String): String = try {
        val token = SecureStore.get(context, "token")
        if (token == null) "" else ask("$server/api/update", token).optString("latest").takeIf { numbers(it) != null } ?: ""
    } catch (e: IOException) {
        ""
    } catch (e: JSONException) {
        ""
    }

    private fun ask(address: String, token: String?): JSONObject {
        val connection = URL(address).openConnection() as HttpURLConnection
        try {
            connection.connectTimeout = 15_000
            connection.readTimeout = 20_000
            connection.instanceFollowRedirects = false // the sign-in goes to this server and nowhere else
            connection.setRequestProperty("Accept", "application/json")
            connection.setRequestProperty("User-Agent", "Dishstash")
            if (token != null) connection.setRequestProperty("Authorization", "Bearer $token")
            if (connection.responseCode != 200) throw IOException("error ${connection.responseCode}")
            val said = connection.inputStream.bufferedReader().use { reader ->
                val some = CharArray(20_000)
                var got = 0
                while (got < some.size) {
                    val more = reader.read(some, got, some.size - got)
                    if (more < 0) break
                    got += more
                }
                String(some, 0, got)
            }
            return JSONObject(said)
        } catch (e: RuntimeException) { // an address it can't take
            throw IOException(e.message ?: e.javaClass.simpleName, e)
        } finally {
            connection.disconnect()
        }
    }

    private fun download(version: String, file: File, stopped: () -> Boolean) {
        val folder = file.parentFile ?: throw IOException("no folder")
        folder.deleteRecursively() // an older one, or half of one
        if (!folder.mkdirs()) throw IOException("no room for it")
        val part = File(folder, "$version.closed")
        val connection = URL("$RELEASES/v$version/${file.name}").openConnection() as HttpURLConnection
        try {
            connection.connectTimeout = 20_000
            connection.readTimeout = 60_000
            connection.setRequestProperty("User-Agent", "Dishstash")
            if (connection.responseCode != 200) throw IOException("GitHub answered with error ${connection.responseCode}")
            val whole = connection.contentLengthLong
            var got = 0L
            connection.inputStream.use { from ->
                part.outputStream().use { to ->
                    val some = ByteArray(1 shl 16)
                    while (true) {
                        val more = from.read(some)
                        if (more < 0) break
                        if (more == 0) continue
                        if (got == 0L && some[0] != 0x50.toByte()) throw IOException("what came back isn't the app")
                        if (stopped() || inFront) throw IOException("it was interrupted")
                        to.write(some, 0, more)
                        got += more
                    }
                }
            }
            if (got == 0L || (whole > 0 && got != whole)) throw IOException("it broke off")
            if (!part.renameTo(file)) throw IOException("it couldn't be saved")
        } finally {
            connection.disconnect()
            part.delete()
        }
    }

    private fun tellOnce(context: Context, what: String, title: String, text: String) {
        val kept = prefs(context)
        if (kept.getString("told", null) == what || !CookTimers.mayNotify(context)) return
        kept.edit().putString("told", what).apply()
        tell(context, title, text)
    }

    /** After it installed one by itself. */
    fun sayInstalled(context: Context) {
        val version = context.packageManager.getPackageInfo(context.packageName, 0).versionName ?: return
        if (CookTimers.mayNotify(context)) tell(context, "Dishstash is updated to $version", "Tap to see what's new.")
    }

    private fun tell(context: Context, title: String, text: String) {
        val manager = context.getSystemService(NotificationManager::class.java)
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            manager.createNotificationChannel(
                NotificationChannel(CHANNEL, "New versions", NotificationManager.IMPORTANCE_DEFAULT).apply {
                    description = "When there is a newer Dishstash. Without a sound."
                    setSound(null, null)
                    enableVibration(false)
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
                .setContentTitle(title)
                .setContentText(text)
                .setContentIntent(CookTimers.openApp(context))
                .setAutoCancel(true)
                .build(),
        )
    }

    private fun numbers(version: String): List<Int>? =
        Regex("""(\d{1,6})\.(\d{1,6})\.(\d{1,6})""").matchEntire(version)?.groupValues?.drop(1)?.map { it.toInt() }

    private fun isNewer(one: String, other: String): Boolean {
        val a = numbers(one) ?: return false
        val b = numbers(other) ?: return false
        for (i in a.indices) if (a[i] != b[i]) return a[i] > b[i]
        return false
    }
}

class UpdateJob : JobService() {
    @Volatile private var stopped = false

    override fun onStartJob(params: JobParameters): Boolean {
        stopped = false
        Thread {
            try {
                UpdateWatch.look(applicationContext) { stopped }
            } finally {
                jobFinished(params, false)
            }
        }.start()
        return true
    }

    override fun onStopJob(params: JobParameters): Boolean {
        stopped = true
        return false // the next time comes by itself
    }
}
