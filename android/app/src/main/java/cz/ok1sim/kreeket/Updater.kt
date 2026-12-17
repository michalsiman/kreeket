// KREEKET pro Android – aktualizace aplikace z GitHub Releases
// Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
//
// Vydání pro Android mají značku android-v<verze>.<versionCode> a u sebe
// KREEKET-…-android.apk + .sha256 (android/release.sh). Před instalací se
// ověří otisk SHA-256, název balíčku, vyšší versionCode a hlavně podpisový
// certifikát – musí být stejný jako u nainstalované aplikace (podvržený
// balíček by Android stejně odmítl, takhle to uživatel ví hned).
package cz.ok1sim.kreeket

import android.app.Activity
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInfo
import android.content.pm.PackageInstaller
import android.content.pm.PackageManager
import android.os.Build
import android.os.SystemClock
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicBoolean

object Updater {
    const val API = "https://api.github.com/repos/michalsiman/kreeket/releases?per_page=100"
    private const val DOWNLOADS = "https://github.com/michalsiman/kreeket/releases/download/"
    private const val TAG_PREFIX = "android-v"
    private const val MAX_APK = 300L * 1024 * 1024
    const val ACTION_STATUS = "cz.ok1sim.kreeket.UPDATE_STATUS"

    class UpdError(val code: String, detail: String = "") : Exception(detail)

    @Suppress("DEPRECATION")
    private val SIG_FLAGS = PackageManager.GET_SIGNATURES or
        (if (Build.VERSION.SDK_INT >= 28) PackageManager.GET_SIGNING_CERTIFICATES else 0)

    fun installed(ctx: Context): PackageInfo = ctx.packageManager.getPackageInfo(ctx.packageName, 0)

    private fun open(url: String, accept: String? = null): HttpURLConnection {
        val c = URL(url).openConnection() as HttpURLConnection
        c.connectTimeout = 15_000
        c.readTimeout = 30_000
        c.instanceFollowRedirects = true
        c.setRequestProperty("User-Agent", "KREEKET-Android")
        accept?.let { c.setRequestProperty("Accept", it) }
        val rc = try { c.responseCode } catch (e: IOException) { throw UpdError("network", e.message ?: e.toString()) }
        if (rc == 429 || (rc == 403 && c.getHeaderField("X-RateLimit-Remaining") == "0")) throw UpdError("rate_limit")
        if (rc !in 200..299) throw UpdError("network", "HTTP $rc")
        return c
    }

    private fun readLimited(inp: InputStream, max: Int): ByteArray {
        val out = java.io.ByteArrayOutputStream()
        val buf = ByteArray(16 * 1024)
        while (true) {
            val n = try { inp.read(buf) } catch (e: IOException) { throw UpdError("network", e.message ?: "") }
            if (n < 0) break
            out.write(buf, 0, n)
            if (out.size() > max) throw UpdError("network", "response too large")
        }
        return out.toByteArray()
    }

    /** Nejnovější vydání pro Android s vyšším versionCode než nainstalovaná aplikace. */
    fun check(ctx: Context, allowBeta: Boolean, api: String, trusted: Boolean): JSONObject {
        val cur = installed(ctx).longVersionCode
        val body = open(api, "application/vnd.github+json").inputStream.use { readLimited(it, 8 shl 20) }
        val arr = try { JSONArray(String(body, Charsets.UTF_8)) } catch (e: JSONException) {
            throw UpdError("network", "invalid JSON from GitHub")
        }
        var best: JSONObject? = null
        var bestCode = cur
        for (i in 0 until arr.length()) {
            val r = arr.optJSONObject(i) ?: continue
            if (r.optBoolean("draft")) continue
            val tag = r.optString("tag_name")
            if (!tag.startsWith(TAG_PREFIX)) continue          // vydání pro počítač přeskočit
            val pre = r.optBoolean("prerelease")
            if (pre && !allowBeta) continue
            val code = tag.substringAfterLast('.').toLongOrNull() ?: continue
            if (code <= bestCode) continue
            var apk: JSONObject? = null
            var sha: JSONObject? = null
            val assets = r.optJSONArray("assets") ?: continue
            for (j in 0 until assets.length()) {
                val a = assets.optJSONObject(j) ?: continue
                val n = a.optString("name")
                if (n.endsWith("-android.apk")) apk = a
                else if (n.endsWith("-android.apk.sha256")) sha = a
            }
            if (apk == null || sha == null) continue
            val apkUrl = apk.optString("browser_download_url")
            val shaUrl = sha.optString("browser_download_url")
            // jen soubory z vydání tohoto repozitáře (ladicí server jen v ladicím APK)
            if (!trusted && !(apkUrl.startsWith(DOWNLOADS) && shaUrl.startsWith(DOWNLOADS))) continue
            bestCode = code
            best = JSONObject()
                .put("version", tag.removePrefix(TAG_PREFIX).substringBeforeLast('.'))
                .put("code", code).put("beta", pre)
                .put("notes", r.optString("body"))
                .put("page", r.optString("html_url"))
                .put("published", r.optString("published_at").take(10))
                .put("apk", apkUrl).put("sha", shaUrl).put("size", apk.optLong("size"))
        }
        return JSONObject().put("current", cur).put("found", best != null).apply { best?.let { put("info", it) } }
    }

