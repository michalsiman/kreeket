// KREEKET pro Android – sériová linka k rádiu: USB kabel (OTG) a Bluetooth LE
// Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
//
// Python (kreeket_web.WebSerialPipe) volá tyto metody synchronně ze svého
// vlákna – stejné jako SerialLink/BleLink ve webu, jen bez Promise.
package cz.ok1sim.kreeket

import android.annotation.SuppressLint
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.hardware.usb.UsbManager
import android.os.Build
import android.util.Log
import androidx.core.content.ContextCompat
import com.hoho.android.usbserial.driver.UsbSerialPort
import com.hoho.android.usbserial.driver.UsbSerialProber
import com.hoho.android.usbserial.util.SerialInputOutputManager
import java.io.ByteArrayOutputStream
import java.util.UUID
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

interface NativeLink {
    fun open(baud: Int, rtscts: Boolean)
    fun setSignals(rts: Boolean, dtr: Boolean)
    fun setBaud(baud: Int)
    fun read(n: Int, ms: Int): ByteArray
    fun write(data: ByteArray)
    fun available(): Int
    fun resetInput()
    fun close()
    fun pairCount(): Int
    fun usePair(i: Int)
    /** Krátký popis linky (služby) pro chybová hlášení. */
    fun pairName(i: Int): String = ""
    /** Přerušení přenosu uživatelem (Zrušit) – probíhající čtení/zápis selže. */
    fun abort() {}
}

/** Příchozí data: read(n, ms) počká na n bajtů nebo vyprší čas (jako pyserial). */
class RxBuffer {
    private val lock = ReentrantLock()
    private val cond = lock.newCondition()
    private val buf = ByteArrayOutputStream()
    @Volatile var closed = false

    fun push(b: ByteArray) = lock.withLock { buf.write(b); cond.signalAll() }
    fun size(): Int = lock.withLock { buf.size() }
    fun clear() = lock.withLock { buf.reset() }
    fun wake() = lock.withLock { cond.signalAll() }

    fun read(n: Int, ms: Int): ByteArray = lock.withLock {
        val deadline = if (ms < 0) Long.MAX_VALUE else System.nanoTime() + ms * 1_000_000L
        while (buf.size() < n && !closed) {
            val left = deadline - System.nanoTime()
            if (left <= 0) break
            cond.awaitNanos(left)
        }
        val all = buf.toByteArray()
        val k = minOf(n, all.size)
        buf.reset()
        if (k < all.size) buf.write(all, k, all.size - k)
        all.copyOf(k)
    }
}

// ---------------------------------------------------------------- USB kabel
class UsbLink(private val usb: UsbManager, private val deviceName: String) : NativeLink {
    private val rx = RxBuffer()
    private var port: UsbSerialPort? = null
    private var io: SerialInputOutputManager? = null

    override fun open(baud: Int, rtscts: Boolean) {
        val driver = UsbSerialProber.getDefaultProber().findAllDrivers(usb)
            .firstOrNull { it.device.deviceName == deviceName }
            ?: throw IllegalStateException("USB cable disconnected")
        val conn = usb.openDevice(driver.device) ?: throw IllegalStateException("USB permission missing")
        val p = driver.ports[0]
        p.open(conn)
        p.setParameters(baud, 8, UsbSerialPort.STOPBITS_1, UsbSerialPort.PARITY_NONE)
        if (rtscts) runCatching { p.setFlowControl(UsbSerialPort.FlowControl.RTS_CTS) }
        port = p
        io = SerialInputOutputManager(p, object : SerialInputOutputManager.Listener {
            override fun onNewData(data: ByteArray) = rx.push(data)
            override fun onRunError(e: Exception) { rx.closed = true; rx.wake() }
        }).also { it.start() }
    }

    override fun setSignals(rts: Boolean, dtr: Boolean) {
        port?.let { runCatching { it.rts = rts }; runCatching { it.dtr = dtr } }
    }

    override fun setBaud(baud: Int) {
        port?.setParameters(baud, 8, UsbSerialPort.STOPBITS_1, UsbSerialPort.PARITY_NONE)
    }

    override fun read(n: Int, ms: Int): ByteArray = rx.read(n, ms)
    override fun write(data: ByteArray) {
        (port ?: throw IllegalStateException("port closed")).write(data, 3000)
    }
    override fun available(): Int = rx.size()
    override fun resetInput() = rx.clear()
    override fun abort() = close()

