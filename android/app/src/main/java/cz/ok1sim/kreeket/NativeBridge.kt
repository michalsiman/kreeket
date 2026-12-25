// KREEKET pro Android – most JavaScript ↔ Python / USB / Bluetooth
// Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
package cz.ok1sim.kreeket

import android.Manifest
import android.annotation.SuppressLint
import android.app.AlertDialog
import android.app.PendingIntent
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.hardware.usb.UsbDevice
import android.hardware.usb.UsbManager
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.util.Base64
import android.util.Log
import android.webkit.JavascriptInterface
import android.widget.ArrayAdapter
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import com.chaquo.python.Python
import com.hoho.android.usbserial.driver.UsbSerialProber
import org.json.JSONArray
import org.json.JSONObject
import kotlin.concurrent.thread

class NativeBridge(private val act: MainActivity) {
    private val main = Handler(Looper.getMainLooper())
    private val py by lazy { Python.getInstance().getModule("kreeket_android") }
    private val usb = act.getSystemService(Context.USB_SERVICE) as UsbManager
    private val btManager = act.getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager?

    // ---------- odpovědi do JS ----------
    private fun js(code: String) = main.post { act.web.evaluateJavascript(code, null) }
    private fun resolve(id: Int, value: String) = js("window.__kreeketResolve($id, ${JSONObject.quote(value)})")

    /** Průběh přenosu – volá Python (kreeket_android.run_rw). */
    fun progress(id: Int, cur: Int, max: Int) = js("window.__kreeketProgress($id, $cur, $max)")

    // ---------- Python ----------
    @JavascriptInterface
    fun status(): String = py.callAttr("status").toString()

    @JavascriptInterface
    fun call(name: String, args: String): String = py.callAttr("call", name, args).toString()

    /** Totéž co [call], ale ve vlákně na pozadí (síť, dlouhé výpočty);
     *  výsledek přijde přes window.__kreeketResolve. */
    @JavascriptInterface
    fun callAsync(id: Int, name: String, args: String) {
        thread(name = "kreeket-call") {
            val res = try {
                py.callAttr("call", name, args).toString()
            } catch (e: Throwable) {
                JSONObject().put("e", e.message ?: e.toString()).toString()
            }
            resolve(id, res)
        }
    }

    @JavascriptInterface
    fun startRw(id: Int, mode: String, ident: String, linkJson: String, ble: Boolean) {
        thread(name = "kreeket-rw") {
            val res = try {
                val d = JSONObject(linkJson)
                val link: NativeLink = when (d.getString("kind")) {
                    "usb" -> UsbLink(usb, d.getString("id"))
                    else -> BleSession.get(act, d.getString("id")).link(d.optInt("pair", 0))
                }
                curLink = link
                py.callAttr("run_rw", id, mode, ident, ble, link, this).toString()
            } catch (e: Throwable) {
                Log.e(TAG, "přenos selhal", e)
                NativeLog.i("přenos selhal: $e")
                JSONObject().put("ok", false).put("error", e.message ?: e.toString()).toString()
            }
            curLink = null
            resolve(id, res)
        }
    }

    @Volatile private var curLink: NativeLink? = null

    /** Zrušit během přenosu: probíhající čtení/zápis skončí chybou. */
    @JavascriptInterface
    fun rwAbort() {
        curLink?.let { l -> thread(name = "kreeket-abort") { runCatching { l.abort() } } }
    }

