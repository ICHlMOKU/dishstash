package com.arminichi.dishstash

import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.MediaPlayer
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.speech.tts.Voice
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.io.IOException
import java.util.Locale
import org.json.JSONArray
import org.json.JSONObject

/**
 * Hands-free cooking: plays a step read by the server's AI, or reads it with the phone's own voice, and listens for
 * "next" with the phone's own speech recognition, also while a step is being read, so nobody has to wait for their
 * turn. Nothing is recorded or sent to the Dishstash server.
 */
class CookVoice(private val context: Context, private val tell: (method: String, said: String) -> Unit) {
    private val main = Handler(Looper.getMainLooper())
    private var voice: TextToSpeech? = null
    private var voiceReady: Boolean? = null
    private val waiting = mutableListOf<() -> Unit>()
    private var speaking: MethodChannel.Result? = null
    private var utterance = 0
    private var player: MediaPlayer? = null

    private var ears: SpeechRecognizer? = null
    private var wanted = false
    private var language = "en"
    private var longSession = Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
    private var failures = 0
    private var session = 0
    private var announce = false
    private var words: List<String> = emptyList()

    // the phone's own variety of a language when it speaks it ("en" on an Australian phone is Australian English)
    private fun locale(code: String): Locale {
        val phone = Locale.getDefault()
        return if (phone.language == code) phone else Locale.forLanguageTag(code)
    }

    // speaking ---------------------------------------------------------------------------------------------------

    fun play(sound: ByteArray, result: MethodChannel.Result) {
        quiet()
        speaking = result
        val file = File(context.cacheDir, "step.mp3")
        val playing = MediaPlayer()
        player = playing
        playing.setOnCompletionListener { if (player === it) finishSpeaking("done") }
        playing.setOnErrorListener { it, _, _ ->
            if (player === it) finishSpeaking("error")
            true
        }
        playing.setOnPreparedListener { if (player === it) it.start() }
        try {
            file.writeBytes(sound)
            playing.setAudioAttributes(
                AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build(),
            )
            playing.setDataSource(file.absolutePath)
            playing.prepareAsync()
        } catch (e: IOException) {
            giveUp(playing)
        } catch (e: IllegalStateException) {
            giveUp(playing)
        }
    }

    private fun giveUp(playing: MediaPlayer) {
        playing.release()
        if (player === playing) player = null
        finishSpeaking("error")
    }

    /** Whatever is being said stops. */
    fun quiet() {
        player?.release()
        player = null
        voice?.stop()
        finishSpeaking("stopped")
    }

    /** The best voice this phone has for a language: its natural ones first, not the default robot. */
    private fun bestVoice(tts: TextToSpeech, wanted: Locale): Voice? = try {
        tts.voices.orEmpty()
            .filter { it.locale.language == wanted.language && TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED !in it.features }
            .maxWithOrNull(compareBy({ it.quality }, { it.isNetworkConnectionRequired }, { it.locale.country == wanted.country }))
    } catch (e: RuntimeException) {
        null // some voice engines fail to list their voices
    }

    fun speak(text: String, code: String, result: MethodChannel.Result) {
        quiet()
        speaking = result
        withVoice {
            val tts = voice
            if (speaking !== result) return@withVoice // something else was asked for meanwhile
            if (voiceReady != true || tts == null || tts.isLanguageAvailable(locale(code)) < TextToSpeech.LANG_AVAILABLE) {
                finishSpeaking("no-voice")
                return@withVoice
            }
            tts.language = locale(code)
            bestVoice(tts, locale(code))?.let { tts.voice = it }
            tts.setSpeechRate(0.95f)
            utterance++
            val said = tts.speak(text.take(TextToSpeech.getMaxSpeechInputLength() - 1), TextToSpeech.QUEUE_FLUSH, null, "$utterance")
            if (said != TextToSpeech.SUCCESS) finishSpeaking("no-voice")
        }
    }

