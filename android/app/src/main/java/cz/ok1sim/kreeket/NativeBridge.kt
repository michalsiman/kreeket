// KREEKET pro Android – most JavaScript ↔ Python / USB / Bluetooth
// Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
package cz.ok1sim.kreeket

import android.Manifest
import android.annotation.SuppressLint
import android.app.AlertDialog
import android.app.PendingIntent
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothManager
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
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

    @JavascriptInterface
    fun startRw(id: Int, mode: String, ident: String, linkJson: String, ble: Boolean) {
        thread(name = "kreeket-rw") {
            val res = try {
                val d = JSONObject(linkJson)
                val link: NativeLink = when (d.getString("kind")) {
                    "usb" -> UsbLink(usb, d.getString("id"))
                    else -> BleSession.get(act, d.getString("id")).link(d.optInt("pair", 0))
                }
                py.callAttr("run_rw", id, mode, ident, ble, link, this).toString()
            } catch (e: Throwable) {
                Log.e(TAG, "přenos selhal", e)
                NativeLog.i("přenos selhal: $e")
                JSONObject().put("ok", false).put("error", e.message ?: e.toString()).toString()
            }
            resolve(id, res)
        }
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
        val scanner = btManager!!.adapter.bluetoothLeScanner
        val found = LinkedHashMap<String, Pair<String, Int>>()
        val adapter = ArrayAdapter<String>(act, android.R.layout.simple_list_item_1, ArrayList())
        var done = false
        val noname = labels.optString("noname", "(no name)")
        fun refresh() {
            // nejdřív zařízení s názvem a nejsilnějším signálem
            val list = found.entries.sortedWith(compareBy({ it.value.first == noname }, { -it.value.second }))
            adapter.clear()
            adapter.addAll(list.map { "${it.value.first}\n${it.key}  ${it.value.second} dBm" })
        }
        val cb = object : ScanCallback() {
            override fun onScanResult(type: Int, r: ScanResult) {
                val name = r.scanRecord?.deviceName ?: r.device.name ?: noname
                found[r.device.address] = name to r.rssi
                main.post { refresh() }
            }
        }
        val stop = { runCatching { scanner.stopScan(cb) } }
        val dlg = AlertDialog.Builder(act)
            .setTitle(labels.optString("scanning", labels.optString("title", "Bluetooth")))
            .setAdapter(adapter) { _, i ->
                done = true; stop()
                val list = found.entries.sortedWith(compareBy({ it.value.first == noname }, { -it.value.second }))
                val e = list[i]
                resolve(id, JSONObject().put("id", e.key).put("name", e.value.first).toString())
            }
            .setNegativeButton(labels.optString("cancel", "Cancel")) { _, _ -> }
            .create()
        dlg.setOnDismissListener { stop(); if (!done) { done = true; resolve(id, "{\"cancel\":true}") } }
        dlg.setMessage(null)
        dlg.show()
        scanner.startScan(null, ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(), cb)
        // po 10 s konec hledání: titulek řekne výsledek
        main.postDelayed({
            stop()
            if (!done && dlg.isShowing) {
                dlg.setTitle(if (found.isEmpty()) labels.optString("none", "No device found") else labels.optString("title", "Bluetooth"))
            }
        }, 10000)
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

    fun shutdown() = BleSession.dropAll()

    companion object { const val TAG = "Kreeket" }
}

