package ru.officestudio.app

import android.app.Activity
import android.content.Context
import android.os.Handler
import android.os.Looper
import com.yandex.mobile.ads.common.AdError
import com.yandex.mobile.ads.common.AdRequest
import com.yandex.mobile.ads.common.AdRequestError
import com.yandex.mobile.ads.common.ImpressionData
import com.yandex.mobile.ads.common.YandexAds
import com.yandex.mobile.ads.interstitial.InterstitialAd
import com.yandex.mobile.ads.interstitial.InterstitialAdEventListener
import com.yandex.mobile.ads.interstitial.InterstitialAdLoadListener
import com.yandex.mobile.ads.interstitial.InterstitialAdLoader

/** Реклама РСЯ: полноэкранная перед сохранением результата и баннер на главном экране (в редакторах рекламы нет). */
object Ads {
    /** Для служебной съёмки экранов: баннер не показывается. */
    @Volatile var hidden = false
    private var loader: InterstitialAdLoader? = null
    private var ad: InterstitialAd? = null
    private var loading = false

    fun init(context: Context) {
        runCatching {
            YandexAds.initialize(context) { preload(context) }
        }
    }

    fun preload(context: Context) {
        if (ad != null || loading) return
        loading = true
        val l = loader ?: InterstitialAdLoader(context.applicationContext).also { loader = it }
        runCatching {
            l.loadAd(AdRequest.Builder(BuildConfig.AD_INTERSTITIAL).build(), object : InterstitialAdLoadListener {
                override fun onAdLoaded(interstitialAd: InterstitialAd) { ad = interstitialAd; loading = false }
                override fun onAdFailedToLoad(error: AdRequestError) { loading = false }
            })
        }.onFailure { loading = false }
    }

    /** Показать рекламу (если готова) и потом выполнить действие. Без интернета — сразу действие. */
    fun showThen(activity: Activity, action: () -> Unit) {
        val a = ad
        if (a == null) { action(); preload(activity); return }
        ad = null
        var done = false
        fun finish() { if (!done) { done = true; action(); preload(activity) } }
        a.setAdEventListener(object : InterstitialAdEventListener {
            override fun onAdShown() {}
            override fun onAdFailedToShow(adError: AdError) = finish()
            override fun onAdDismissed() = finish()
            override fun onAdClicked() {}
            override fun onAdImpression(impressionData: ImpressionData?) {}
        })
        runCatching { a.show(activity) }.onFailure { finish() }
        // страховка: если реклама зависла — продолжаем через 60 с
        Handler(Looper.getMainLooper()).postDelayed({ finish() }, 60_000)
    }
}
