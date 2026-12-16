// KREEKET pro Android – hlavní okno: webové UI ve WebView + nativní Python
// Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
package cz.ok1sim.kreeket

import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.util.Log
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.widget.LinearLayout
import android.webkit.ConsoleMessage
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.webkit.WebViewAssetLoader
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import kotlin.concurrent.thread

class MainActivity : ComponentActivity() {
    lateinit var web: WebView
    private lateinit var topBar: View
    private lateinit var bottomBar: View
    lateinit var bridge: NativeBridge
    private var fileCallback: ValueCallback<Array<Uri>>? = null

    // výběr souboru pro <input type=file> (otevřít obraz, blok, CSV)
    private val openDoc = registerForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        fileCallback?.onReceiveValue(if (uri != null) arrayOf(uri) else null)
        fileCallback = null
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        startPython()
        bridge = NativeBridge(this)

        // ladicí build: WebView jde ovládat přes adb (automatický test test_android.py)
        if (applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE != 0) WebView.setWebContentsDebuggingEnabled(true)
        web = WebView(this)
        // Android 15+ kreslí aplikaci i pod stavový a navigační řádek: WebView
        // samo odsazení neumí, proto obal – pruh nahoře a dole v barvě motivu
        topBar = View(this)
        bottomBar = View(this)
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(topBar, LinearLayout.LayoutParams(MATCH_PARENT, 0))
            addView(web, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
            addView(bottomBar, LinearLayout.LayoutParams(MATCH_PARENT, 0))
        }
        setContentView(root)
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val b = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            val ime = insets.getInsets(WindowInsetsCompat.Type.ime())
            v.setPadding(b.left, 0, b.right, 0)
            topBar.layoutParams = topBar.layoutParams.apply { height = b.top }
            bottomBar.layoutParams = bottomBar.layoutParams.apply { height = maxOf(b.bottom, ime.bottom) }
            WindowInsetsCompat.CONSUMED
        }
        setBars("#1B2220", "#141917", false)
        val loader = WebViewAssetLoader.Builder()
            .addPathHandler("/assets/", WebViewAssetLoader.AssetsPathHandler(this))
            .build()
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true          // localStorage: nastavení, dočasný seznam
            allowFileAccess = false
            allowContentAccess = true
            mediaPlaybackRequiresUserGesture = true
        }
        web.addJavascriptInterface(bridge, "KreeketNative")
        web.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(view: WebView, req: WebResourceRequest): WebResourceResponse? =
                loader.shouldInterceptRequest(req.url)

            override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
                if (req.url.host == HOST) return false
                // odkazy ven (GitHub, nápověda) do prohlížeče
                runCatching { startActivity(Intent(Intent.ACTION_VIEW, req.url)) }
                return true
            }
        }
        web.webChromeClient = object : WebChromeClient() {
            override fun onShowFileChooser(
                view: WebView, callback: ValueCallback<Array<Uri>>, params: FileChooserParams,
            ): Boolean {
                fileCallback?.onReceiveValue(null)
                fileCallback = callback
                openDoc.launch("*/*")
                return true
            }

            override fun onConsoleMessage(m: ConsoleMessage): Boolean {
                Log.i("KreeketWeb", "${m.messageLevel()}: ${m.message()} (${m.sourceId()}:${m.lineNumber()})")
                return true
            }
        }
        // „Zpět“ aplikaci neukončí (rozpracovaný obraz by se ztratil) – jen ji schová
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                web.evaluateJavascript("window.androidBack ? androidBack() : false") { r ->
                    if (r != "true") moveTaskToBack(true)
                }
            }
        })
        if (savedInstanceState != null) web.restoreState(savedInstanceState)
        else web.loadUrl("https://$HOST/assets/web/index.html")
    }

    /** Barvy pruhů pod systémovými lištami podle motivu aplikace (volá android.js). */
    fun setBars(top: String, bottom: String, light: Boolean) {
        runCatching {
            topBar.setBackgroundColor(Color.parseColor(top))
            bottomBar.setBackgroundColor(Color.parseColor(bottom))
            (topBar.parent as View).setBackgroundColor(Color.parseColor(bottom))
            WindowCompat.getInsetsController(window, web).apply {
                isAppearanceLightStatusBars = light
                isAppearanceLightNavigationBars = light
            }
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        web.saveState(outState)
    }

    override fun onDestroy() {
        bridge.shutdown()
        web.destroy()
        super.onDestroy()
    }

    private fun startPython() {
        if (pyStarted) return
        pyStarted = true
        if (!Python.isStarted()) Python.start(AndroidPlatform(applicationContext))
        val cache = cacheDir.absolutePath
        // jádro a ovladače se načítají hned na pozadí, souběžně se startem WebView
        thread(name = "kreeket-warmup") {
            Python.getInstance().getModule("kreeket_android").callAttr("warmup", cache)
        }
    }

    companion object {
        const val HOST = "appassets.androidplatform.net"
        private var pyStarted = false
    }
}