    override fun close() {
        io?.stop(); io = null
        runCatching { port?.close() }; port = null
        rx.closed = true; rx.wake()
    }
    override fun pairCount() = 1
    override fun usePair(i: Int) {}
}

// ------------------------------------------------------------- Bluetooth LE
/**
 * Jedno GATT spojení na rádio. Zůstává otevřené mezi čtením a zápisem
 * (nové připojení po odpojení bývá na Androidu pomalé nebo visí).
 * Kandidátské linky (zápis + notifikace) seřazené jako desktop / web:
 * Nordic UART → služba s read → ostatní.
 */
@SuppressLint("MissingPermission")
class BleSession private constructor(private val ctx: Context, private val address: String) {
    private class Pair(val service: UUID, val rx: BluetoothGattCharacteristic, val tx: BluetoothGattCharacteristic, val prio: Int)

    private var gatt: BluetoothGatt? = null
    @Volatile private var connected = false
    private var pairs: List<Pair> = emptyList()
    private var mtu = 23
    private var current: Pair? = null
    private val rx = RxBuffer()
    // jedna GATT operace najednou: čekání na její callback
    @Volatile private var opLatch: CountDownLatch? = null
    @Volatile private var opStatus = 0
    private var connLatch = CountDownLatch(1)
    private var discLatch = CountDownLatch(1)

    private val cb = object : BluetoothGattCallback() {
        override fun onConnectionStateChange(g: BluetoothGatt, status: Int, state: Int) {
            if (state == BluetoothProfile.STATE_CONNECTED && status == BluetoothGatt.GATT_SUCCESS) {
                connected = true; connLatch.countDown()
            } else if (state == BluetoothProfile.STATE_DISCONNECTED) {
                NativeLog.i("BLE: odpojeno (status $status)")
                connected = false; connLatch.countDown(); discLatch.countDown()
                rx.closed = true; rx.wake(); opLatch?.countDown()
            }
        }
        override fun onServicesDiscovered(g: BluetoothGatt, status: Int) { opStatus = status; opLatch?.countDown() }
        override fun onMtuChanged(g: BluetoothGatt, m: Int, status: Int) {
            if (status == BluetoothGatt.GATT_SUCCESS) mtu = m
            opLatch?.countDown()
        }
        override fun onDescriptorWrite(g: BluetoothGatt, d: BluetoothGattDescriptor, status: Int) { opStatus = status; opLatch?.countDown() }
        override fun onCharacteristicWrite(g: BluetoothGatt, c: BluetoothGattCharacteristic, status: Int) { opStatus = status; opLatch?.countDown() }
        override fun onCharacteristicChanged(g: BluetoothGatt, c: BluetoothGattCharacteristic, value: ByteArray) {
            if (c.uuid == current?.tx?.uuid) rx.push(value)
        }
        @Deprecated("Android < 13")
        override fun onCharacteristicChanged(g: BluetoothGatt, c: BluetoothGattCharacteristic) {
            if (Build.VERSION.SDK_INT < 33 && c.uuid == current?.tx?.uuid) c.value?.let { rx.push(it.copyOf()) }
        }
    }

    private fun op(timeoutMs: Long, what: String, start: () -> Boolean) {
        if (aborted) throw IllegalStateException("BLE: cancelled")
        val l = CountDownLatch(1)
        opLatch = l
        opStatus = 0
        // Android zvládne jen jednu GATT operaci najednou; dokud dobíhá
        // předchozí, nová se odmítne → krátce počkat a zkusit znovu
        var started = false
        for (i in 0 until 30) {
            if (!connected) throw IllegalStateException("BLE: disconnected")
            if (start()) { started = true; break }
            Thread.sleep(100)
        }
        if (!started) throw IllegalStateException("BLE: $what failed to start (GATT busy)")
        if (!l.await(timeoutMs, TimeUnit.MILLISECONDS)) throw IllegalStateException("BLE: $what timeout")
        if (aborted) throw IllegalStateException("BLE: cancelled")
        if (!connected) throw IllegalStateException("BLE: disconnected")
    }