    /** Stáhne APK do cache, ověří ho a vrátí soubor připravený k instalaci. */
    fun download(ctx: Context, info: JSONObject, progress: (Long, Long) -> Unit, cancel: AtomicBoolean): File {
        val shaText = String(open(info.getString("sha")).inputStream.use { readLimited(it, 4096) }, Charsets.UTF_8)
        val want = Regex("^[0-9a-fA-F]{64}").find(shaText.trim())?.value?.lowercase()
            ?: throw UpdError("bad_hash", "sha256")
        val dir = File(ctx.cacheDir, "update").apply { deleteRecursively(); mkdirs() }
        val f = File(dir, "kreeket-update.apk")
        val c = open(info.getString("apk"))
        val total = c.contentLengthLong.takeIf { it > 0 } ?: info.optLong("size")
        if (total > MAX_APK) throw UpdError("bad_archive", "too large")
        val md = MessageDigest.getInstance("SHA-256")
        try {
            c.inputStream.use { inp ->
                f.outputStream().use { out ->
                    val buf = ByteArray(64 * 1024)
                    var got = 0L
                    var last = 0L
                    while (true) {
                        if (cancel.get()) throw UpdError("cancelled")
                        val n = inp.read(buf)
                        if (n < 0) break
                        out.write(buf, 0, n)
                        md.update(buf, 0, n)
                        got += n
                        if (got > MAX_APK) throw UpdError("bad_archive", "too large")
                        val now = SystemClock.uptimeMillis()
                        if (now - last > 150) { progress(got, total); last = now }
                    }
                    progress(got, total)
                }
            }
        } catch (e: IOException) {
            f.delete()
            throw UpdError("network", e.message ?: e.toString())
        } catch (e: UpdError) {
            f.delete()
            throw e
        }
        val hex = md.digest().joinToString("") { "%02x".format(it) }
        if (hex != want) { f.delete(); throw UpdError("bad_hash") }
        verifyApk(ctx, f)
        return f
    }

    private fun certs(pi: PackageInfo): Set<String> {
        val raw = if (Build.VERSION.SDK_INT >= 28 && pi.signingInfo != null) {
            pi.signingInfo!!.apkContentsSigners
        } else {
            @Suppress("DEPRECATION") pi.signatures
        }
        val md = { b: ByteArray -> MessageDigest.getInstance("SHA-256").digest(b).joinToString("") { "%02x".format(it) } }
        return raw?.map { md(it.toByteArray()) }?.toSet() ?: emptySet()
    }

    /** Stejný balíček, vyšší verze a stejný podpisový klíč jako nainstalovaná aplikace. */
    fun verifyApk(ctx: Context, f: File) {
        val pm = ctx.packageManager
        val arc = pm.getPackageArchiveInfo(f.path, SIG_FLAGS) ?: run { f.delete(); throw UpdError("bad_archive", "not an APK") }
        val mine = pm.getPackageInfo(ctx.packageName, SIG_FLAGS)
        if (arc.packageName != ctx.packageName) { f.delete(); throw UpdError("bad_archive", arc.packageName) }
        val a = certs(arc)
        if (a.isEmpty() || a != certs(mine)) { f.delete(); throw UpdError("signer") }
        if (arc.longVersionCode <= mine.longVersionCode) { f.delete(); throw UpdError("bad_archive", "not newer") }
    }

    fun canInstall(ctx: Context): Boolean = ctx.packageManager.canRequestPackageInstalls()

    /**
     * Předá APK systémovému instalátoru (relace PackageInstaller). Výsledek
     * přijde jako broadcast ACTION_STATUS (NativeBridge); po úspěchu Android
     * běžící aplikaci ukončí a nahradí novou verzí.
     */
    fun install(act: Activity, f: File) {
        val inst = act.packageManager.packageInstaller
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL).apply {
            setAppPackageName(act.packageName)
            setSize(f.length())
            // Android 12+: aktualizace vlastní aplikace bez dalšího potvrzení,
            // pokud ji naposledy instalovala tahle aplikace (jinak se systém zeptá)
            if (Build.VERSION.SDK_INT >= 31) setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
        }
        val sid = inst.createSession(params)
        try {
            inst.openSession(sid).use { s ->
                s.openWrite("kreeket.apk", 0, f.length()).use { out ->
                    f.inputStream().use { it.copyTo(out, 64 * 1024) }
                    s.fsync(out)
                }
                val intent = Intent(ACTION_STATUS).setPackage(act.packageName)
                val pi = PendingIntent.getBroadcast(act, sid, intent,
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE)
                s.commit(pi.intentSender)
            }
        } catch (e: Exception) {
            runCatching { inst.abandonSession(sid) }
            throw UpdError("install", e.message ?: e.toString())
        }
    }
}
