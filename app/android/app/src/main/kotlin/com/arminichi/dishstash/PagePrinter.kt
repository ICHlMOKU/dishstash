package com.arminichi.dishstash

import android.app.Activity
import android.content.Context
import android.print.PrintAttributes
import android.print.PrintManager
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient

/** Opens Android's print window for a page the server made for paper. It can also save it as a PDF. */
object PagePrinter {
    private var page: WebView? = null // kept while it is printed

    fun print(activity: Activity, title: String, html: String, server: String): Boolean {
        val manager = activity.getSystemService(Context.PRINT_SERVICE) as? PrintManager ?: return false
        val view = try {
            WebView(activity)
        } catch (e: RuntimeException) { // no web view on this phone, or it's being updated
            return false
        }
        view.settings.javaScriptEnabled = false
        view.settings.allowFileAccess = false
        view.settings.allowContentAccess = false
        var opened = false
        view.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) = true // it only shows what it was given

            override fun onPageFinished(view: WebView, url: String?) {
                if (opened || activity.isFinishing) return
                opened = true
                try {
                    manager.print(title.ifEmpty { "Dishstash" }, view.createPrintDocumentAdapter(title.ifEmpty { "Dishstash" }), PrintAttributes.Builder().build())
                } catch (e: RuntimeException) { // a phone whose print service is switched off
                    page = null
                }
            }
        }
        page = view
        view.loadDataWithBaseURL("$server/", html, "text/html", "utf-8", null)
        return true
    }
}
