package home.daywave

import android.app.*
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.IBinder
import org.json.JSONArray
import org.json.JSONObject
import org.vosk.Model
import org.vosk.Recognizer
import org.vosk.android.RecognitionListener
import org.vosk.android.SpeechService
import org.vosk.android.StorageService

interface WakeEngine : AutoCloseable {
    fun listen(model: Model, phrase: String, wake: () -> Unit, fail: () -> Unit)
}

class LocalWake : WakeEngine, RecognitionListener {
    private var service: SpeechService? = null
    private var recognizer: Recognizer? = null
    private lateinit var phrase: String
    private lateinit var onWake: () -> Unit
    private lateinit var onFail: () -> Unit
    override fun listen(model: Model, phrase: String, wake: () -> Unit, fail: () -> Unit) {
        this.phrase = phrase
        onWake = wake
        onFail = fail
        val grammar = JSONArray(listOf(phrase, "$phrase today news", "[unk]")).toString()
        val rec = Recognizer(model, 16000f, grammar)
        recognizer = rec
        val speech = SpeechService(rec, 16000f)
        service = speech
        if (!speech.startListening(this)) fail()
    }
    private fun detect(json: String, key: String) {
        if (service != null && matchesWake(JSONObject(json).optString(key), phrase)) onWake()
    }
    override fun onPartialResult(json: String) = detect(json, "partial")
    override fun onResult(json: String) = detect(json, "text")
    override fun onFinalResult(json: String) = detect(json, "text")
    override fun onError(e: Exception) = onFail()
    override fun onTimeout() = onFail()
    override fun close() {
        val active = service
        service = null
        active?.cancel()
        active?.shutdown()
        recognizer?.close()
        recognizer = null
    }
}

class WakeService : Service() {
    companion object {
        var notifyUi: ((String) -> Unit)? = null
        var armed = false
        const val STOP = "home.daywave.STOP"
    }
    private var model: Model? = null
    private val engine: WakeEngine = LocalWake()
    private var loading = false
    override fun onBind(intent: Intent): IBinder? = null
    override fun onStartCommand(intent: Intent?, flags: Int, id: Int): Int {
        if (intent == null || intent.action == STOP) {
            finish("Stopped")
            return START_NOT_STICKY
        }
        if (armed) return START_NOT_STICKY
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel("wake","Local microphone",NotificationManager.IMPORTANCE_LOW))
        val stop = PendingIntent.getService(this,0,Intent(this,WakeService::class.java).setAction(STOP),PendingIntent.FLAG_IMMUTABLE)
        val phrase = intent.getStringExtra("phrase") ?: "hey jarvis"
        val notification = Notification.Builder(this,"wake")
            .setContentTitle("Daywave · Local mic on")
            .setContentText("Listening for “$phrase”").setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setOngoing(true).addAction(Notification.Action.Builder(null,"Mute and stop",stop).build()).build()
        startForeground(1,notification,ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE)
        armed = true
        notifyUi?.invoke("Loading local model")
        if (model != null) startEngine(phrase)
        else if (!loading) {
            loading = true
            StorageService.unpack(this,"model-en-us","model",{ loaded ->
                loading = false
                if (!armed) loaded.close()
                else {
                    model = loaded
                    startEngine(phrase)
                }
            }, { finish("Model unavailable") })
        }
        return START_NOT_STICKY
    }
    private fun startEngine(phrase: String) {
        try {
            notifyUi?.invoke("Listening locally")
            engine.listen(model!!,phrase,{finish("Activated")},{finish("Mic unavailable")})
        } catch (_: Exception) { finish("Local recognition failed") }
    }
    private fun finish(message: String) {
        armed = false
        engine.close()
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
        notifyUi?.invoke(message)
    }
    override fun onDestroy() {
        armed = false
        engine.close()
        model?.close()
        super.onDestroy()
    }
}
