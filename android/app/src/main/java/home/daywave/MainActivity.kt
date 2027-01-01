package home.daywave

import android.Manifest.permission.*
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.media.*
import android.net.Uri
import android.os.*
import android.speech.tts.*
import android.view.ViewGroup.LayoutParams.*
import android.webkit.*
import android.widget.*
import java.util.Locale

class MainActivity : Activity() {
    private lateinit var web: WebView
    private lateinit var state: TextView
    private lateinit var phrase: EditText
    private var origin = ""
    private var tts: TextToSpeech? = null
    private var ready = false
    private val audio by lazy { getSystemService(AudioManager::class.java) }
    private val focus by lazy {
        AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
            .setOnAudioFocusChangeListener { if (it < 0) event("pause") }.build()
    }
    private fun event(name:String,ok:Boolean=true) = runOnUiThread {
        web.evaluateJavascript("window.dispatchEvent(new CustomEvent('daywave-$name',{detail:$ok}))",null)
    }
    private fun trusted(uri:Uri) = uri.scheme=="https" && "https://${uri.authority}"==origin
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = getSharedPreferences("terminal",MODE_PRIVATE)
        val layout = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        layout.setOnApplyWindowInsetsListener { v, i ->
            v.setPadding(i.systemWindowInsetLeft,i.systemWindowInsetTop,i.systemWindowInsetRight,i.systemWindowInsetBottom)
            i
        }
        val bar = LinearLayout(this)
        val address = EditText(this).apply {
            hint = "https://192.168.x.x:8443"
            setSingleLine()
            setText(prefs.getString("origin",""))
        }
        phrase = EditText(this).apply { setText("hey jarvis"); setSingleLine() }
        state = TextView(this).apply { text = "Mic off" }
        web = WebView(this)
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            mediaPlaybackRequiresUserGesture = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
        }
        web.webViewClient = object:WebViewClient(){
            override fun shouldOverrideUrlLoading(view:WebView,request:WebResourceRequest): Boolean {
                if(trusted(request.url)) return false
                if(request.hasGesture() && request.url.scheme=="https")
                    runCatching { startActivity(Intent(Intent.ACTION_VIEW,request.url)) }
                return true
            }
        }
        web.webChromeClient = object:WebChromeClient(){
            override fun onPermissionRequest(r:PermissionRequest){
                if(trusted(r.origin) && !WakeService.armed && checkSelfPermission(RECORD_AUDIO)==PERMISSION_GRANTED &&
                    r.resources.contentEquals(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE))) r.grant(r.resources)
                else r.deny()
            }
        }
        web.addJavascriptInterface(Speaker(),"Daywave")
        tts = TextToSpeech(this){ ready = it==TextToSpeech.SUCCESS }
        tts?.setOnUtteranceProgressListener(object:UtteranceProgressListener(){
            override fun onStart(id:String) {}
            override fun onDone(id:String) { audio.abandonAudioFocusRequest(focus); event(id) }
            override fun onError(id:String) { event(id,false) }
        })
        fun button(title:String,act:()->Unit) = Button(this).apply { text=title;setOnClickListener {act()} }
        bar.addView(address,LinearLayout.LayoutParams(0,WRAP_CONTENT,2f))
        bar.addView(button("Open"){
            val uri=Uri.parse(address.text.toString().trim())
            val ip=uri.host.orEmpty()
            if(uri.scheme=="https" && uri.userInfo==null && ip.matches(Regex("""(192\.168|10\.\d{1,3}|172\.(1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}"""))){
                origin="https://${uri.authority}"
                prefs.edit().putString("origin",origin).apply()
                web.loadUrl(origin)
            }else state.text="Use a private HTTPS IPv4 address"
        })
        bar.addView(phrase,LinearLayout.LayoutParams(0,WRAP_CONTENT,1f))
        bar.addView(button("Listen"){ arm() })
        bar.addView(button("Mute / stop"){
            stopService(Intent(this,WakeService::class.java))
            state.text="Mic off"
            event("pause")
            event("end")
        })
        layout.addView(bar)
        layout.addView(state)
        layout.addView(web,LinearLayout.LayoutParams(MATCH_PARENT,0,1f))
        setContentView(layout)
        WakeService.notifyUi = {
            state.text=it
            if(it=="Activated")event("wake")
        }
    }
    private fun arm(){
        if(origin.isEmpty()){ state.text="Open and pair first";return }
        val needed = if(Build.VERSION.SDK_INT>=33) arrayOf(RECORD_AUDIO,POST_NOTIFICATIONS) else arrayOf(RECORD_AUDIO)
        if(needed.any {checkSelfPermission(it)!=PERMISSION_GRANTED}){
            requestPermissions(needed,1)
            return
        }
        val words=phrase.text.toString().trim().lowercase()
        if(!words.matches(Regex("[a-z]+( [a-z]+){1,4}"))){state.text="Enter 2–5 English words";return}
        event("end")
        event("pause")
        startForegroundService(Intent(this,WakeService::class.java).putExtra("phrase",words))
    }
    override fun onRequestPermissionsResult(code:Int,permissions:Array<out String>,results:IntArray){
        super.onRequestPermissionsResult(code,permissions,results)
        state.text=if(results.isNotEmpty() && results.all { it==PERMISSION_GRANTED })"Tap Listen to start" else "Permission denied"
    }
    inner class Speaker {
        @JavascriptInterface fun stop(){ tts?.stop(); audio.abandonAudioFocusRequest(focus) }
        @JavascriptInterface fun speak(text:String,lang:String,speed:Float,volume:Float,id:Int){
            val engine=tts
            val voice=engine?.voices?.firstOrNull { it.locale.language==lang && !it.isNetworkConnectionRequired }
            if(!ready || engine==null || voice==null || text.length>4000 ||
                audio.requestAudioFocus(focus)!=AudioManager.AUDIOFOCUS_REQUEST_GRANTED){
                event(id.toString(),false)
                return
            }
            engine.voice=voice
            engine.setSpeechRate(speed.coerceIn(.5f,2f))
            val params=Bundle().apply{putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME,volume.coerceIn(0f,1f))}
            if(engine.speak(text,TextToSpeech.QUEUE_FLUSH,params,id.toString())==TextToSpeech.ERROR)event(id.toString(),false)
        }
    }
    override fun onDestroy(){
        WakeService.notifyUi=null
        stopService(Intent(this,WakeService::class.java))
        tts?.shutdown()
        audio.abandonAudioFocusRequest(focus)
        web.destroy()
        super.onDestroy()
    }
}