    @Synchronized
    fun ensureConnected() {
        if (connected && gatt != null && pairs.isNotEmpty()) return
        closeGatt()
        val bm = ctx.getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager
        val dev: BluetoothDevice = bm.adapter.getRemoteDevice(address)
        var last: Exception? = null
        for (attempt in 0..1) {
            if (aborted) throw IllegalStateException("BLE: cancelled")
            try {
                connLatch = CountDownLatch(1); discLatch = CountDownLatch(1)
                NativeLog.i("BLE: připojuji $address (pokus ${attempt + 1})")
                val g = dev.connectGatt(ctx, false, cb, BluetoothDevice.TRANSPORT_LE)
                gatt = g
                if (!connLatch.await(12, TimeUnit.SECONDS) || !connected) throw IllegalStateException("BLE: connect timeout")
                // větší MTU: celý rámec (až ~150 B) projde jedním zápisem
                runCatching { op(3000, "mtu") { g.requestMtu(247) } }
                op(10000, "service discovery") { g.discoverServices() }
                pairs = collectPairs(g)
                if (pairs.isEmpty()) throw IllegalStateException("BLE: no write+notify characteristic pair (serial link) found")
                NativeLog.i("BLE: MTU $mtu, linek ${pairs.size}")
                return
            } catch (e: Exception) {
                last = e
                closeGatt()
                Thread.sleep(600)
            }
        }
        throw last!!
    }

    private fun collectPairs(g: BluetoothGatt): List<Pair> {
        val out = ArrayList<Pair>()
        for (s in g.services) {
            // jako desktop (ble._SKIP_SVC): GAP, GATT, Device Info, DFU –
            // do aktualizace firmwaru se nesmí nic posílat
            val su = s.uuid.toString().lowercase()
            if (SKIP_SVC.any { su.startsWith(it) }) continue
            var w: BluetoothGattCharacteristic? = null
            var n: BluetoothGattCharacteristic? = null
            var hasRead = false
            NativeLog.i("BLE: služba $su: " + s.characteristics.joinToString { c ->
                "${c.uuid.toString().substring(4, 8)}[${propsText(c.properties)}]" })
            for (c in s.characteristics) {
                val p = c.properties
                if (w == null && (p and (BluetoothGattCharacteristic.PROPERTY_WRITE or BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE)) != 0) w = c
                if (n == null && (p and BluetoothGattCharacteristic.PROPERTY_NOTIFY) != 0) n = c
                if ((p and BluetoothGattCharacteristic.PROPERTY_READ) != 0) hasRead = true
            }
            if (w != null && n != null) {
                // známá linka UV-K10 Pro (ff12: fff2 zápis / fff3 notify, ověřeno odposlechem) první
                val prio = if (su.startsWith("0000ff12")) -1 else if (s.uuid == NUS) 0 else if (hasRead) 1 else 2
                // charakteristika se zápisem i notifikací (HM-10 / Baofeng ffe1) = obousměrná
                // linka; jinde ve službě bývají jiné kanály (UV-5R Mini: ff31 odpovídá „!“)
                val dual = s.characteristics.firstOrNull { c ->
                    (c.properties and (BluetoothGattCharacteristic.PROPERTY_WRITE or BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE)) != 0 &&
                        (c.properties and BluetoothGattCharacteristic.PROPERTY_NOTIFY) != 0 }
                if (dual != null && prio != -1 && (dual != w || dual != n)) out.add(Pair(s.uuid, dual, dual, prio))
                out.add(Pair(s.uuid, w, n, prio))
            }
        }
        return out.sortedBy { it.prio }
    }

    private fun propsText(p: Int): String = listOfNotNull(
        "r".takeIf { p and BluetoothGattCharacteristic.PROPERTY_READ != 0 },
        "w".takeIf { p and BluetoothGattCharacteristic.PROPERTY_WRITE != 0 },
        "wn".takeIf { p and BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE != 0 },
        "n".takeIf { p and BluetoothGattCharacteristic.PROPERTY_NOTIFY != 0 },
        "i".takeIf { p and BluetoothGattCharacteristic.PROPERTY_INDICATE != 0 },
    ).joinToString("")

    @Synchronized
    fun usePair(i: Int) {
        val g = gatt ?: throw IllegalStateException("BLE closed")
        current?.let { old -> setNotify(g, old.tx, false) }
        val p = pairs[i.coerceIn(0, pairs.size - 1)]
        current = p
        currentIdx = i
        writesOk = 0
        rx.clear(); rx.closed = false
        // Nordic UART (např. firmware Open-UV5R-Mini): jen po spárování –
        // nešifrované spojení rádio odmítne a zápisy bez odpovědi tiše zahodí
        if (p.service == NUS) ensureBonded(g.device)
        setNotify(g, p.tx, true)
        NativeLog.i("BLE: linka ${p.service} RX=${p.rx.uuid} TX=${p.tx.uuid}")
    }

