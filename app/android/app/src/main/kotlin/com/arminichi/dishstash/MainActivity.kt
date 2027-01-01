package com.arminichi.dishstash

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.WindowManager
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.io.IOException

/**
 * Hands links shared from other apps (Instagram, TikTok, Chrome) and dishstash:// links to the Flutter app,
 * and gives it a few phone features: the share sheet, opening a link, keeping the screen on while cooking,
 * cooking timers, evening reminders, and reading steps aloud and listening for "next".
 */
class MainActivity : FlutterActivity() {
    private var channel: MethodChannel? = null
    private var pendingShare: String? = null
    private var pendingSignIn: MethodChannel.Result? = null
    private var voice: CookVoice? = null
    private var afterPermission: ((Boolean) -> Unit)? = null

    companion object {
        private const val SIGN_IN_REQUEST = 4101
        private const val PERMISSION_REQUEST = 4102
    }

    /** Runs [then] with whether the person allows [permission], asking them when they haven't said yet. */
    private fun withPermission(permission: String, then: (Boolean) -> Unit) {
        if (checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED) {
            then(true)
        } else if (afterPermission != null) {
            then(false) // already asking about something else
        } else {
            afterPermission = then
            requestPermissions(arrayOf(permission), PERMISSION_REQUEST)
        }
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode != PERMISSION_REQUEST) return
        val then = afterPermission ?: return
        afterPermission = null
        then(grantResults.isNotEmpty() && grantResults[0] == PackageManager.PERMISSION_GRANTED)
    }

    private fun startTimer(id: Int, label: String, ends: Long, seconds: Int, result: MethodChannel.Result) {
        val start = {
            if (CookTimers.mayNotify(this)) {
                CookTimers.start(applicationContext, id, label, ends)
                result.success("ok")
            } else {
                result.success(if (CookTimers.startInClock(this, label, seconds)) "clock" else "none")
            }
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            withPermission(Manifest.permission.POST_NOTIFICATIONS) { start() }
        } else {
            start()
        }
    }

    override fun onStart() {
        super.onStart()
        UpdateWatch.inFront = true
        AppUpdate.notNow(applicationContext) // never closes the app under somebody
        UpdateWatch.seen(applicationContext)
    }

    override fun onPause() {
        super.onPause()
        KitchenWidget.refresh(applicationContext) // older Androids can take ten seconds to get to onStop
    }

    override fun onStop() {
        UpdateWatch.inFront = false
        KitchenWidget.refresh(applicationContext) // the plan or the list may have changed
        super.onStop()
    }

    /** Copying it takes a moment, so not on the thread that draws. */
    private fun installUpdate(path: String, result: MethodChannel.Result) {
        Thread {
            val problem = try {
                AppUpdate.install(applicationContext, File(path), asked = true)
                ""
            } catch (e: IOException) {
                e.message ?: "it couldn't be read"
            }
            runOnUiThread { result.success(problem) }
        }.start()
    }

    override fun onDestroy() {
        AppUpdate.tell = null
        CookSteps.tell = null
        CookSteps.hide(applicationContext)
        voice?.close()
        voice = null
        super.onDestroy()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        // Only a fresh launch carries a new share; a re-created screen would repeat the old one.
        if (savedInstanceState == null) {
            pendingShare = incomingText(intent)
        }
        super.onCreate(savedInstanceState)
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        val methodChannel = MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "dishstash/native")
        val cookVoice = CookVoice(applicationContext) { method, said -> methodChannel.invokeMethod(method, said) }
        voice = cookVoice
        AppUpdate.tell = { said -> runOnUiThread { methodChannel.invokeMethod("updateStopped", said) } }
        CookSteps.tell = { what -> runOnUiThread { methodChannel.invokeMethod("cookStep", what) } }
        methodChannel.setMethodCallHandler { call, result ->
            when (call.method) {
                "takeShare" -> {
                    val text = pendingShare
                    pendingShare = null
                    result.success(text)
                }
                "shareText" -> {
                    val text = call.argument<String>("text") ?: ""
                    val subject = call.argument<String>("subject")
                    val send = Intent(Intent.ACTION_SEND).apply {
                        type = "text/plain"
                        putExtra(Intent.EXTRA_TEXT, text)
                        if (subject != null) putExtra(Intent.EXTRA_SUBJECT, subject)
                    }
                    startActivity(Intent.createChooser(send, null))
                    result.success(null)
                }
                "openUrl" -> {
                    // web pages only: a recipe's link can't open anything else on the phone
                    val uri = Uri.parse(call.argument<String>("url") ?: "")
                    result.success(uri.scheme?.lowercase() in setOf("http", "https") && try {
                        startActivity(Intent(Intent.ACTION_VIEW, uri))
                        true
                    } catch (e: RuntimeException) { // no browser, or one that refuses
                        false
                    })
                }
                "keepScreenOn" -> {
                    val on = call.argument<Boolean>("on") ?: false
                    if (on) {
                        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                    } else {
                        window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                    }
                    result.success(null)
                }
                "signIn" -> {
                    // One sign-in page at a time; a second tap while one is open is ignored.
                    if (pendingSignIn != null) {
                        result.success(null)
                    } else {
                        pendingSignIn = result
                        val open = Intent(this, LoginActivity::class.java)
                            .putExtra(LoginActivity.EXTRA_PLATFORM, call.argument<String>("platform") ?: "")
                        startActivityForResult(open, SIGN_IN_REQUEST)
                    }
                }
                // left out of Google's phone backup: the server has it all, and photos would fill the backup's 25 MB
                "androidVersion" -> result.success(Build.VERSION.RELEASE)
                "filesFolder" -> result.success(noBackupFilesDir.absolutePath)
                "startTimer" -> startTimer(
                    call.argument<Int>("id") ?: 0,
                    call.argument<String>("label") ?: "",
                    call.argument<Number>("ends")?.toLong() ?: 0L,
                    call.argument<Int>("seconds") ?: 0,
                    result,
                )
                "cancelTimer" -> {
                    CookTimers.cancel(applicationContext, call.argument<Int>("id") ?: 0)
                    result.success(null)
                }
                "mayNotify" -> {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                        withPermission(Manifest.permission.POST_NOTIFICATIONS) { result.success(CookTimers.mayNotify(this)) }
                    } else {
                        result.success(CookTimers.mayNotify(this))
                    }
                }
                "mayInstall" -> result.success(AppUpdate.allowed(this))
                "allowInstall" -> {
                    result.success(try {
                        startActivity(AppUpdate.permissionPage(this))
                        true
                    } catch (e: android.content.ActivityNotFoundException) {
                        false
                    })
                }
                "installUpdate" -> installUpdate(call.argument<String>("path") ?: "", result)
                "installLater" -> {
                    AppUpdate.later(applicationContext, call.argument<String>("path") ?: "")
                    result.success(null)
                }
                // Android wanted a tap for the last one it was to do by itself
                "updateNeedsTap" -> result.success(AppUpdate.prefs(this).getBoolean("needsTap", false))
                "watchUpdates" -> {
                    UpdateWatch.set(
                        applicationContext,
                        call.argument<String>("server") ?: "",
                        call.argument<String>("mode") ?: "tell",
                        call.argument<Boolean>("admin") ?: false,
                    )
                    result.success(null)
                }
                "leftOpen" -> {
                    UpdateWatch.left(applicationContext, call.argument<Boolean>("open") ?: false)
                    result.success(null)
                }
                "takeUpdateNotes" -> result.success(UpdateWatch.takeNotes(applicationContext))
                "notificationsOn" -> result.success(CookTimers.mayNotify(this))
                "notificationSettings" -> {
                    result.success(try {
                        startActivity(
                            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                                Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                                    .putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, packageName)
                            } else {
                                Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName"))
                            },
                        )
                        true
                    } catch (e: android.content.ActivityNotFoundException) {
                        false
                    })
                }
                "setEvenings" -> {
                    Evenings.set(applicationContext, call.argument<String>("evenings") ?: "[]")
                    result.success(null)
                }
                "cookStep" -> {
                    CookSteps.show(
                        applicationContext,
                        call.argument<String>("title") ?: "",
                        call.argument<String>("text") ?: "",
                        call.argument<String>("next") ?: "Next",
                        call.argument<String>("timer") ?: "",
                        call.argument<Number>("ends")?.toLong() ?: 0L,
                        call.argument<Boolean>("buzz") ?: false,
                    )
                    result.success(null)
                }
                "cookDone" -> {
                    CookSteps.hide(applicationContext)
                    result.success(null)
                }
                "canAddWidget" -> result.success(KitchenWidget.canAdd(applicationContext))
                "addWidget" -> result.success(KitchenWidget.add(applicationContext))
                "printPage" -> result.success(
                    PagePrinter.print(
                        this,
                        call.argument<String>("title") ?: "",
                        call.argument<String>("html") ?: "",
                        call.argument<String>("server") ?: "",
                    ),
                )
                "mayListen" -> {
                    if (cookVoice.canListen()) {
                        withPermission(Manifest.permission.RECORD_AUDIO) { result.success(it) }
                    } else {
                        result.success(false)
                    }
                }
                "speak" -> cookVoice.speak(call.argument<String>("text") ?: "", call.argument<String>("language") ?: "en", result)
                "play" -> cookVoice.play(call.argument<ByteArray>("sound") ?: ByteArray(0), result)
                "listen" -> {
                    cookVoice.listen(
                        call.argument<String>("language") ?: "en",
                        call.argument<List<String>>("words") ?: emptyList(),
                        call.argument<Boolean>("fresh") ?: false,
                    )
                    result.success(null)
                }
                "quiet" -> {
                    cookVoice.quiet()
                    result.success(null)
                }
                "hush" -> {
                    cookVoice.hush()
                    result.success(null)
                }
                "forgetSignIns" -> {
                    LoginActivity.forgetAll()
                    result.success(null)
                }
                "secureGet" -> result.success(SecureStore.get(applicationContext, call.argument<String>("key") ?: ""))
                "secureSet" -> {
                    SecureStore.put(applicationContext, call.argument<String>("key") ?: "", call.argument<String>("value") ?: "")
                    KitchenWidget.refresh(applicationContext)
                    result.success(null)
                }
                "secureDelete" -> {
                    SecureStore.remove(applicationContext, call.argument<String>("key") ?: "")
                    KitchenWidget.refresh(applicationContext) // signed out: the widget forgets too
                    result.success(null)
                }
                // how this phone names itself under Signed-in phones, e.g. "Google Pixel 11 Pro XL"
                "deviceName" -> {
                    val maker = android.os.Build.MANUFACTURER.replaceFirstChar { it.uppercase() }
                    val model = android.os.Build.MODEL
                    result.success(if (model.startsWith(maker, ignoreCase = true)) model else "$maker $model")
                }
                else -> result.notImplemented()
            }
        }
        channel = methodChannel
        // each change of the network Android uses, for the app's log
        EventChannel(flutterEngine.dartExecutor.binaryMessenger, "dishstash/network")
            .setStreamHandler(NetworkWatcher(applicationContext))
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != SIGN_IN_REQUEST) return
        val result = pendingSignIn ?: return
        pendingSignIn = null
        result.success(if (resultCode == RESULT_OK) data?.getStringExtra(LoginActivity.EXTRA_COOKIES) else null)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        val text = incomingText(intent) ?: return
        val methodChannel = channel
        if (methodChannel != null) {
            methodChannel.invokeMethod("shared", text)
        } else {
            pendingShare = text
        }
    }

    private fun incomingText(intent: Intent?): String? {
        if (intent == null) return null
        // Reopening the app from Recents repeats the intent that first opened it; that share was already handled.
        if ((intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0) return null
        return when (intent.action) {
            Intent.ACTION_SEND -> {
                val text = intent.getStringExtra(Intent.EXTRA_TEXT)
                val subject = intent.getStringExtra(Intent.EXTRA_SUBJECT)
                if (text.isNullOrBlank()) subject else text
            }
            Intent.ACTION_VIEW -> intent.dataString
            else -> null
        }
    }
}
