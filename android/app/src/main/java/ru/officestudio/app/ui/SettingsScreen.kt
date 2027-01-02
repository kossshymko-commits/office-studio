package ru.officestudio.app.ui

import androidx.compose.foundation.layout.heightIn

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import ru.officestudio.app.BuildConfig
import ru.officestudio.app.Files
import ru.officestudio.app.Prefs
import ru.officestudio.app.ai.Ai
import ru.officestudio.app.ai.CloudAi
import ru.officestudio.app.ai.LocalAi

@Composable
fun SettingsScreen() {
    val c = LocalContext.current
    val scope = rememberCoroutineScope()
    var theme by remember { mutableStateOf(Prefs.theme) }
    var mode by remember { mutableStateOf(Prefs.aiMode) }
    var prov by remember { mutableStateOf(Prefs.cloudProvider) }
    var key by remember { mutableStateOf(Prefs.cloudKey) }
    var model by remember { mutableStateOf(Prefs.cloudModel) }
    var url by remember { mutableStateOf(Prefs.cloudUrl) }
    var fallback by remember { mutableStateOf(Prefs.cloudFallback) }
    var ya by remember { mutableStateOf(Prefs.yaLogin) }
    var yaPass by remember { mutableStateOf(Prefs.yaPass) }
    var test by remember { mutableStateOf("") }
    val info by produceState("…") {
        value = withContext(Dispatchers.IO) {
            val ram = "%.1f".format(LocalAi.totalRamGb(c))
            val models = LocalAi.available(c).joinToString { it.title }
            "Память телефона: $ram ГБ\nВ приложении: ${models.ifBlank { "моделей нет для этого процессора" }}\nБудет работать: ${LocalAi.choose(c)?.title ?: "облачный ИИ"}"
        }
    }
    val used by produceState("…") { value = withContext(Dispatchers.IO) { Files.size(c.filesDir.walkTopDown().filter { it.isFile && !it.path.contains("/tess/") && !it.path.contains("/vosk-ru/") }.sumOf { it.length() }) } }

    Column(Modifier.fillMaxSize().imePadding()) {
        TopBar("Настройки")
        LazyColumn(contentPadding = PaddingValues(16.dp, 4.dp, 16.dp, 60.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            item { SectionTitle("Оформление") }
            item {
                GlassCard(Modifier.fillMaxWidth()) {
                    androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        for ((k, v) in listOf("system" to "Как в телефоне", "light" to "Светлая", "dark" to "Тёмная"))
                            FilterChip(theme == k, { theme = k; Prefs.theme = k; ThemeState.mode.value = k }, { Text(v, maxLines = 1) }, shape = RoundedCornerShape(12.dp))
                    }
                }
            }
            item { SectionTitle("Искусственный интеллект") }
            item {
                GlassCard(Modifier.fillMaxWidth()) {
                    Text(Ai.status(c), style = MaterialTheme.typography.titleSmall)
                    Text(info, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp, bottom = 8.dp))
                    for ((k, v) in listOf("auto" to "Сам выбирает (4B на телефонах с 8 ГБ памяти, иначе 2B)", "4b" to "Всегда сильная модель 4B", "2b" to "Всегда быстрая модель 2B",
                        "cloud" to "Только облачный ИИ (нужен ключ и интернет)", "off" to "Выключить ИИ")) {
                        Row(Modifier.fillMaxWidth().clickable { mode = k; Prefs.aiMode = k; LocalAi.unload() }, verticalAlignment = Alignment.CenterVertically) {
                            RadioButton(mode == k, { mode = k; Prefs.aiMode = k; LocalAi.unload() }); Text(v, style = MaterialTheme.typography.bodyMedium)
                        }
                    }
                    OutlinedButton(onClick = {
                        test = "Проверяю… первая загрузка модели может занять до минуты"
                        scope.launch {
                            val t0 = System.currentTimeMillis()
                            test = runCatching { Ai.ask(c, "Отвечай кратко по-русски.", "Назови столицу Беларуси одним словом.", maxTokens = 20, temp = 0.1f) }
                                .fold({ "Ответ: ${it.take(80)}\nВремя: ${(System.currentTimeMillis() - t0) / 100 / 10.0} с" }, { "Ошибка: ${it.message}" })
                        }
                    }, shape = RoundedCornerShape(14.dp), modifier = Modifier.padding(top = 8.dp)) { Text("Проверить ИИ") }
                    if (test.isNotEmpty()) SelectionContainer { Text(test, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 6.dp)) }
                }
            }
            item {
                GlassCard(Modifier.fillMaxWidth()) {
                    Text("Облачный ИИ (по желанию)", style = MaterialTheme.typography.titleSmall)
                    Text("Нужен, только если встроенный не поддерживается телефоном или нужен более сильный. Ключ хранится только на телефоне.",
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(vertical = 6.dp))
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        for ((k, v) in CloudAi.PROVIDERS) FilterChip(prov == k, { prov = k; Prefs.cloudProvider = k }, { Text(v.substringBefore(" (")) }, shape = RoundedCornerShape(12.dp))
                    }
                    OutlinedTextField(key, { key = it; Prefs.cloudKey = it.trim() }, Modifier.fillMaxWidth().padding(top = 8.dp), label = { Text("Ключ API") }, singleLine = true,
                        visualTransformation = PasswordVisualTransformation(), shape = RoundedCornerShape(14.dp))
                    OutlinedTextField(model, { model = it; Prefs.cloudModel = it.trim() }, Modifier.fillMaxWidth().padding(top = 8.dp), label = { Text("Модель") },
                        placeholder = { Text(CloudAi.defaultModel(prov)) }, singleLine = true, shape = RoundedCornerShape(14.dp))
                    if (prov == "openai") OutlinedTextField(url, { url = it; Prefs.cloudUrl = it.trim() }, Modifier.fillMaxWidth().padding(top = 8.dp), label = { Text("Адрес сервера (необязательно)") },
                        placeholder = { Text("https://api.openai.com/v1") }, singleLine = true, shape = RoundedCornerShape(14.dp))
                    Row(Modifier.fillMaxWidth().padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text("Если встроенный ИИ не справился — спросить облачный", Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                        Switch(fallback, { fallback = it; Prefs.cloudFallback = it })
                    }
                }
            }
            item { SectionTitle("Яндекс Диск") }
            item {
                GlassCard(Modifier.fillMaxWidth()) {
                    Text("Логин и пароль приложения (id.yandex.ru → Безопасность → Пароли приложений → Файлы). Обычный пароль Яндекса не подойдёт.",
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    OutlinedTextField(ya, { ya = it; Prefs.yaLogin = it.trim() }, Modifier.fillMaxWidth().padding(top = 8.dp), label = { Text("Логин") }, singleLine = true, shape = RoundedCornerShape(14.dp))
                    OutlinedTextField(yaPass, { yaPass = it; Prefs.yaPass = it.trim() }, Modifier.fillMaxWidth().padding(top = 8.dp), label = { Text("Пароль приложения") }, singleLine = true,
                        visualTransformation = PasswordVisualTransformation(), shape = RoundedCornerShape(14.dp))
                }
            }
            item { SectionTitle("Мои данные") }
            item {
                GlassCard(Modifier.fillMaxWidth(), onClick = { Nav.go(Screen.Profile) }) {
                    Text("Мои данные для шаблонов", style = MaterialTheme.typography.titleSmall)
                    Text("Заполнено полей: ${Prefs.profileFilled()} из 12", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            item {
                GlassCard(Modifier.fillMaxWidth(), onClick = { Nav.go(Screen.SignPad) }) {
                    Text("Моя подпись и печать", style = MaterialTheme.typography.titleSmall)
                    Text(if (Prefs.signaturePath.isNotBlank()) "Подпись сохранена" else "Подписи ещё нет", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            item { SectionTitle("Память") }
            item {
                GlassCard(Modifier.fillMaxWidth()) {
                    Text("Рабочие копии и результаты: $used", style = MaterialTheme.typography.bodyMedium)
                    Text("Оригиналы ваших файлов Office Studio не меняет — работает с копиями.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    OutlinedButton(onClick = { Nav.openTool("file_shred") }, shape = RoundedCornerShape(14.dp), modifier = Modifier.padding(top = 8.dp)) { Text("Очистить…") }
                }
            }
            item { SectionTitle("О программе") }
            item {
                GlassCard(Modifier.fillMaxWidth()) {
                    Text("Office Studio ${BuildConfig.VERSION_NAME}", style = MaterialTheme.typography.titleSmall)
                    Text("Документы, таблицы, PDF, сканер, распознавание и ИИ — на телефоне, без интернета. Файлы никуда не отправляются, пока вы сами не нажмёте «Отправить» или не включите облачный ИИ.\n\n" +
                        "Внутри: модели Qwen 3.5 (Apache 2.0), llama.cpp (MIT), Tesseract (Apache 2.0), Vosk (Apache 2.0), PdfBox (Apache 2.0), ZXing (Apache 2.0), Hunspell-словари (LGPL/MPL), шрифт DejaVu.",
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp))
                    Text("В приложении показывается реклама Рекламной сети Яндекса. Она помечена как реклама и не получает ваши файлы.",
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 8.dp))
                    var policy by androidx.compose.runtime.remember { androidx.compose.runtime.mutableStateOf<String?>(null) }
                    val ctx = androidx.compose.ui.platform.LocalContext.current
                    OutlinedButton(onClick = {
                        policy = runCatching { ctx.assets.open("privacy.md").bufferedReader().readText() }.getOrDefault("")
                            .lines().joinToString("\n") { it.removePrefix("## ").removePrefix("# ").replace("**", "") }.trim()
                    }, shape = RoundedCornerShape(14.dp), modifier = Modifier.padding(top = 8.dp)) { Text("Политика конфиденциальности") }
                    policy?.let { txt ->
                        androidx.compose.material3.AlertDialog(onDismissRequest = { policy = null },
                            confirmButton = { androidx.compose.material3.TextButton({ policy = null }) { Text("Закрыть") } },
                            title = { Text("Политика конфиденциальности") },
                            text = { androidx.compose.foundation.lazy.LazyColumn(Modifier.heightIn(max = 480.dp)) { item { Text(txt, style = MaterialTheme.typography.bodySmall) } } })
                    }
                }
            }
        }
    }
}
