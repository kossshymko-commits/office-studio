package ru.officestudio.app

import android.content.ComponentCallbacks2
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import ru.officestudio.app.ai.LocalAi
import ru.officestudio.app.ui.AllToolsScreen
import ru.officestudio.app.ui.AnimatedBackground
import ru.officestudio.app.ui.ChatScreen
import ru.officestudio.app.ui.DeckEditor
import ru.officestudio.app.ui.DocEditor
import ru.officestudio.app.ui.GroupScreen
import ru.officestudio.app.ui.HistoryScreen
import ru.officestudio.app.ui.HomeScreen
import ru.officestudio.app.ui.Nav
import ru.officestudio.app.ui.OfficeTheme
import ru.officestudio.app.ui.PdfEditScreen
import ru.officestudio.app.ui.PdfFormScreen
import ru.officestudio.app.ui.ProfileScreen
import ru.officestudio.app.ui.QrScanScreen
import ru.officestudio.app.ui.QueueScreen
import ru.officestudio.app.ui.ReaderScreen
import ru.officestudio.app.ui.ResultScreen
import ru.officestudio.app.ui.ScannerScreen
import ru.officestudio.app.ui.Screen
import ru.officestudio.app.ui.SettingsScreen
import ru.officestudio.app.ui.SheetEditor
import ru.officestudio.app.ui.SignPadScreen
import ru.officestudio.app.ui.TemplatesScreen
import ru.officestudio.app.ui.ToolScreen
import ru.officestudio.app.ui.JobsPill
import ru.officestudio.app.ui.toast

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(statusBarStyle = SystemBarStyle.auto(android.graphics.Color.TRANSPARENT, android.graphics.Color.TRANSPARENT))
        super.onCreate(savedInstanceState)
        current = this
        handleIntent(intent)
        setContent {
            OfficeTheme {
                val dark = ru.officestudio.app.ui.isDark()
                // значки строки состояния — под тему приложения, а не телефона
                androidx.compose.runtime.LaunchedEffect(dark) {
                    androidx.core.view.WindowCompat.getInsetsController(window, window.decorView).apply {
                        isAppearanceLightStatusBars = !dark; isAppearanceLightNavigationBars = !dark
                    }
                }
                // цвет текста по умолчанию — из темы (иначе в тёмной теме он остаётся чёрным)
                androidx.compose.runtime.CompositionLocalProvider(androidx.compose.material3.LocalContentColor provides androidx.compose.material3.MaterialTheme.colorScheme.onBackground) {
                Box(Modifier.fillMaxSize()) {
                    AnimatedBackground()
                    BackHandler(enabled = Nav.stack.size > 1) { Nav.back() }
                    val depth = Nav.stack.size
                    AnimatedContent(targetState = Nav.current to depth, transitionSpec = {
                        val fwd = targetState.second >= initialState.second
                        (slideInHorizontally(tween(320)) { if (fwd) it / 5 else -it / 5 } + fadeIn(tween(260)) + scaleIn(tween(320), initialScale = 0.98f))
                            .togetherWith(slideOutHorizontally(tween(260)) { if (fwd) -it / 8 else it / 8 } + fadeOut(tween(200)))
                    }, label = "nav") { (s, _) -> ScreenHost(s) }
                    JobsPill()
                }
                }
            }
        }
    }

    @Composable
    private fun ScreenHost(s: Screen) {
        when (s) {
            is Screen.Home -> HomeScreen()
            is Screen.Group -> GroupScreen(s.id)
            is Screen.Tool -> ToolScreen(s)
            is Screen.Result -> ResultScreen(s)
            is Screen.Settings -> SettingsScreen()
            is Screen.AllTools -> AllToolsScreen()
            is Screen.Doc -> DocEditor(s.file)
            is Screen.Sheet -> SheetEditor(s.file)
            is Screen.Deck -> DeckEditor(s.file)
            is Screen.Scanner -> ScannerScreen()
            is Screen.QrScan -> QrScanScreen()
            is Screen.Chat -> ChatScreen(s.files)
            is Screen.Templates -> TemplatesScreen()
            is Screen.Profile -> ProfileScreen()
            is Screen.SignPad -> SignPadScreen()
            is Screen.PdfEdit -> PdfEditScreen(s.file)
            is Screen.PdfForm -> PdfFormScreen(s.file)
            is Screen.Reader -> ReaderScreen(s.file)
            is Screen.History -> HistoryScreen()
            is Screen.Queue -> QueueScreen()
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleIntent(intent)
    }

    override fun onDestroy() {
        if (current === this) current = null
        super.onDestroy()
    }

    @Suppress("DEPRECATION")
    override fun onTrimMemory(level: Int) {
        super.onTrimMemory(level)
        // телефону не хватает памяти — выгружаем модель ИИ (загрузится снова при следующем вопросе)
        if (level >= ComponentCallbacks2.TRIM_MEMORY_RUNNING_CRITICAL && !LocalAi.busy) LocalAi.unload()
    }

    private fun handleIntent(i: Intent?) {
        i ?: return
        val uris = mutableListOf<Uri>()
        when (i.action) {
            Intent.ACTION_SEND -> (if (Build.VERSION.SDK_INT >= 33) i.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java) else i.getParcelableExtra(Intent.EXTRA_STREAM))?.let { uris += it }
            Intent.ACTION_SEND_MULTIPLE -> (if (Build.VERSION.SDK_INT >= 33) i.getParcelableArrayListExtra(Intent.EXTRA_STREAM, Uri::class.java) else i.getParcelableArrayListExtra(Intent.EXTRA_STREAM))?.let { uris += it }
            Intent.ACTION_VIEW -> i.data?.let { uris += it }
        }
        val sharedText = if (i.action == Intent.ACTION_SEND && uris.isEmpty()) i.getStringExtra(Intent.EXTRA_TEXT) else null
        if (uris.isEmpty() && sharedText == null) return
        i.action = null
        lifecycleScope.launch {
            val files = withContext(Dispatchers.IO) {
                uris.mapNotNull { runCatching { Files.import(this@MainActivity, it) }.getOrNull() } +
                    (sharedText?.let { t -> listOf(java.io.File(Files.inDir(this@MainActivity), "Текст ${System.currentTimeMillis() % 100000}.txt").apply { writeText(t) }) } ?: emptyList())
            }
            if (files.isEmpty()) { toast(this@MainActivity, "Не удалось открыть файл"); return@launch }
            Nav.home()
            Nav.incoming.value = files
            // одна книга или PDF «Открыть с помощью» — сразу в читалку/просмотр
            if (i.data != null && files.size == 1 && files[0].extension.lowercase() in setOf("epub", "fb2")) Nav.go(Screen.Reader(files[0]))
        }
    }

    companion object {
        @Volatile var current: MainActivity? = null
    }
}