    private fun setNotify(g: BluetoothGatt, c: BluetoothGattCharacteristic, on: Boolean) {
        g.setCharacteristicNotification(c, on)
        val d = c.getDescriptor(CCCD) ?: return
        val v = if (on) BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE else BluetoothGattDescriptor.DISABLE_NOTIFICATION_VALUE
        runCatching {
            op(3000, "notify") {
                if (Build.VERSION.SDK_INT >= 33) g.writeDescriptor(d, v) == BluetoothGatt.GATT_SUCCESS
                else { @Suppress("DEPRECATION") run { d.value = v; g.writeDescriptor(d) } }
            }
        }.onFailure { if (on) throw it }
        // 5 / 15 / 137: nedostatečné ověření / šifrování → rádio chce spárování
        if (on && opStatus in AUTH_ERRORS) {
            NativeLog.i("BLE: notifikace odmítnuty (status $opStatus) – nutné spárování")
            throw IllegalStateException("BLE_PAIRING: notify status $opStatus")
        }
    }

    /** Spáruje telefon s rádiem (kód z displeje rádia zadá uživatel v dialogu Androidu). */
    private fun ensureBonded(dev: BluetoothDevice) {
        if (dev.bondState == BluetoothDevice.BOND_BONDED) return
        NativeLog.i("BLE: Nordic UART – párování s ${dev.address} (stav ${dev.bondState})")
        val done = CountDownLatch(1)
        val recv = object : BroadcastReceiver() {
            override fun onReceive(c: Context, i: Intent) {
                @Suppress("DEPRECATION")
                val d: BluetoothDevice? = if (Build.VERSION.SDK_INT >= 33)
                    i.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE, BluetoothDevice::class.java)
                    else i.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE)
                if (d?.address != dev.address) return
                val st = i.getIntExtra(BluetoothDevice.EXTRA_BOND_STATE, -1)
                if (st == BluetoothDevice.BOND_BONDED || st == BluetoothDevice.BOND_NONE) done.countDown()
            }
        }
        ContextCompat.registerReceiver(ctx, recv, IntentFilter(BluetoothDevice.ACTION_BOND_STATE_CHANGED),
            ContextCompat.RECEIVER_NOT_EXPORTED)
        try {
            if (dev.bondState != BluetoothDevice.BOND_BONDING && !dev.createBond()) {
                NativeLog.i("BLE: createBond odmítnuto"); return
            }
            // na zadání kódu má uživatel až 90 s (rádio drží párovací režim 60–120 s)
            for (i in 0 until 180) {
                if (aborted) throw IllegalStateException("BLE: cancelled")
                if (done.await(500, TimeUnit.MILLISECONDS)) break
            }
        } finally {
            runCatching { ctx.unregisterReceiver(recv) }
        }
        NativeLog.i("BLE: párování skončilo, stav ${dev.bondState}")
    }

    fun write(data: ByteArray) {
        try {
            writeOnce(data)
        } catch (e: IllegalStateException) {
            // první rámec po připojení nepotvrzen: spojení může být po restartu
            // rádia (konec zápisu) „napůl mrtvé" → jednou znovu připojit a zkusit
            if (writesOk > 0 || retryLeft <= 0 || e.message?.contains("timeout") != true) throw e
            retryLeft--
            NativeLog.i("BLE: první zápis nepotvrzen – připojuji znovu a zkouším ještě jednou")
            reconnect()
            usePair(currentIdx)
            writeOnce(data)
        }
    }

    private fun writeOnce(data: ByteArray) {
        val g = gatt ?: throw IllegalStateException("BLE closed")
        val p = current ?: throw IllegalStateException("BLE: no link")
        val noResp = (p.rx.properties and BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE) != 0
        val type = if (noResp) BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE else BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT
        val size = maxOf(20, mtu - 3)
        var i = 0
        while (i < data.size) {
            val part = data.copyOfRange(i, minOf(data.size, i + size))
            val t0 = System.currentTimeMillis()
            try {
                op(3000, "write") {
                if (Build.VERSION.SDK_INT >= 33) g.writeCharacteristic(p.rx, part, type) == BluetoothGatt.GATT_SUCCESS
                else @Suppress("DEPRECATION") run { p.rx.writeType = type; p.rx.value = part; g.writeCharacteristic(p.rx) }
                }
            } catch (e: IllegalStateException) {
                NativeLog.i("BLE: zápis ${part.size} B (${if (noResp) "bez odpovědi" else "s odpovědí"}) selhal " +
                    "po ${System.currentTimeMillis() - t0} ms, potvrzených zápisů $writesOk: ${e.message}")
                throw e
            }
            if (opStatus != BluetoothGatt.GATT_SUCCESS) throw IllegalStateException("BLE: write failed ($opStatus)")
            writesOk++
            i += size
        }
    }

    @Volatile private var writesOk = 0
    /** Kolikrát smí přenos sám znovu připojit (ať se čekání nenasčítá). */
    @Volatile var retryLeft = 1
    @Volatile var aborted = false

    fun abort() {
        NativeLog.i("BLE: přerušeno uživatelem")
        aborted = true
        drop(address)
        connLatch.countDown(); opLatch?.countDown()
    }
    @Volatile private var currentIdx = 0

    fun link(pairIdx: Int): NativeLink = BleLinkNative(this, pairIdx)

    @Synchronized
    fun reconnect() { closeGatt(); Thread.sleep(500); ensureConnected() }

    fun rxRead(n: Int, ms: Int): ByteArray = rx.read(n, ms)
    fun rxSize(): Int = rx.size()
    fun rxClear() = rx.clear()
    fun pairCount(): Int = pairs.size
    fun pairName(i: Int): String = pairs.getOrNull(i)?.let { "${it.service}".take(8) + " (" + "${it.rx.uuid}".take(8) + "/" + "${it.tx.uuid}".take(8) + ")" } ?: ""

    internal fun closeGatt() {
        gatt?.let { g ->
            runCatching { g.disconnect() }
            runCatching { g.close() }
        }
        gatt = null; connected = false; pairs = emptyList(); current = null
        rx.closed = true; rx.wake()
    }

    companion object {
        private const val TAG = "Kreeket"
        private val NUS = UUID.fromString("6e400001-b5a3-f393-e0a9-e50e24dcca9e")
        private val CCCD = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")
        private val AUTH_ERRORS = setOf(5, 15, 137)
        private val SKIP_SVC = listOf("00001800", "00001801", "0000180a", "0000fe59", "00001530-1212-efde")
        private val sessions = HashMap<String, BleSession>()

        @Synchronized
        fun get(ctx: Context, address: String): BleSession =
            sessions.getOrPut(address) { BleSession(ctx.applicationContext, address) }

        @Synchronized
        fun drop(address: String) { sessions.remove(address)?.closeGatt() }

        @Synchronized
        fun dropAll() { sessions.values.forEach { it.closeGatt() }; sessions.clear() }
    }
}

