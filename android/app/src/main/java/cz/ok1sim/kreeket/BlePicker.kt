// KREEKET – výběr Bluetooth LE rádia (GPLv3)
package cz.ok1sim.kreeket

import android.annotation.SuppressLint
import android.app.Activity
import android.app.AlertDialog
import android.bluetooth.le.BluetoothLeScanner
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Handler
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.BaseAdapter
import android.widget.LinearLayout
import android.widget.ListView
import android.widget.ProgressBar
import android.widget.TextView
import org.json.JSONObject

/**
 * Dialog s hledáním BLE zařízení. Pravděpodobná rádia (naposledy použité,
 * známé služby, název podobný rádiu) jsou nahoře a zvýrazněná; zařízení bez
 * názvu (sluchátka, hodinky, majáčky… v okolí) jsou schovaná za tlačítkem.
 */
class BlePicker(
    private val act: Activity,
    private val main: Handler,
    private val scanner: BluetoothLeScanner,
    private val labels: JSONObject,
    private val onPick: (address: String, name: String) -> Unit,
    private val onCancel: () -> Unit,
) {
    private class Dev(val address: String) {
        var name: String? = null
        var rssi = -127
        var radioLike = false
    }

    private val found = LinkedHashMap<String, Dev>()
    private var shown: List<Dev> = emptyList()
    private var showUnnamed = false
    private var done = false
    private var scanning = true
    private val lastId = labels.optString("lastId")

    private fun dp(v: Int) = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), act.resources.displayMetrics).toInt()
    private fun attrColor(attr: Int, ctx: android.content.Context): Int {
        val tv = TypedValue()
        ctx.theme.resolveAttribute(attr, tv, true)
        return if (tv.resourceId != 0) ctx.getColor(tv.resourceId) else tv.data
    }

    private fun score(d: Dev): Int = when {
        d.address == lastId -> 0
        d.radioLike -> 1
        d.name != null -> 2
        else -> 3
    }

    private fun sorted(): List<Dev> = found.values.sortedWith(compareBy({ score(it) }, { -it.rssi }))

    @SuppressLint("MissingPermission")
    fun show() {
        val ctx = AlertDialog.Builder(act).context
        val fg = attrColor(android.R.attr.textColorPrimary, ctx)
        val dim = attrColor(android.R.attr.textColorSecondary, ctx)
        val accent = 0xFF3DBFA3.toInt()

        val title = TextView(ctx).apply {
            text = labels.optString("pick", "Bluetooth")
            textSize = 20f; setTypeface(typeface, Typeface.BOLD); setTextColor(fg)
        }
        val spinner = ProgressBar(ctx).apply { isIndeterminate = true }
        val status = TextView(ctx).apply {
            text = labels.optString("searching", "…"); textSize = 13f; setTextColor(dim)
        }
        val head = LinearLayout(ctx).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(24), dp(20), dp(20), dp(4))
            addView(LinearLayout(ctx).apply {
                orientation = LinearLayout.VERTICAL
                addView(title); addView(status)
            }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            addView(spinner, LinearLayout.LayoutParams(dp(28), dp(28)))
        }
        val hint = TextView(ctx).apply {
            text = labels.optString("wait"); textSize = 14f; setTextColor(dim)
            setPadding(dp(24), dp(16), dp(24), dp(16))
        }

        val adapter = object : BaseAdapter() {
            override fun getCount() = shown.size
            override fun getItem(i: Int) = shown[i]
            override fun getItemId(i: Int) = i.toLong()
            override fun getView(i: Int, convert: View?, parent: ViewGroup): View {
                val d = shown[i]
                val hot = score(d) <= 1
                val row = LinearLayout(ctx).apply {
                    orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
                    setPadding(dp(20), dp(10), dp(20), dp(10))
                    minimumHeight = dp(60)
                }
                val icon = TextView(ctx).apply {
                    text = if (hot) "📻" else "ᛒ"
                    textSize = if (hot) 20f else 18f
                    gravity = Gravity.CENTER
                    setTextColor(if (hot) accent else dim)
                    background = GradientDrawable().apply {
                        shape = GradientDrawable.OVAL
                        setColor(if (hot) (accent and 0x00FFFFFF) or 0x33000000 else (dim and 0x00FFFFFF) or 0x1F000000)
                    }
                }
                row.addView(icon, LinearLayout.LayoutParams(dp(40), dp(40)).apply { marginEnd = dp(14) })
                val texts = LinearLayout(ctx).apply { orientation = LinearLayout.VERTICAL }
                texts.addView(TextView(ctx).apply {
                    text = d.name ?: labels.optString("noname", "(no name)")
                    textSize = 17f; setTextColor(if (d.name == null) dim else fg)
                    if (hot) setTypeface(typeface, Typeface.BOLD)
                    maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END
                })
                val tags = ArrayList<String>()
                if (d.address == lastId) tags.add(labels.optString("last", "last used"))
                else if (d.radioLike) tags.add(labels.optString("radio", "radio"))
                texts.addView(TextView(ctx).apply {
                    text = (if (tags.isEmpty()) "" else tags.joinToString(" · ") + " · ") + d.address
                    textSize = 12.5f; setTextColor(if (tags.isEmpty()) dim else accent)
                    maxLines = 1
                })
                row.addView(texts, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
                row.addView(TextView(ctx).apply {
                    // síla signálu: 4 sloupečky + dBm
                    val bars = when { d.rssi >= -60 -> 4; d.rssi >= -70 -> 3; d.rssi >= -80 -> 2; else -> 1 }
                    text = android.text.SpannableStringBuilder("▂▄▆█\n${d.rssi} dBm").apply {
                        setSpan(android.text.style.ForegroundColorSpan(if (hot) accent else fg), 0, bars, 0)
                        setSpan(android.text.style.ForegroundColorSpan((dim and 0x00FFFFFF) or 0x40000000), bars, 4, 0)
                    }
                    textSize = 11.5f; gravity = Gravity.END; setTextColor(dim)
                }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { marginStart = dp(10) })
                return row
            }
        }
        val list = ListView(ctx).apply {
            this.adapter = adapter
            divider = GradientDrawable().apply { setColor((dim and 0x00FFFFFF) or 0x22000000) }
            dividerHeight = 1
        }
        val more = TextView(ctx).apply {
            textSize = 14f; setTextColor(accent); gravity = Gravity.CENTER
            setPadding(dp(20), dp(14), dp(20), dp(14))
            visibility = View.GONE
            val tv = TypedValue()
            ctx.theme.resolveAttribute(android.R.attr.selectableItemBackground, tv, true)
            setBackgroundResource(tv.resourceId)
        }
        val body = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            addView(head); addView(hint)
            // pevná výška: dialog neposkakuje, jak zařízení přibývají
            addView(list, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                (act.resources.displayMetrics.heightPixels * 0.45).toInt()))
            addView(more)
        }

        val cb = object : ScanCallback() {
            override fun onScanResult(type: Int, r: ScanResult) {
                val rec = r.scanRecord
                val name = (rec?.deviceName ?: runCatching { r.device.name }.getOrNull())?.trim()?.takeIf { it.isNotEmpty() }
                val uuids = rec?.serviceUuids?.map { it.uuid.toString().lowercase() }.orEmpty()
                main.post {
                    val d = found.getOrPut(r.device.address) { Dev(r.device.address) }
                    if (name != null) d.name = name
                    d.rssi = r.rssi
                    if (!d.radioLike) d.radioLike = looksLikeRadio(d.name, uuids)
                    refresh(adapter, more, hint, status)
                }
            }
        }
        fun stop() { runCatching { scanner.stopScan(cb) } }

        val dlg = AlertDialog.Builder(act)
            .setView(body)
            .setNegativeButton(labels.optString("cancel", "Cancel")) { _, _ -> }
            .create()
        list.setOnItemClickListener { _, _, i, _ ->
            val d = shown[i]
            done = true; stop(); dlg.dismiss()
            onPick(d.address, d.name ?: labels.optString("noname", ""))
        }
        more.setOnClickListener { showUnnamed = true; refresh(adapter, more, hint, status) }
        dlg.setOnDismissListener { stop(); if (!done) { done = true; onCancel() } }
        dlg.show()
        // ladicí ukázka vzhledu (emulátor nemá BLE zařízení v okolí)
        if (labels.optBoolean("demo") && (act.applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0) {
            listOf(Triple("2B:4D:87:DA:4E:F5", null, -56), Triple("7C:4D:58:52:09:A2", null, -59),
                Triple("C5:B7:CA:0D:11:84", "Galaxy Buds", -60), Triple("A4:C1:38:11:22:33", "UV-K10 Pro", -64),
                Triple("41:75:8D:0E:D0:E5", null, -71), Triple("DF:01:73:9D:9B:3C", "Mi Band 8", -83)
            ).forEach { (a, n, r) ->
                found[a] = Dev(a).apply { name = n; rssi = r; radioLike = looksLikeRadio(n, emptyList()) }
            }
        }
        refresh(adapter, more, hint, status)

        scanner.startScan(null, ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(), cb)
        // po 15 s konec hledání (šetří baterii); zůstane, co se našlo
        main.postDelayed({
            stop(); scanning = false
            spinner.visibility = View.GONE
            if (!done) refresh(adapter, more, hint, status)
        }, 15000)
    }

    private fun refresh(adapter: BaseAdapter, more: TextView, hint: TextView, status: TextView) {
        val all = sorted()
        val unnamed = all.count { it.name == null && score(it) > 1 }
        shown = if (showUnnamed) all else all.filter { it.name != null || score(it) <= 1 }
        adapter.notifyDataSetChanged()
        more.visibility = if (unnamed > 0 && !showUnnamed) View.VISIBLE else View.GONE
        more.text = "▾  " + labels.optString("unnamed", "{n}").replace("{n}", unnamed.toString())
        hint.visibility = if (all.none { score(it) <= 1 }) View.VISIBLE else View.GONE
        status.text = if (scanning) labels.optString("searching", "…")
        else if (all.isEmpty()) labels.optString("none", "")
        else labels.optString("title", "Bluetooth")
    }

    companion object {
        /** Služby, přes které rádia mluví (UV-K10 Pro ff12, HM-10/CC254x ffe0, Nordic UART). */
        private val RADIO_SVC = listOf("0000ff12", "0000ffe0", "6e400001")
        private val RADIO_NAME = Regex(
            "(?i)(quansheng|uv-?k\\d|uv-?5r|5rm|walkie|\\bk(5|6|10)\\b|baofeng|btech|b-tech|radtel|radioddity|tidradio|td-?h\\d|" +
                "vero|vr-n|retevis|wouxun|anytone|yaesu|kenwood|icom|ft-?\\d|ic-?\\d|th-?d\\d|radio|uart|serial)")

        fun looksLikeRadio(name: String?, uuids: List<String>): Boolean =
            uuids.any { u -> RADIO_SVC.any { u.startsWith(it) } } || (name != null && RADIO_NAME.containsMatchIn(name))
    }
}
