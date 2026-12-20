package com.rafiqi.games

import android.app.Activity
import android.os.Bundle
import android.content.Intent
import android.net.Uri
import android.Manifest
import android.content.pm.PackageManager
import android.webkit.*
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.RecognitionListener
import android.speech.SpeechRecognizer.RESULTS_RECOGNITION
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Button
import android.view.View
import android.provider.Settings
import java.util.Locale

class MainActivity : Activity() {

    private lateinit var web: WebView
    private var fileCallback: ValueCallback<Array<Uri>>? = null
    private var speechRecognizer: SpeechRecognizer? = null

    private val FILE_REQUEST = 100
    private val AUDIO_PERMISSION = 101
    private val OVERLAY_PERMISSION = 102

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val layout = LinearLayout(this)
        layout.orientation = LinearLayout.VERTICAL

        val title = TextView(this)
        title.text = "رفيقي الذكي 🎮"
        title.textSize = 24f
        title.setPadding(20, 30, 20, 20)
        layout.addView(title)

        val overlayButton = Button(this)
        overlayButton.text = "تشغيل النافذة العائمة 🎮"
        overlayButton.setOnClickListener {
            if (Settings.canDrawOverlays(this)) {
                startService(Intent(this, FloatingService::class.java))
            } else {
                startActivityForResult(
                    Intent(
                        Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                        Uri.parse("package:$packageName")
                    ),
                    OVERLAY_PERMISSION
                )
            }
        }
        layout.addView(overlayButton)

        web = WebView(this)
        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        web.settings.allowFileAccess = true
        web.addJavascriptInterface(this, "Android")
        web.webViewClient = WebViewClient()

        web.webChromeClient = object : WebChromeClient() {

            override fun onPermissionRequest(request: PermissionRequest) {
                val localPage = request.origin.scheme == "http" &&
                    request.origin.host == "127.0.0.1"

                if (localPage &&
                    request.resources.contains(PermissionRequest.RESOURCE_AUDIO_CAPTURE)) {
                    request.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE))
                } else {
                    request.deny()
                }
            }

            override fun onShowFileChooser(
                view: WebView,
                callback: ValueCallback<Array<Uri>>,
                params: FileChooserParams
            ): Boolean {
                fileCallback?.onReceiveValue(null)
                fileCallback = callback

                val intent = Intent(Intent.ACTION_GET_CONTENT)
                intent.type = "image/*"
                intent.addCategory(Intent.CATEGORY_OPENABLE)
                startActivityForResult(intent, FILE_REQUEST)
                return true
            }
        }

        web.loadUrl("http://127.0.0.1:5000")

        layout.addView(
            web,
            LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                0,
                1f
            )
        )

        setContentView(layout)
    }

    @JavascriptInterface
    fun startVoice() {
        runOnUiThread {
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(
                    arrayOf(Manifest.permission.RECORD_AUDIO),
                    AUDIO_PERMISSION
                )
            } else {
                beginSpeech()
            }
        }
    }

    private fun beginSpeech() {
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            sendToWeb("onNativeSpeechError", "التعرف على الصوت غير متاح")
            return
        }

        speechRecognizer?.destroy()
        speechRecognizer = SpeechRecognizer.createSpeechRecognizer(this)

        speechRecognizer?.setRecognitionListener(object : RecognitionListener {

            override fun onReadyForSpeech(params: Bundle?) {
                sendToWeb("onNativeSpeechStatus", "أنا أستمع إليك...")
            }

            override fun onBeginningOfSpeech() {}
            override fun onRmsChanged(rmsdB: Float) {}
            override fun onBufferReceived(buffer: ByteArray?) {}
            override fun onEndOfSpeech() {}

            override fun onError(error: Int) {
                sendToWeb("onNativeSpeechError", "تعذر التعرف على الكلام. حاول مجدداً.")
            }

            override fun onResults(results: Bundle?) {
                val text = results?.getStringArrayList(RESULTS_RECOGNITION)
                    ?.firstOrNull() ?: ""
                sendToWeb("onNativeSpeechResult", text)
            }

            override fun onPartialResults(partialResults: Bundle?) {}
            override fun onEvent(eventType: Int, params: Bundle?) {}
        })

        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
        intent.putExtra(
            RecognizerIntent.EXTRA_LANGUAGE_MODEL,
            RecognizerIntent.LANGUAGE_MODEL_FREE_FORM
        )
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ar")
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, "ar")

        speechRecognizer?.startListening(intent)
    }

    private fun sendToWeb(function: String, value: String) {
        val safe = org.json.JSONObject.quote(value)
        web.post {
            web.evaluateJavascript("window.$function($safe)", null)
        }
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)

        if (requestCode == AUDIO_PERMISSION) {
            if (grantResults.isNotEmpty() &&
                grantResults[0] == PackageManager.PERMISSION_GRANTED) {
                beginSpeech()
            } else {
                sendToWeb("onNativeSpeechError", "يجب السماح باستخدام الميكروفون")
            }
        }
    }

    override fun onActivityResult(
        requestCode: Int,
        resultCode: Int,
        data: Intent?
    ) {
        super.onActivityResult(requestCode, resultCode, data)

        if (requestCode == OVERLAY_PERMISSION) {
            if (Settings.canDrawOverlays(this)) {
                startService(Intent(this, FloatingService::class.java))
            }
        } else if (requestCode == FILE_REQUEST) {
            val result = if (resultCode == Activity.RESULT_OK && data?.data != null) {
                arrayOf(data.data!!)
            } else {
                null
            }

            fileCallback?.onReceiveValue(result)
            fileCallback = null
        }
    }

    override fun onDestroy() {
        speechRecognizer?.destroy()
        web.destroy()
        super.onDestroy()
    }
}