/** Linka pro Python nad sdíleným BLE spojením (veřejná třída – Chaquopy). */
class BleLinkNative(private val s: BleSession, private val pairIdx: Int) : NativeLink {
    override fun open(baud: Int, rtscts: Boolean) { s.retryLeft = 1; s.ensureConnected(); s.usePair(pairIdx) }
    override fun abort() = s.abort()
    override fun setSignals(rts: Boolean, dtr: Boolean) {}
    override fun setBaud(baud: Int) {}
    override fun read(n: Int, ms: Int): ByteArray = s.rxRead(n, ms)
    override fun write(data: ByteArray) = s.write(data)
    override fun available(): Int = s.rxSize()
    override fun resetInput() = s.rxClear()
    override fun close() { /* spojení zůstává pro další přenos */ }
    override fun pairCount(): Int = s.pairCount()
    override fun pairName(i: Int): String = s.pairName(i)
    override fun usePair(i: Int) {
        try {
            s.usePair(i)
        } catch (e: Exception) {
            if (s.aborted || s.retryLeft <= 0) throw e
            s.retryLeft--
            // GATT zaseknutý (nevyřízená operace z předchozí linky) → znovu připojit
            NativeLog.i("BLE: přepnutí linky selhalo ($e) – připojuji znovu")
            s.reconnect()
            s.usePair(i)
        }
    }
}

/** Události nativní části (BLE, USB) – kopie jde do diagnostiky v O programu. */
object NativeLog {
    private val lines = ArrayDeque<String>()
    private val fmt = java.text.SimpleDateFormat("HH:mm:ss.SSS", java.util.Locale.ROOT)

    @Synchronized
    fun i(msg: String) {
        Log.i("Kreeket", msg)
        lines.addLast("${fmt.format(java.util.Date())} $msg")
        while (lines.size > 300) lines.removeFirst()
    }

    @Synchronized
    fun text(): String = lines.joinToString("\n")
}