    // ---------- USB kabel (OTG) ----------
    @JavascriptInterface
    fun pickUsb(id: Int, force: Boolean, remembered: String, labelsJson: String) = main.post {
        val labels = JSONObject(labelsJson)
        val drivers = UsbSerialProber.getDefaultProber().findAllDrivers(usb)
        if (drivers.isEmpty()) {
            resolve(id, JSONObject().put("error", labels.optString("noports", "No USB serial cable found")).toString())
            return@post
        }
        val want = runCatching { JSONObject(remembered) }.getOrNull()
        var dev: UsbDevice? = null
        if (!force) {
            dev = drivers.map { it.device }.firstOrNull {
                want != null && it.vendorId == want.optInt("v", -1) && it.productId == want.optInt("p", -1)
            } ?: if (drivers.size == 1) drivers[0].device else null
        }
        if (dev != null) { grantUsb(id, dev); return@post }
        val names = drivers.map { usbLabel(it.device) }.toTypedArray()
        var chosen = false
        AlertDialog.Builder(act)
            .setTitle(labels.optString("usbTitle", "USB"))
            .setItems(names) { _, i -> chosen = true; grantUsb(id, drivers[i].device) }
            .setNegativeButton(labels.optString("cancel", "Cancel")) { _, _ -> }
            .create().apply {
                setOnDismissListener { if (!chosen) resolve(id, "{\"cancel\":true}") }
                show()
            }
    }

    private fun usbLabel(d: UsbDevice): String {
        val name = listOfNotNull(d.manufacturerName, d.productName).joinToString(" ").ifBlank { d.deviceName }
        return "%s (%04x:%04x)".format(name, d.vendorId, d.productId)
    }

    private fun grantUsb(id: Int, dev: UsbDevice) {
        val ok = {
            resolve(id, JSONObject().put("id", dev.deviceName).put("name", usbLabel(dev))
                .put("v", dev.vendorId).put("p", dev.productId).toString())
        }
        if (usb.hasPermission(dev)) { ok(); return }
        val action = "cz.ok1sim.kreeket.USB_PERMISSION"
        val recv = object : BroadcastReceiver() {
            override fun onReceive(c: Context, i: Intent) {
                act.unregisterReceiver(this)
                if (usb.hasPermission(dev)) ok() else resolve(id, "{\"cancel\":true}")
            }
        }
        ContextCompat.registerReceiver(act, recv, IntentFilter(action), ContextCompat.RECEIVER_NOT_EXPORTED)
        val flags = PendingIntent.FLAG_MUTABLE
        val pi = PendingIntent.getBroadcast(act, 0, Intent(action).setPackage(act.packageName), flags)
        usb.requestPermission(dev, pi)
    }

    // ---------- Bluetooth LE ----------
    @JavascriptInterface
    fun hasBle(): Boolean = act.packageManager.hasSystemFeature(PackageManager.FEATURE_BLUETOOTH_LE) &&
        btManager?.adapter != null