    private fun withVoice(then: () -> Unit) {
        if (voiceReady != null) return then()
        waiting.add(then)
        if (voice != null) return
        voice = TextToSpeech(context) { status ->
            main.post {
                voiceReady = status == TextToSpeech.SUCCESS
                voice?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                    override fun onStart(id: String?) = Unit
                    override fun onDone(id: String?) = ended(id)

                    @Deprecated("Deprecated in Java")
                    override fun onError(id: String?) = ended(id)
                    override fun onError(id: String?, code: Int) = ended(id)
                })
                val ready = waiting.toList()
                waiting.clear()
                ready.forEach { it() }
            }
        }
    }

    private fun ended(id: String?) {
        main.post { if (id == "$utterance") finishSpeaking("done") }
    }

    private fun finishSpeaking(how: String) {
        File(context.cacheDir, "step.mp3").delete()
        val result = speaking ?: return
        speaking = null
        result.success(how)
    }

    // listening --------------------------------------------------------------------------------------------------

    fun canListen(): Boolean = SpeechRecognizer.isRecognitionAvailable(context)

    /**
     * Listens until told otherwise. [fresh] starts over, so what was said before a command isn't heard again; otherwise
     * listening that is already going simply goes on.
     */
    fun listen(code: String, hints: List<String>, fresh: Boolean) {
        if (wanted && !fresh && code == language && ears != null) return
        language = code
        words = hints
        if (!wanted) {
            failures = 0
            announce = true
        }
        wanted = true
        startEars()
    }

    private fun startEars() {
        if (!wanted) return
        ears?.destroy()
        val recognizer = SpeechRecognizer.createSpeechRecognizer(context)
        ears = recognizer
        val mySession = ++session
        recognizer.setRecognitionListener(object : RecognitionListener {
            private fun mine() = ears === recognizer && wanted

            /** Everything the phone thinks it may have been, best guess first: "next" is often its second guess. */
            private fun heard(results: Bundle?, finished: Boolean) {
                val said = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.filter { it.isNotBlank() }
                if (!mine() || said.isNullOrEmpty()) return
                failures = 0
                tell("heard", JSONObject().put("session", mySession).put("final", finished).put("texts", JSONArray(said)).toString())
            }

            private fun again(after: Long) {
                main.postDelayed({ if (mine()) startEars() }, after)
            }

            override fun onResults(results: Bundle?) {
                heard(results, true)
                again(100)
            }

            override fun onPartialResults(partial: Bundle?) = heard(partial, false)
            override fun onSegmentResults(segment: Bundle) = heard(segment, true)
            override fun onEndOfSegmentedSession() = again(100)

            override fun onError(error: Int) {
                if (!mine()) return
                when (error) {
                    // nobody said anything: keep listening
                    SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> again(100)
                    SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> giveUp("permission")
                    ERROR_LANGUAGE_NOT_SUPPORTED, ERROR_LANGUAGE_UNAVAILABLE -> giveUp("language")
                    else -> {
                        failures++
                        tell("voiceNote", "the phone's speech recognition stopped (${errorName(error)}), try $failures")
                        // some phones say they can listen in one long session and then can't
                        if (failures == 2 && error != SpeechRecognizer.ERROR_RECOGNIZER_BUSY) longSession = false
                        if (failures > 6) giveUp("error") else again(500L * failures)
                    }
                }
            }

            override fun onReadyForSpeech(params: Bundle?) {
                if (!mine() || !announce) return
                announce = false
                tell("voiceNote", "listening in ${locale(language).toLanguageTag()}, in ${if (longSession) "one long session" else "short ones"}")
            }

            override fun onBeginningOfSpeech() = Unit
            override fun onRmsChanged(level: Float) = Unit
            override fun onBufferReceived(buffer: ByteArray?) = Unit
            override fun onEndOfSpeech() = Unit
            override fun onEvent(type: Int, params: Bundle?) = Unit
        })
        val ask = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, locale(language).toLanguageTag())
            .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5)
            .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, context.packageName)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU && words.isNotEmpty()) {
            // the words that mean something here, so "next" isn't written down as "necks"
            ask.putStringArrayListExtra(RecognizerIntent.EXTRA_BIASING_STRINGS, ArrayList(words))
        }
        if (longSession && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            // one long session instead of starting again (with its beep) every few seconds
            ask.putExtra(RecognizerIntent.EXTRA_SEGMENTED_SESSION, RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS)
                .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 10 * 60 * 1000)
        }
        try {
            recognizer.startListening(ask)
        } catch (e: SecurityException) {
            giveUp("permission")
        }
    }

    private fun giveUp(why: String) {
        stopListening()
        tell("voiceStopped", why)
    }

    private fun stopListening() {
        wanted = false
        ears?.destroy()
        ears = null
    }

    /** Quiet: stops talking and listening. */
    fun hush() {
        stopListening()
        quiet()
    }

    fun close() {
        hush()
        voice?.shutdown()
        voice = null
        voiceReady = null
    }

    companion object {
        // SpeechRecognizer's own names for these arrived in Android 12
        private const val ERROR_LANGUAGE_NOT_SUPPORTED = 12
        private const val ERROR_LANGUAGE_UNAVAILABLE = 13

        private fun errorName(error: Int): String = when (error) {
            SpeechRecognizer.ERROR_NETWORK_TIMEOUT -> "network too slow"
            SpeechRecognizer.ERROR_NETWORK -> "no network"
            SpeechRecognizer.ERROR_AUDIO -> "microphone problem"
            SpeechRecognizer.ERROR_SERVER -> "Google's side failed"
            SpeechRecognizer.ERROR_CLIENT -> "client error"
            SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> "busy"
            10 -> "too many requests"
            11 -> "disconnected"
            else -> "error $error"
        }
    }
}
