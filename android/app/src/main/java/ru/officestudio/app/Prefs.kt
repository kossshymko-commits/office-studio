package ru.officestudio.app

import android.content.Context
import android.content.SharedPreferences
import ru.officestudio.core.Data
import ru.officestudio.core.Templates

/** Настройки и «Мои данные». Пароли облака хранятся только на телефоне. */
object Prefs {
    private lateinit var sp: SharedPreferences
    fun init(c: Context) { sp = c.getSharedPreferences("office_studio", Context.MODE_PRIVATE) }

    private fun s(k: String, d: String = "") = sp.getString(k, d) ?: d
    private fun put(k: String, v: String) = sp.edit().putString(k, v).apply()

    /** system / light / dark */
    var theme: String get() = s("theme", "system"); set(v) = put("theme", v)
    /** auto / 4b / 2b / cloud / off */
    var aiMode: String get() = s("ai_mode", "auto"); set(v) = put("ai_mode", v)
    /** gemini / openai / claude / yandex */
    var cloudProvider: String get() = s("cloud_provider", "gemini"); set(v) = put("cloud_provider", v)
    var cloudKey: String get() = s("cloud_key"); set(v) = put("cloud_key", v)
    var cloudModel: String get() = s("cloud_model"); set(v) = put("cloud_model", v)
    var cloudUrl: String get() = s("cloud_url"); set(v) = put("cloud_url", v)
    var cloudFallback: Boolean get() = sp.getBoolean("cloud_fallback", true); set(v) = sp.edit().putBoolean("cloud_fallback", v).apply()
    var yaLogin: String get() = s("ya_login"); set(v) = put("ya_login", v)
    var yaPass: String get() = s("ya_pass"); set(v) = put("ya_pass", v)
    var readerFont: Int get() = sp.getInt("reader_font", 18); set(v) = sp.edit().putInt("reader_font", v).apply()
    var readerTheme: String get() = s("reader_theme", "light"); set(v) = put("reader_theme", v)
    var noAds: Boolean get() = sp.getBoolean("no_ads", false); set(v) = sp.edit().putBoolean("no_ads", v).apply()
    var onboarded: Boolean get() = sp.getBoolean("onboarded", false); set(v) = sp.edit().putBoolean("onboarded", v).apply()
    var signaturePath: String get() = s("signature"); set(v) = put("signature", v)
    var stampPath: String get() = s("stamp"); set(v) = put("stamp", v)

    fun bookmark(key: String): Int = sp.getInt("bm_$key", 0)
    fun setBookmark(key: String, pos: Int) = sp.edit().putInt("bm_$key", pos).apply()

    /** Мои данные для автозаполнения. */
    var profile: Map<String, String>
        get() = runCatching {
            @Suppress("UNCHECKED_CAST")
            (Data.parseJson(s("profile", "{}")) as? Map<String, Any?>)?.mapValues { it.value?.toString() ?: "" } ?: emptyMap()
        }.getOrDefault(emptyMap())
        set(v) = put("profile", Data.jsonString(v))

    fun profileFilled() = Templates.PROFILE_FIELDS.count { !profile[it].isNullOrBlank() }
}