    private var permCont: ((Boolean) -> Unit)? = null
    private val permLauncher = act.registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { r ->
        permCont?.invoke(r.values.all { it }); permCont = null
    }
    private var enableCont: (() -> Unit)? = null
    private val enableLauncher = act.registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        enableCont?.invoke(); enableCont = null
    }

    private fun blePerms(): Array<String> =
        if (Build.VERSION.SDK_INT >= 31) arrayOf(Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT)
        else arrayOf(Manifest.permission.ACCESS_FINE_LOCATION)

    @JavascriptInterface
    fun pickBle(id: Int, labelsJson: String) = main.post {
        val labels = JSONObject(labelsJson)
        val need = blePerms().filter { ContextCompat.checkSelfPermission(act, it) != PackageManager.PERMISSION_GRANTED }
        val go = { bleEnableThenScan(id, labels) }
        if (need.isEmpty()) go()
        else {
            permCont = { granted -> if (granted) go() else resolve(id, JSONObject().put("error", "Bluetooth permission denied").toString()) }
            permLauncher.launch(need.toTypedArray())
        }
    }

    @SuppressLint("MissingPermission")
    private fun bleEnableThenScan(id: Int, labels: JSONObject) {
        val adapter = btManager?.adapter
        if (adapter == null) { resolve(id, "{\"error\":\"Bluetooth not available\"}"); return }
        if (!adapter.isEnabled) {
            enableCont = {
                if (adapter.isEnabled) bleScan(id, labels)
                else resolve(id, "{\"cancel\":true}")
            }
            enableLauncher.launch(Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE))
            return
        }
        bleScan(id, labels)
    }

    @SuppressLint("MissingPermission")
    private fun bleScan(id: Int, labels: JSONObject) {
        BlePicker(act, main, btManager!!.adapter.bluetoothLeScanner, labels,
            onPick = { addr, name -> resolve(id, JSONObject().put("id", addr).put("name", name).toString()) },
            onCancel = { resolve(id, "{\"cancel\":true}") }).show()
    }

    @JavascriptInterface
    fun bleClose(address: String, drop: Boolean) {
        if (drop) BleSession.drop(address)
    }

    // ---------- soubory ----------
    private var saveCont: ((Uri?) -> Unit)? = null
    private val saveLauncher = act.registerForActivityResult(ActivityResultContracts.CreateDocument("application/octet-stream")) { uri ->
        saveCont?.invoke(uri); saveCont = null
    }

    @JavascriptInterface
    fun saveFile(id: Int, name: String, b64: String) = main.post {
        val bytes = Base64.decode(b64, Base64.DEFAULT)
        saveCont = { uri ->
            if (uri == null) resolve(id, "cancel")
            else thread {
                val r = runCatching {
                    act.contentResolver.openOutputStream(uri, "wt")!!.use { it.write(bytes) }
                }
                resolve(id, if (r.isSuccess) "ok" else (r.exceptionOrNull()?.message ?: "error"))
            }
        }
        saveLauncher.launch(name)
    }

    @JavascriptInterface
    fun setBars(top: String, bottom: String, light: Boolean) = main.post { act.setBars(top, bottom, light) }

    @JavascriptInterface
    fun deviceInfo(): String {
        val pi = act.packageManager.getPackageInfo(act.packageName, 0)
        return JSONArray()
            .put(JSONArray().put("Android").put("${Build.VERSION.RELEASE} (SDK ${Build.VERSION.SDK_INT})"))
            .put(JSONArray().put("Zařízení").put("${Build.MANUFACTURER} ${Build.MODEL}"))
            .put(JSONArray().put("Aplikace").put("${pi.versionName} (${pi.longVersionCode})"))
            .put(JSONArray().put("USB kabely").put(UsbSerialProber.getDefaultProber().findAllDrivers(usb).size.toString()))
            .put(JSONArray().put("Nativní log").put("\n" + NativeLog.text()))
            .toString()
    }

    // ---------- aktualizace aplikace (Updater.kt) ----------
    private val debuggable = act.applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE != 0
    private val updCancel = java.util.concurrent.atomic.AtomicBoolean(false)
    private var updFile: java.io.File? = null

    private fun updErr(e: Throwable): String = JSONObject()
        .put("error", (e as? Updater.UpdError)?.code ?: "failed")
        .put("detail", e.message ?: e.toString()).toString()

    @JavascriptInterface
    fun appVersion(): String {
        val pi = Updater.installed(act)
        return JSONObject().put("name", pi.versionName).put("code", pi.longVersionCode).put("debug", debuggable)
            .put("updates", BuildConfig.SELF_UPDATE).toString()
    }

    /** Kontrola na GitHubu; api = jiný server jen v ladicím APK (test_android.py). */
    @JavascriptInterface
    fun updCheck(id: Int, allowBeta: Boolean, api: String) {
        if (!BuildConfig.SELF_UPDATE) { resolve(id, "{\"error\":\"failed\",\"detail\":\"updates via store\"}"); return }
        thread(name = "kreeket-upd-check") {
            val res = try {
                val custom = debuggable && api.isNotBlank()
                Updater.check(act, allowBeta, if (custom) api else Updater.API, custom).toString()
            } catch (e: Throwable) {
                NativeLog.i("aktualizace: kontrola selhala: $e")
                updErr(e)
            }
            resolve(id, res)
        }
    }

    /** Stáhnout a ověřit; průběh přes window.__kreeketUpdProgress(staženo, celkem). */
    @JavascriptInterface
    fun updDownload(id: Int, infoJson: String) {
        if (!BuildConfig.SELF_UPDATE) { resolve(id, "{\"error\":\"failed\",\"detail\":\"updates via store\"}"); return }
        updCancel.set(false)
        thread(name = "kreeket-upd-get") {
            val res = try {
                val info = JSONObject(infoJson)
                // adresy ze serveru (check); mimo ladicí APK jen https z GitHubu
                if (!debuggable && !info.optString("apk").startsWith("https://github.com/")) throw Updater.UpdError("bad_archive", "url")
                updFile = Updater.download(act, info, { got, total ->
                    js("window.__kreeketUpdProgress && window.__kreeketUpdProgress($got, $total)")
                }, updCancel)
                NativeLog.i("aktualizace: ${info.optString("version")} (${info.optLong("code")}) stažena a ověřena")
                "{\"ok\":true}"
            } catch (e: Throwable) {
                NativeLog.i("aktualizace: stažení selhalo: $e")
                updErr(e)
            }
            resolve(id, res)
        }
    }

    @JavascriptInterface
    fun updAbort() = updCancel.set(true)

    private var allowCont: (() -> Unit)? = null
    private val allowLauncher = act.registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        allowCont?.invoke(); allowCont = null
    }

    /** Instalace staženého APK; výsledek přes window.__kreeketUpdStatus({…}). */
    @JavascriptInterface
    fun updInstall(id: Int) = main.post {
        if (!BuildConfig.SELF_UPDATE) { resolve(id, "{\"error\":\"failed\"}"); return@post }
        val f = updFile
        if (f == null || !f.exists()) { resolve(id, "{\"error\":\"failed\",\"detail\":\"no file\"}"); return@post }
        val go = {
            thread(name = "kreeket-upd-install") {
                val res = try {
                    Updater.install(act, f)
                    "{\"ok\":true}"
                } catch (e: Throwable) {
                    NativeLog.i("aktualizace: instalace selhala: $e")
                    updErr(e)
                }
                resolve(id, res)
            }
        }
        if (Updater.canInstall(act)) go()
        else {
            // Android 8+: KREEKET musí mít povolené „Instalovat neznámé aplikace“
            allowCont = { if (Updater.canInstall(act)) go() else resolve(id, "{\"error\":\"not_allowed\"}") }
            runCatching {
                allowLauncher.launch(Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    Uri.parse("package:" + act.packageName)))
            }.onFailure { allowCont = null; resolve(id, "{\"error\":\"not_allowed\"}") }
        }
    }

    private val updReceiver = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            val st = i.getIntExtra(android.content.pm.PackageInstaller.EXTRA_STATUS, -999)
            val msg = i.getStringExtra(android.content.pm.PackageInstaller.EXTRA_STATUS_MESSAGE) ?: ""
            NativeLog.i("aktualizace: stav instalace $st $msg")
            val out = JSONObject().put("status", st)
            when (st) {
                android.content.pm.PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                    @Suppress("DEPRECATION")
                    val confirm = if (Build.VERSION.SDK_INT >= 33) i.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java)
                        else i.getParcelableExtra(Intent.EXTRA_INTENT)
                    if (confirm != null) runCatching { act.startActivity(confirm) }
                        .onFailure { out.put("error", "failed").put("detail", it.toString()) }
                    out.put("stage", "confirm")
                }
                android.content.pm.PackageInstaller.STATUS_SUCCESS -> out.put("stage", "done")
                android.content.pm.PackageInstaller.STATUS_FAILURE_ABORTED -> out.put("error", "cancelled")
                else -> out.put("error", "install").put("detail", msg.ifBlank { "status $st" })
            }
            js("window.__kreeketUpdStatus && window.__kreeketUpdStatus(${JSONObject.quote(out.toString())})")
        }
    }

    init {
        ContextCompat.registerReceiver(act, updReceiver, IntentFilter(Updater.ACTION_STATUS), ContextCompat.RECEIVER_NOT_EXPORTED)
    }

    fun shutdown() {
        runCatching { act.unregisterReceiver(updReceiver) }
        BleSession.dropAll()
    }

    companion object { const val TAG = "Kreeket" }
}

