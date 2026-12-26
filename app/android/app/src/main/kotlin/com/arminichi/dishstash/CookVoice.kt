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

/**
 * Hands-free cooking: plays a step read by the server's AI, or reads it with the phone's own voice, and listens for "next" with the phone's own speech
 * recognition. Nothing is recorded or sent to the Dishstash server.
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

    // the phone's own variety of a language when it speaks it ("en" on an Australian phone is Australian English)
    private fun locale(code: String): Locale {
        val phone = Locale.getDefault()
        return if (phone.language == code) phone else Locale.forLanguageTag(code)
    }

    // speaking ---------------------------------------------------------------------------------------------------

    fun play(sound: ByteArray, result: MethodChannel.Result) {
        stopListening()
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
            finishSpeaking("error")
        } catch (e: IllegalStateException) {
            finishSpeaking("error")
        }
    }

    /** Whatever is being said stops. */
    private fun quiet() {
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
        stopListening()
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
        val result = speaking ?: return
        speaking = null
        result.success(how)
    }

    // listening --------------------------------------------------------------------------------------------------

    fun canListen(): Boolean = SpeechRecognizer.isRecognitionAvailable(context)

    fun listen(code: String) {
        language = code
        wanted = true
        failures = 0
        startEars()
    }

    private fun startEars() {
        if (!wanted) return
        ears?.destroy()
        val recognizer = SpeechRecognizer.createSpeechRecognizer(context)
        ears = recognizer
        recognizer.setRecognitionListener(object : RecognitionListener {
            private fun mine() = ears === recognizer && wanted

            private fun heard(results: Bundle?) {
                val said = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
                if (mine() && !said.isNullOrBlank()) {
                    failures = 0
                    tell("heard", said)
                }
            }

            private fun again(after: Long) {
                main.postDelayed({ if (mine()) startEars() }, after)
            }

            override fun onResults(results: Bundle?) {
                heard(results)
                again(150)
            }

            override fun onPartialResults(partial: Bundle?) = heard(partial)
            override fun onSegmentResults(segment: Bundle) = heard(segment)
            override fun onEndOfSegmentedSession() = again(150)

            override fun onError(error: Int) {
                if (!mine()) return
                when (error) {
                    // nobody said anything: keep listening
                    SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> again(150)
                    SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> giveUp("permission")
                    ERROR_LANGUAGE_NOT_SUPPORTED, ERROR_LANGUAGE_UNAVAILABLE -> giveUp("language")
                    else -> {
                        failures++
                        // some phones say they can listen in one long session and then can't
                        if (failures == 2) longSession = false
                        if (failures > 6) giveUp("error") else again(500L * failures)
                    }
                }
            }

            override fun onReadyForSpeech(params: Bundle?) = Unit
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
            .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, context.packageName)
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
    }
}
