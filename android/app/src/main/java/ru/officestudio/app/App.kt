package ru.officestudio.app

import android.app.Application
import android.content.Context
import com.tom_roush.pdfbox.android.PDFBoxResourceLoader
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob

class App : Application() {
    override fun onCreate() {
        super.onCreate()
        ctx = this
        Prefs.init(this)
        runCatching { PDFBoxResourceLoader.init(this) }
        History.load(this)
        if (!Prefs.noAds) Ads.init(this)
    }

    companion object {
        lateinit var ctx: Context
            private set
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    }
}
