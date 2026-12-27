package com.arminichi.dishstash

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.util.TypedValue
import android.view.Gravity
import android.view.ViewGroup
import android.webkit.CookieManager
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebStorage
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import android.window.OnBackInvokedDispatcher

/**
 * Shows Instagram's or TikTok's own sign-in page. The person types their password into that site's page
 * (Dishstash never sees it); once the site has signed them in, the site's cookies are handed back to the
 * Flutter app, which sends them to the Dishstash server so it can download videos as that person.
 */
class LoginActivity : Activity() {
    companion object {
        const val EXTRA_PLATFORM = "platform"
        const val EXTRA_COOKIES = "cookies"

        private data class Site(val name: String, val loginUrl: String, val cookieUrl: String, val sessionCookies: List<String>)

        private val SITES = mapOf(
            "instagram" to Site("Instagram", "https://www.instagram.com/accounts/login/", "https://www.instagram.com", listOf("sessionid")),
            "tiktok" to Site("TikTok", "https://www.tiktok.com/login", "https://www.tiktok.com", listOf("sessionid", "sessionid_ss", "sid_tt")),
            "facebook" to Site("Facebook", "https://m.facebook.com/login/", "https://www.facebook.com", listOf("c_user")),
        )

        /** Signs out of every site inside the app by forgetting every cookie its sign-in pages stored. */
        fun forgetAll() {
            val cookies = CookieManager.getInstance()
            cookies.removeAllCookies(null)
            cookies.flush()
            WebStorage.getInstance().deleteAllData()
        }
    }

    private lateinit var web: WebView
    private lateinit var site: Site
    private val handler = Handler(Looper.getMainLooper())
    private var finished = false
    private val poll = object : Runnable {
        override fun run() {
            checkSignedIn()
            if (!finished) handler.postDelayed(this, 1000)
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val found = SITES[intent.getStringExtra(EXTRA_PLATFORM) ?: ""]
        if (found == null) {
            setResult(RESULT_CANCELED)
            finish()
            return
        }
        site = found

        val cookies = CookieManager.getInstance()
        cookies.setAcceptCookie(true)

        web = WebView(this)
        cookies.setAcceptThirdPartyCookies(web, true)
        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        web.settings.allowFileAccess = false
        web.settings.allowContentAccess = false
        // Look like Chrome on this phone rather than an in-app web view, which some sign-in pages refuse.
        web.settings.userAgentString = web.settings.userAgentString
            .replace("; wv)", ")")
            .replace(Regex("""Version/\d+(\.\d+)*\s"""), "")
        web.webChromeClient = WebChromeClient()
        web.webViewClient = object : WebViewClient() {
            /** Only protected web pages: no files of the phone, no other apps, no plain http. */
            override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean =
                request?.url?.scheme?.lowercase() != "https"

            override fun onPageFinished(view: WebView?, url: String?) {
                checkSignedIn()
            }
        }

        setContentView(layout())
        if (Build.VERSION.SDK_INT >= 33) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT) { goBack() }
        }
        web.loadUrl(site.loginUrl)
        handler.postDelayed(poll, 1000)
    }

    private fun dp(value: Int): Int =
        TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value.toFloat(), resources.displayMetrics).toInt()

    private fun layout(): LinearLayout {
        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setBackgroundColor(Color.parseColor("#1E2A24"))
            setPadding(dp(16), dp(36), dp(8), dp(8))
        }
        val title = TextView(this).apply {
            text = "Sign in to ${site.name}"
            setTextColor(Color.WHITE)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 18f)
        }
        val cancel = Button(this).apply {
            text = "Cancel"
            setTextColor(Color.parseColor("#E39B12"))
            setBackgroundColor(Color.TRANSPARENT)
            setOnClickListener {
                setResult(RESULT_CANCELED)
                finish()
            }
        }
        bar.addView(title, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        bar.addView(cancel)

        return LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(bar, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
            addView(web, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        }
    }

    /** Done as soon as the site has given this phone its signed-in cookie. */
    private fun checkSignedIn() {
        if (finished) return
        val header = CookieManager.getInstance().getCookie(site.cookieUrl) ?: return
        val names = header.split(";").mapNotNull { part ->
            val pieces = part.trim().split("=", limit = 2)
            if (pieces.size == 2 && pieces[1].isNotBlank()) pieces[0] else null
        }
        if (names.none { it in site.sessionCookies }) return
        finished = true
        forgetAll() // the server has it now: the next person to sign in on this phone starts with an empty page
        setResult(RESULT_OK, Intent().putExtra(EXTRA_COOKIES, header))
        finish()
    }

    /** Back steps back inside the sign-in pages, then closes them without signing in. */
    private fun goBack() {
        if (::web.isInitialized && web.canGoBack()) {
            web.goBack()
        } else {
            setResult(RESULT_CANCELED)
            finish()
        }
    }

    @Deprecated("Android 12 and older send back presses here")
    override fun onBackPressed() {
        goBack()
    }

    override fun onDestroy() {
        handler.removeCallbacks(poll)
        if (::web.isInitialized) {
            web.stopLoading()
            web.destroy()
        }
        super.onDestroy()
    }
}
