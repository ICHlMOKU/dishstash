package com.arminichi.dishstash

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.net.NetworkCapabilities
import android.os.Build
import android.os.Handler
import android.os.Looper
import io.flutter.plugin.common.EventChannel

/**
 * Tells the app each time Android changes the network it uses for the internet: which one (Wi-Fi, mobile data),
 * whether it actually reaches the internet, the Wi-Fi signal and its DNS. The app writes these in its log, so a
 * dropped connection shows what dropped (asked for on 18 Dec, after the phone lost every connection for a minute
 * while the server and the home internet stayed up).
 */
class NetworkWatcher(context: Context) : EventChannel.StreamHandler {
    private val connectivity = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
    private val main = Handler(Looper.getMainLooper())
    private var sink: EventChannel.EventSink? = null
    private var callback: ConnectivityManager.NetworkCallback? = null

    override fun onListen(arguments: Any?, events: EventChannel.EventSink?) {
        sink = events
        val watch = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) {
                send("available", network, null, null)
            }

            override fun onLost(network: Network) {
                send("lost", network, null, null)
            }

            override fun onCapabilitiesChanged(network: Network, capabilities: NetworkCapabilities) {
                send("changed", network, capabilities, null)
            }

            override fun onLinkPropertiesChanged(network: Network, properties: LinkProperties) {
                send("changed", network, null, properties)
            }
        }
        callback = watch
        try {
            connectivity.registerDefaultNetworkCallback(watch)
        } catch (e: Exception) {
            events?.success(mapOf("event" to "error", "message" to (e.message ?: e.toString())))
        }
    }

    override fun onCancel(arguments: Any?) {
        val watch = callback
        if (watch != null) {
            try {
                connectivity.unregisterNetworkCallback(watch)
            } catch (e: Exception) {
                // already gone
            }
        }
        callback = null
        sink = null
    }

    private fun send(event: String, network: Network, capabilities: NetworkCapabilities?, link: LinkProperties?) {
        val caps = capabilities ?: try {
            connectivity.getNetworkCapabilities(network)
        } catch (e: Exception) {
            null
        }
        val props = link ?: try {
            connectivity.getLinkProperties(network)
        } catch (e: Exception) {
            null
        }
        val info = HashMap<String, Any?>()
        info["event"] = event
        if (caps != null && event != "lost") {
            info["transport"] = when {
                caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "wifi"
                caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> "mobile"
                caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET) -> "ethernet"
                else -> "other"
            }
            info["vpn"] = caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
            info["validated"] = caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                val signal = caps.signalStrength
                if (signal != NetworkCapabilities.SIGNAL_STRENGTH_UNSPECIFIED) info["signal"] = signal
            }
        }
        if (props != null && event != "lost") {
            info["dns"] = props.dnsServers.mapNotNull { it.hostAddress }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                val name = props.privateDnsServerName
                info["privateDns"] = when {
                    name != null -> "strict ($name)"
                    props.isPrivateDnsActive -> "automatic"
                    else -> "off"
                }
            }
        }
        main.post { sink?.success(info) }
    }
}
