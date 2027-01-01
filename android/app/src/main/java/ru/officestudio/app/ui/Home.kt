package ru.officestudio.app.ui

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.AttachFile
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.DocumentScanner
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import ru.officestudio.app.Ads
import ru.officestudio.app.BuildConfig
import ru.officestudio.app.History
import ru.officestudio.app.Prefs
import ru.officestudio.app.ai.Ai
import ru.officestudio.app.engine.Speech
import ru.officestudio.core.Catalog
import ru.officestudio.core.PKind
import java.io.File

private val QUICK = listOf(
    "scanner" to "📷 Скан в PDF", "pdf_to_word" to "📝 PDF → Word", "pdf_compress" to "🗜 Сжать PDF", "ocr" to "🔍 Фото → текст",
    "ai_text" to "✨ Пересказать", "pdf_merge" to "➕ Склеить PDF", "qr_make" to "▦ QR-код", "audio_transcribe" to "🎙 Голос → текст",
)

@Composable
fun HomeScreen() {
    val c = LocalContext.current
    val scope = rememberCoroutineScope()
    val files = remember { mutableStateListOf<File>() }
    var request by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var listening by remember { mutableStateOf<Job?>(null) }
    var hint by remember { mutableStateOf<String?>(null) }
    // файлы, присланные из других приложений
    val inc = Nav.incoming.value
    if (inc.isNotEmpty()) { files.addAll(inc.filter { it !in files }); Nav.incoming.value = emptyList() }

    val pick = rememberFilePicker { files.addAll(it) }
    val micPerm = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { ok -> if (!ok) toast(c, "Без доступа к микрофону голосовой ввод не работает") }

    fun go() {
        val exts = files.map { it.extension.lowercase() }
        if (request.isBlank() && files.isEmpty()) { toast(c, "Добавьте файл или напишите, что сделать"); return }
        if (request.isBlank()) {
            // только файлы — предложим подходящие функции
            val t = Catalog.tools.filter { t -> t.needsFiles && exts.all { t.accepts(it) } && t.inputs.isNotEmpty() }
            hint = "Что сделать с ${if (files.size == 1) "файлом" else "файлами"}? Напишите просьбу или выберите ниже."
            suggestions.clear(); suggestions.addAll(t.take(10).map { it.id }); return
        }
        busy = true
        scope.launch {
            val pick2 = runCatching { Ai.route(c, request, exts) }.getOrNull()
            busy = false
            if (pick2 == null) { toast(c, "Не понял просьбу. Попробуйте сказать иначе или выберите функцию ниже."); return@launch }
            val t = pick2.tool
            val needPw = t.params.any { it.kind == PKind.PASSWORD && pick2.params[it.key].isNullOrBlank() }
            val canRun = t.screen == null && !needPw && (!t.needsFiles || files.size >= t.minFiles) && t.confirm.isEmpty()
            val sent = files.toList()
            suggestions.clear(); suggestions.addAll(pick2.alternatives.map { it.id })
            hint = "Открываю «${t.title}»" + if (pick2.alternatives.isNotEmpty()) ". Если не то — ниже другие варианты." else ""
            Nav.openTool(t.id, sent, pick2.params + ("__request" to request), autoRun = canRun && t.id != "ai_text" || (t.id == "ai_text" && sent.isNotEmpty()))
        }
    }

    Box(Modifier.fillMaxSize()) {
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 180.dp), modifier = Modifier.fillMaxSize()) {
            item {
                Row(Modifier.fillMaxWidth().statusBarsPadding().padding(top = 8.dp, bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(42.dp).clip(RoundedCornerShape(13.dp)).background(Palette.accent3), contentAlignment = Alignment.Center) {
                        Text("OS", color = Color.White, fontWeight = FontWeight.Black, fontSize = 17.sp)
                    }
                    Column(Modifier.weight(1f).padding(start = 12.dp)) {
                        Text("Office Studio", style = MaterialTheme.typography.titleLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text(Ai.status(c), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                    IconButton({ Nav.go(Screen.AllTools) }) { Icon(Icons.Default.Search, "Найти функцию") }
                    IconButton({ Nav.go(Screen.History) }) { Icon(Icons.Default.History, "История") }
                    IconButton({ Nav.go(Screen.Settings) }) { Icon(Icons.Default.Settings, "Настройки") }
                }
            }
            // ── главный блок: файл + просьба
            item {
                GlassCard(Modifier.fillMaxWidth().padding(top = 8.dp), radius = 28.dp, pad = 18.dp) {
                    Text("Что сделать?", style = MaterialTheme.typography.headlineSmall)
                    Text("Добавьте файл и напишите своими словами — ИИ выберет нужную функцию и выполнит её.",
                        style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp, bottom = 12.dp))
                    if (files.isNotEmpty()) {
                        LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(bottom = 10.dp)) {
                            items(files.toList(), key = { it.path }) { f ->
                                Row(Modifier.clip(RoundedCornerShape(14.dp)).background(MaterialTheme.colorScheme.surfaceVariant).padding(start = 6.dp, top = 6.dp, bottom = 6.dp, end = 2.dp),
                                    verticalAlignment = Alignment.CenterVertically) {
                                    FileThumb(f, 32.dp, 8.dp)
                                    Text(f.name, Modifier.width(110.dp).padding(start = 6.dp), maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall)
                                    IconButton({ files.remove(f) }, Modifier.size(28.dp)) { Icon(Icons.Default.Close, "Убрать", Modifier.size(16.dp)) }
                                }
                            }
                        }
                    }
                    OutlinedTextField(request, { request = it }, Modifier.fillMaxWidth(), shape = RoundedCornerShape(18.dp),
                        placeholder = { Text("Например: сожми PDF и поставь пароль 1234") }, minLines = 2, maxLines = 5,
                        colors = OutlinedTextFieldDefaults.colors(unfocusedContainerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.4f), focusedContainerColor = MaterialTheme.colorScheme.surface))
                    Row(Modifier.fillMaxWidth().padding(top = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                        RoundIcon(Icons.Default.AttachFile, "Добавить файл") { pick(arrayOf("*/*")) }
                        Spacer(Modifier.width(10.dp))
                        RoundIcon(if (listening != null) Icons.Default.Stop else Icons.Default.Mic, "Сказать голосом", active = listening != null) {
                            val j = listening
                            if (j != null) { j.cancel(); listening = null; return@RoundIcon }
                            if (c.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) { micPerm.launch(Manifest.permission.RECORD_AUDIO); return@RoundIcon }
                            val before = request
                            listening = scope.launch {
                                runCatching { Speech.listen(c, { p -> request = (before + " " + p).trim() }, { fin -> request = (before + " " + fin).trim() }) }
                                    .onFailure { toast(c, "Голосовой ввод недоступен: ${it.message}") }
                                listening = null
                            }
                        }
                        Spacer(Modifier.weight(1f))
                        GradientButton(if (busy) "Думаю…" else "Сделать", enabled = !busy, icon = {
                            if (busy) CircularProgressIndicator(Modifier.size(18.dp), color = Color.White, strokeWidth = 2.dp)
                            else Icon(Icons.AutoMirrored.Filled.ArrowForward, null, tint = Color.White)
                        }) { go() }
                    }
                    AnimatedVisibility(hint != null || suggestions.isNotEmpty()) {
                        Column(Modifier.padding(top = 12.dp)) {
                            hint?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary) }
                            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 8.dp)) {
                                items(suggestions.toList()) { id ->
                                    val t = Catalog.toolMap[id] ?: return@items
                                    Pill("${t.emoji} ${t.title}") { Nav.openTool(id, files.toList(), Catalog.router.guessParams(t, request)) }
                                }
                            }
                        }
                    }
                }
            }
            // ── быстрые действия
            item {
                LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 14.dp)) {
                    items(QUICK) { (id, label) -> Pill(label, MaterialTheme.colorScheme.secondary) { Nav.openTool(id, files.toList()) } }
                }
            }
            // ── недавние результаты
            val recent = History.items.take(8)
            if (recent.isNotEmpty()) {
                item { SectionTitle("Недавние результаты", trailing = { Text("Все", color = MaterialTheme.colorScheme.primary, modifier = Modifier.clickable { Nav.go(Screen.History) }) }) }
                item {
                    LazyRow(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        items(recent) { h ->
                            val f = h.files.firstOrNull()
                            GlassCard(Modifier.width(156.dp), radius = 20.dp, pad = 10.dp, onClick = {
                                Nav.go(Screen.Result(null, h.title, h.files, h.notes, h.toolId))
                            }) {
                                if (f != null) FileThumb(f, 136.dp, 14.dp) else Box(Modifier.size(136.dp), contentAlignment = Alignment.Center) { Text("📝", fontSize = 40.sp) }
                                Text(h.title, style = MaterialTheme.typography.labelLarge, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 8.dp))
                                Text(f?.name ?: h.notes.lineSequence().firstOrNull().orEmpty(), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                        }
                    }
                }
            }
            // ── группы функций
            item { SectionTitle("Все инструменты · ${Catalog.tools.size}") }
            val rows = Catalog.groups.chunked(2)
            items(rows.size) { ri ->
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp), modifier = Modifier.padding(bottom = 12.dp)) {
                    rows[ri].forEachIndexed { k, g ->
                        GroupTile(g, Modifier.weight(1f), phase = (ri * 2 + k) * 0.17f)
                    }
                    if (rows[ri].size == 1) Spacer(Modifier.weight(1f))
                }
            }
            item {
                Text("Версия ${BuildConfig.VERSION_NAME} · работает без интернета", style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.fillMaxWidth().padding(top = 8.dp), textAlign = androidx.compose.ui.text.style.TextAlign.Center)
            }
        }

        // ── плавающие кнопки и баннер
        Column(Modifier.align(Alignment.BottomCenter).fillMaxWidth().navigationBarsPadding()) {
            Row(Modifier.fillMaxWidth().padding(end = 16.dp, bottom = 12.dp), horizontalArrangement = Arrangement.End, verticalAlignment = Alignment.Bottom) {
                FloatingActionButton(onClick = { pick(arrayOf("*/*")) }, shape = RoundedCornerShape(18.dp), containerColor = MaterialTheme.colorScheme.surface) {
                    Icon(Icons.Default.AttachFile, "Открыть файл")
                }
                Spacer(Modifier.width(12.dp))
                ExtendedFloatingActionButton(onClick = { Nav.go(Screen.Scanner) }, shape = RoundedCornerShape(20.dp),
                    containerColor = MaterialTheme.colorScheme.primary, contentColor = MaterialTheme.colorScheme.onPrimary,
                    icon = { Icon(Icons.Default.DocumentScanner, null) }, text = { Text("Сканер") })
            }
            if (!Prefs.noAds && !Ads.hidden) BannerAd()
        }
    }
}

