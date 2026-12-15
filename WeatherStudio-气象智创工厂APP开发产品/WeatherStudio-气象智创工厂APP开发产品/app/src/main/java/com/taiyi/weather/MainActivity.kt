package com.taiyi.weather

import android.annotation.SuppressLint
import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.view.inputmethod.EditorInfo
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.webkit.JavaScriptReplyProxy
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.taiyi.weather.databinding.ActivityMainBinding
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {
    private lateinit var ui: ActivityMainBinding
    private val io = Executors.newSingleThreadExecutor()
    private val prefs by lazy { getSharedPreferences("weather_shell", MODE_PRIVATE) }
    private var origin: String? = null
    private var pageVersion = 0L
    private var listenerInstalled = false
    private var upload: ValueCallback<Array<Uri>>? = null
    private var uploadVersion = 0L
    private data class Save(val content: String, val reply: JavaScriptReplyProxy, val version: Long)
    private var save: Save? = null

    private val chooseFile = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        val intent = result.data
        val uris = if (result.resultCode == Activity.RESULT_OK && intent != null && uploadVersion == pageVersion) {
            intent.clipData?.let { clip -> Array(clip.itemCount) { clip.getItemAt(it).uri } }
                ?: intent.data?.let { arrayOf(it) }
        } else null
        upload?.onReceiveValue(uris)
        upload = null
    }

    private val saveHtml = documentWriter("text/html")
    private val saveCsv = documentWriter("text/csv")
    private val saveJson = documentWriter("application/json")

    private fun documentWriter(mime: String) = registerForActivityResult(ActivityResultContracts.CreateDocument(mime)) { uri ->
        val request = save ?: return@registerForActivityResult
        if (uri == null || request.version != pageVersion) {
            finishSave(request, null, null)
            return@registerForActivityResult
        }
        io.execute {
            val error = runCatching {
                val stream = contentResolver.openOutputStream(uri, "wt") ?: error("无法打开目标文件")
                stream.use { it.write(request.content.toByteArray(Charsets.UTF_8)) }
            }.exceptionOrNull()
            runOnUiThread { finishSave(request, uri, error?.message) }
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        ui = ActivityMainBinding.inflate(layoutInflater)
        setContentView(ui.root)
        ViewCompat.setOnApplyWindowInsetsListener(ui.root) { view, frame ->
            val bars = frame.getInsets(WindowInsetsCompat.Type.systemBars())
            view.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            frame
        }
        ui.etServerUrl.setText(prefs.getString("server_url", ""))
        ui.btnConnect.setOnClickListener { connect() }
        ui.etServerUrl.setOnEditorActionListener { _, action, _ ->
            if (action != EditorInfo.IME_ACTION_GO) false else {
                if (ui.btnConnect.isEnabled) connect()
                true
            }
        }
        ui.webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
        }
        ui.webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                if (serverOrigin(request.url.toString()) == origin) return false
                if (request.isForMainFrame && request.hasGesture() && request.url.scheme in setOf("https", "http")) {
                    try { startActivity(Intent(Intent.ACTION_VIEW, request.url)) }
                    catch (_: ActivityNotFoundException) { showPanel("无法打开外部浏览器") }
                }
                return true
            }
            override fun onPageStarted(view: WebView, url: String?, icon: android.graphics.Bitmap?) {
                pageVersion++
            }
            override fun onPageFinished(view: WebView, url: String?) {
                if (origin != null && serverOrigin(url) == origin && listenerInstalled) {
                    view.evaluateJavascript(SAVE_SHIM, null)
                }
            }
            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                if (request.isForMainFrame) showPanel("页面无法打开：" + error.description)
            }
        }
        ui.webView.webChromeClient = object : WebChromeClient() {
            override fun onShowFileChooser(view: WebView, callback: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
                if (origin == null || serverOrigin(view.url) != origin || upload != null) {
                    callback.onReceiveValue(null)
                    return true
                }
                val types = params.acceptTypes.flatMap { it.split(",") }.map { it.trim() }.filter { "/" in it }.distinct()
                val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).apply {
                    type = types.singleOrNull() ?: "*/*"
                    if (types.size > 1) putExtra(Intent.EXTRA_MIME_TYPES, types.toTypedArray())
                    putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.mode == FileChooserParams.MODE_OPEN_MULTIPLE)
                }
                upload = callback
                uploadVersion = pageVersion
                try { chooseFile.launch(intent) }
                catch (_: ActivityNotFoundException) { upload = null; callback.onReceiveValue(null) }
                return true
            }
        }
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                when {
                    ui.webView.visibility != View.VISIBLE -> finish()
                    ui.webView.canGoBack() -> ui.webView.goBack()
                    else -> { ui.webView.loadUrl("about:blank"); showPanel("") }
                }
            }
        })
    }

    private fun connect() {
        ui.etServerUrl.error = null
        val typed = ui.etServerUrl.text.toString().trim()
        val target = serverOrigin(if ("://" in typed) typed else "http://$typed")
        if (target == null) { ui.etServerUrl.error = "请输入有效的 HTTP 或 HTTPS 服务地址"; return }
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            showPanel("请更新 Android System WebView 或 Chrome 后再打开工坊。")
            return
        }
        ui.btnConnect.isEnabled = false
        ui.tvStatus.text = "正在连接气象工坊…"
        io.execute {
            val available = runCatching {
                val connection = URL("$target/api/health").openConnection() as HttpURLConnection
                try {
                    connection.connectTimeout = 8000
                    connection.readTimeout = 8000
                    connection.instanceFollowRedirects = false
                    check(connection.responseCode == 200)
                    val root = connection.inputStream.bufferedReader().use { JSONObject(it.readText()) }
                    val data = root.getJSONObject("data")
                    root.optBoolean("ok") && data.has("version") && data.getJSONObject("db").optBoolean("ok")
                } finally { connection.disconnect() }
            }.getOrDefault(false)
            runOnUiThread {
                if (isFinishing || isDestroyed) return@runOnUiThread
                ui.btnConnect.isEnabled = true
                if (!available) { showPanel("未能连接到气象服务，请核对地址、端口和网络。"); return@runOnUiThread }
                openServer(target)
            }
        }
    }

    private fun openServer(target: String) {
        if (listenerInstalled) WebViewCompat.removeWebMessageListener(ui.webView, BRIDGE)
        origin = target
        WebViewCompat.addWebMessageListener(ui.webView, BRIDGE, setOf(target)) { _, message, sender, main, reply ->
            if (main && origin == target && serverOrigin(sender.toString()) == target) {
                acceptSave(message.data.orEmpty(), reply)
            }
        }
        listenerInstalled = true
        prefs.edit().putString("server_url", target).apply()
        ui.connectPanel.visibility = View.GONE
        ui.webView.visibility = View.VISIBLE
        ui.webView.clearHistory()
        ui.webView.loadUrl("$target/#/studio")
    }

    private fun acceptSave(message: String, reply: JavaScriptReplyProxy) {
        fun reject(reason: String) = reply.postMessage(JSONObject().put("error", reason).toString())
        if (save != null) { reject("正在选择或写入另一个文件"); return }
        val options = runCatching { JSONObject(message) }.getOrNull()
        val content = options?.optString("content").orEmpty()
        val name = options?.optString("filename").orEmpty()
        val writer = when (options?.optString("mime")) {
            "text/html" -> saveHtml.takeIf { name.endsWith(".html", true) }
            "text/csv" -> saveCsv.takeIf { name.endsWith(".csv", true) }
            "application/json" -> saveJson.takeIf { name.endsWith(".json", true) }
            else -> null
        }
        if (writer == null || name.length > 160 || name.any { it == '/' || it == '\\' || it.code < 32 } ||
            content.isEmpty() || content.toByteArray(Charsets.UTF_8).size > 16 * 1024 * 1024) {
            reject("仅支持 16 MB 以内、扩展名匹配的 HTML、CSV 或 JSON 文件"); return
        }
        val request = Save(content, reply, pageVersion)
        save = request
        try { writer.launch(name) }
        catch (_: ActivityNotFoundException) { finishSave(request, null, "设备没有提供文件保存器") }
    }

    private fun finishSave(request: Save, uri: Uri?, error: String?) {
        if (save !== request) return
        save = null
        if (isDestroyed || request.version != pageVersion) return
        val result = JSONObject()
        if (error != null) result.put("error", error)
        else result.put("result", if (uri == null) JSONObject.NULL else true)
        request.reply.postMessage(result.toString())
    }

    private fun showPanel(message: String) {
        pageVersion++
        origin = null
        ui.webView.visibility = View.GONE
        ui.connectPanel.visibility = View.VISIBLE
        ui.tvStatus.text = message
        ui.btnConnect.isEnabled = true
    }

    override fun onDestroy() {
        pageVersion++
        upload?.onReceiveValue(null)
        upload = null
        save = null
        io.shutdown()
        if (listenerInstalled) WebViewCompat.removeWebMessageListener(ui.webView, BRIDGE)
        ui.webView.destroy()
        super.onDestroy()
    }

    companion object {
        private const val BRIDGE = "WeatherDocument"
        private const val SAVE_SHIM = """
            (() => {
              if (window.WeatherShell || !window.WeatherDocument) return;
              let pending = null;
              WeatherDocument.onmessage = event => {
                const p = pending; pending = null;
                if (!p) return;
                const response = JSON.parse(event.data);
                if (response.error) p.reject(new Error(response.error)); else p.resolve(response.result);
              };
              window.WeatherShell = { saveFile(options) {
                if (pending) return Promise.reject(new Error('正在保存另一个文件'));
                return new Promise((resolve,reject) => {
                  pending = { resolve,reject };
                  try { WeatherDocument.postMessage(JSON.stringify(options)); }
                  catch (e) { pending = null; reject(e); }
                });
              }};
            })()
        """
        private fun serverOrigin(value: String?): String? = runCatching {
            val uri = URI(value ?: return null)
            val scheme = uri.scheme?.lowercase()
            if (scheme !in setOf("http", "https") || uri.userInfo != null || uri.host == null || uri.port > 65535 || uri.port == 0) return null
            val defaultPort = if (scheme == "https") 443 else 80
            URI(scheme, null, uri.host.lowercase(), if (uri.port == defaultPort) -1 else uri.port, null, null, null).toASCIIString()
        }.getOrNull()
    }
}