private val suggestions = mutableStateListOf<String>()

@Composable
fun RoundIcon(icon: androidx.compose.ui.graphics.vector.ImageVector, desc: String, active: Boolean = false, onClick: () -> Unit) {
    Box(Modifier.size(46.dp).clip(CircleShape).background(if (active) Palette.Red.copy(alpha = 0.18f) else MaterialTheme.colorScheme.primary.copy(alpha = 0.1f)).clickable(onClick = onClick),
        contentAlignment = Alignment.Center) {
        Icon(icon, desc, tint = if (active) Palette.Red else MaterialTheme.colorScheme.primary)
    }
}

@Composable
fun GroupTile(g: ru.officestudio.core.GroupInfo, modifier: Modifier, phase: Float) {
    val col = Color(g.color).let { if (isDark() && g.color == 0xFF111827.toInt()) Color(0xFFE5E7EB) else it }
    val n = Catalog.inGroup(g.id).size
    Box(modifier.tilt3d(phase, onClick = { Nav.go(Screen.Group(g.id)) })) {
        GlassCard(Modifier.fillMaxWidth(), radius = 24.dp, pad = 14.dp) {
            Box(Modifier.fillMaxWidth().aspectRatio(1.7f).clip(RoundedCornerShape(18.dp)).background(col.copy(alpha = 0.1f))) {
                GroupAnim(g.anim, col, Modifier.fillMaxSize().padding(10.dp))
            }
            Text(g.title, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, maxLines = 2, minLines = 2, modifier = Modifier.padding(top = 10.dp))
            Text("$n ${plural(n, "функция", "функции", "функций")}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

fun plural(n: Int, one: String, few: String, many: String): String {
    val m10 = n % 10; val m100 = n % 100
    return when { m10 == 1 && m100 != 11 -> one; m10 in 2..4 && m100 !in 12..14 -> few; else -> many }
}

@Composable
fun BannerAd() {
    AndroidView(factory = { ctx ->
        com.yandex.mobile.ads.banner.BannerAdView(ctx).apply {
            val wDp = (ctx.resources.displayMetrics.widthPixels / ctx.resources.displayMetrics.density).toInt()
            setAdSize(com.yandex.mobile.ads.banner.BannerAdSize.sticky(ctx, wDp))
            runCatching { loadAd(com.yandex.mobile.ads.common.AdRequest.Builder(BuildConfig.AD_BANNER).build()) }
        }
    }, modifier = Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface))
}

@Composable
fun GroupScreen(id: String) {
    val g = Catalog.groupMap[id] ?: return
    val col = Color(g.color).let { if (isDark() && g.color == 0xFF111827.toInt()) Color(0xFFE5E7EB) else it }
    Column(Modifier.fillMaxSize()) {
        TopBar(g.title)
        LazyColumn(contentPadding = PaddingValues(16.dp, 4.dp, 16.dp, 40.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            item {
                Box(Modifier.fillMaxWidth().height(150.dp).clip(RoundedCornerShape(28.dp)).background(col.copy(alpha = 0.12f))) {
                    GroupAnim(g.anim, col, Modifier.fillMaxSize().padding(18.dp))
                }
            }
            items(Catalog.inGroup(id)) { t ->
                ToolCard(t, col)
            }
        }
    }
}

@Composable
fun ToolCard(t: ru.officestudio.core.ToolInfo, col: Color) {
    GlassCard(Modifier.fillMaxWidth(), radius = 22.dp, pad = 14.dp, onClick = { Nav.openTool(t.id) }) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            EmojiBadge(t.emoji, col)
            Column(Modifier.weight(1f).padding(start = 12.dp)) {
                Text(t.title, style = MaterialTheme.typography.titleMedium)
                Text(t.desc, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2, overflow = TextOverflow.Ellipsis)
                if (t.inputs.isNotEmpty() && t.inputs.size <= 8) Text(t.inputs.joinToString(" · ") { it.uppercase() }, style = MaterialTheme.typography.labelSmall,
                    color = col, modifier = Modifier.padding(top = 4.dp), maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
    }
}

@Composable
fun AllToolsScreen() {
    var q by remember { mutableStateOf("") }
    Column(Modifier.fillMaxSize().imePadding()) {
        TopBar("Все функции", "${Catalog.tools.size} инструментов")
        OutlinedTextField(q, { q = it }, Modifier.fillMaxWidth().padding(horizontal = 16.dp), shape = RoundedCornerShape(18.dp), singleLine = true,
            leadingIcon = { Icon(Icons.Default.Search, null) }, placeholder = { Text("Например: пароль, сжать, word") })
        val list = if (q.isBlank()) Catalog.tools else {
            val low = q.lowercase()
            val direct = Catalog.tools.filter { "${it.title} ${it.desc} ${it.keywords}".lowercase().contains(low) }
            (direct + Catalog.router.rank(q, emptyList(), 12).map { it.second }).distinct()
        }
        LazyColumn(contentPadding = PaddingValues(16.dp, 12.dp, 16.dp, 40.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            items(list) { t -> ToolCard(t, Color(Catalog.groupMap[t.group]?.color ?: 0xFF6366F1.toInt()).let { if (isDark() && it == Color(0xFF111827)) Color(0xFFE5E7EB) else it }) }
        }
    }
}
