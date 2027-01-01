package ru.officestudio.app.ui

import android.content.Context
import android.net.Uri
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.material3.ExposedDropdownMenuDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.MenuAnchorType
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshots.SnapshotStateMap
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import ru.officestudio.app.Files
import ru.officestudio.app.engine.Images
import ru.officestudio.app.engine.PdfTools
import ru.officestudio.core.PKind
import ru.officestudio.core.Param
import java.io.File

fun toast(c: Context, msg: String) = Toast.makeText(c.applicationContext, msg, Toast.LENGTH_LONG).show()

/** Полупрозрачная карточка «как на сайте». */
@Composable
fun GlassCard(modifier: Modifier = Modifier, onClick: (() -> Unit)? = null, radius: Dp = 24.dp, pad: Dp = 16.dp, content: @Composable ColumnScope.() -> Unit) {
    val dark = isDark()
    Surface(
        modifier = modifier.shadow(if (dark) 0.dp else 10.dp, RoundedCornerShape(radius), ambientColor = Palette.Indigo.copy(alpha = 0.18f), spotColor = Palette.Indigo.copy(alpha = 0.18f))
            .then(if (onClick != null) Modifier.clip(RoundedCornerShape(radius)).clickable(onClick = onClick) else Modifier),
        shape = RoundedCornerShape(radius),
        color = MaterialTheme.colorScheme.surface.copy(alpha = if (dark) 0.78f else 0.9f),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.8f)),
    ) { Column(Modifier.padding(pad), content = content) }
}

@Composable
fun TopBar(title: String, subtitle: String? = null, onBack: (() -> Unit)? = { Nav.back() }, actions: @Composable RowScope.() -> Unit = {}) {
    Row(Modifier.fillMaxWidth().statusBarsPadding().padding(horizontal = 8.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        if (onBack != null) IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Назад") } else Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f).padding(horizontal = 4.dp)) {
            Text(title, style = MaterialTheme.typography.titleLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (subtitle != null) Text(subtitle, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
        actions()
    }
}

@Composable
fun SectionTitle(text: String, modifier: Modifier = Modifier, trailing: @Composable (() -> Unit)? = null) {
    Row(modifier.fillMaxWidth().padding(top = 18.dp, bottom = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(text.uppercase(), style = MaterialTheme.typography.labelMedium.copy(letterSpacing = 1.2.sp), color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.weight(1f))
        trailing?.invoke()
    }
}

/** Кнопка с градиентом — главное действие. */
@Composable
fun GradientButton(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, icon: (@Composable () -> Unit)? = null, onClick: () -> Unit) {
    Box(
        modifier.clip(RoundedCornerShape(18.dp)).background(if (enabled) Palette.accent else Brush.linearGradient(listOf(Color.Gray, Color.Gray)))
            .clickable(enabled = enabled, onClick = onClick).padding(horizontal = 20.dp, vertical = 14.dp),
        contentAlignment = Alignment.Center,
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            if (icon != null) { icon(); Spacer(Modifier.width(8.dp)) }
            Text(text, color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 16.sp)
        }
    }
}

/** Значок с цветным кругом-подложкой. */
@Composable
fun EmojiBadge(emoji: String, color: Color, size: Dp = 44.dp) {
    Box(Modifier.size(size).clip(RoundedCornerShape(size * 0.32f)).background(color.copy(alpha = 0.15f)), contentAlignment = Alignment.Center) {
        Text(emoji, fontSize = (size.value * 0.48f).sp)
    }
}

/** Миниатюра файла: картинка, первая страница PDF или значок. */
@Composable
fun FileThumb(f: File, size: Dp = 48.dp, radius: Dp = 12.dp) {
    val img by produceState<ImageBitmap?>(null, f.path) {
        value = withContext(Dispatchers.IO) {
            runCatching {
                when (f.extension.lowercase()) {
                    "jpg", "jpeg", "png", "webp", "bmp", "heic", "heif", "gif" -> Images.load(f, 300)?.asImageBitmap()
                    "pdf" -> PdfTools.renderPage(f, 0, 240)?.asImageBitmap()
                    else -> null
                }
            }.getOrNull()
        }
    }
    Box(Modifier.size(size).clip(RoundedCornerShape(radius)).background(MaterialTheme.colorScheme.surfaceVariant), contentAlignment = Alignment.Center) {
        val b = img
        if (b != null) Image(b, null, Modifier.fillMaxSize().then(if (f.extension.equals("pdf", true)) Modifier.background(Color.White).padding(3.dp) else Modifier), contentScale = if (f.extension.equals("pdf", true)) ContentScale.Fit else ContentScale.Crop)
        else Text(Files.icon(f.extension), fontSize = (size.value * 0.45f).sp)
    }
}

@Composable
fun FileRow(f: File, onRemove: (() -> Unit)? = null, onUp: (() -> Unit)? = null, onDown: (() -> Unit)? = null, onClick: (() -> Unit)? = null) {
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier)
            .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f)).padding(8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        FileThumb(f, 44.dp)
        Column(Modifier.weight(1f).padding(horizontal = 10.dp)) {
            Text(f.name, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
            Text("${f.extension.uppercase()} · ${Files.size(f.length())}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        if (onUp != null) IconButton(onClick = onUp, modifier = Modifier.size(36.dp)) { Icon(Icons.Default.KeyboardArrowUp, "Выше") }
        if (onDown != null) IconButton(onClick = onDown, modifier = Modifier.size(36.dp)) { Icon(Icons.Default.KeyboardArrowDown, "Ниже") }
        if (onRemove != null) IconButton(onClick = onRemove, modifier = Modifier.size(36.dp)) { Icon(Icons.Default.Close, "Убрать") }
    }
}

/** Выбор файлов: копии попадают в рабочую папку. */
@Composable
fun rememberFilePicker(onFiles: (List<File>) -> Unit): (Array<String>) -> Unit {
    val c = LocalContext.current
    val scope = rememberCoroutineScope()
    val l = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris: List<Uri> ->
        if (uris.isEmpty()) return@rememberLauncherForActivityResult
        scope.launch {
            val fs = withContext(Dispatchers.IO) { uris.mapNotNull { u -> runCatching { Files.import(c, u) }.getOrNull() } }
            if (fs.size < uris.size) toast(c, "Не удалось открыть файлов: ${uris.size - fs.size}")
            onFiles(fs)
        }
    }
    return { types -> runCatching { l.launch(types) }.onFailure { toast(c, "Не открылся выбор файлов") } }
}

fun mimeTypes(inputs: Set<String>): Array<String> {
    if (inputs.isEmpty()) return arrayOf("*/*")
    val m = inputs.map { Files.mimeOf(it) }.toMutableSet()
    if (m.contains("application/octet-stream")) return arrayOf("*/*")
    // некоторые файловые менеджеры не знают mime у docx/fb2 — добавляем общий
    if (inputs.any { it in setOf("fb2", "epub", "md", "srt", "osenc", "7z", "rar", "odt", "ods", "odp", "heic", "heif") }) return arrayOf("*/*")
    return m.toTypedArray()
}

/** Форма параметров функции. */
@Composable
fun ParamsForm(params: List<Param>, values: SnapshotStateMap<String, String>) {
    Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
        for (p in params) {
            val v = values[p.key] ?: p.default
            when (p.kind) {
                PKind.CHOICE -> {
                    Text(p.label, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    if (p.choices.size <= 6 && p.choices.all { it.length <= 22 }) {
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            for (ch in p.choices) FilterChip(selected = v == ch, onClick = { values[p.key] = ch }, label = { Text(ch) }, shape = RoundedCornerShape(12.dp))
                        }
                    } else Dropdown(v, p.choices) { values[p.key] = it }
                }
                PKind.BOOL -> Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).clickable { values[p.key] = (v != "true").toString() }.padding(vertical = 4.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Text(p.label, Modifier.weight(1f), style = MaterialTheme.typography.bodyLarge)
                    Switch(checked = v == "true", onCheckedChange = { values[p.key] = it.toString() })
                }
                PKind.PASSWORD -> {
                    var show by remember { mutableStateOf(false) }
                    OutlinedTextField(v, { values[p.key] = it }, Modifier.fillMaxWidth(), label = { Text(p.label) }, singleLine = true, shape = RoundedCornerShape(14.dp),
                        visualTransformation = if (show) VisualTransformation.None else PasswordVisualTransformation(),
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                        trailingIcon = { IconButton({ show = !show }) { Icon(if (show) Icons.Default.VisibilityOff else Icons.Default.Visibility, "Показать") } })
                }
                PKind.COLOR -> {
                    Text(p.label, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        for (hex in listOf("#808080", "#E53935", "#1E88E5", "#43A047", "#000000", "#FB8C00")) {
                            val col = Color(android.graphics.Color.parseColor(hex))
                            Box(Modifier.size(36.dp).clip(CircleShape).background(col).border(if (v.equals(hex, true)) 3.dp else 0.dp, MaterialTheme.colorScheme.primary, CircleShape).clickable { values[p.key] = hex })
                        }
                    }
                }
                else -> OutlinedTextField(v, { values[p.key] = it }, Modifier.fillMaxWidth(), label = { Text(p.label) }, shape = RoundedCornerShape(14.dp),
                    placeholder = { if (p.hint.isNotEmpty()) Text(p.hint) },
                    singleLine = p.kind != PKind.MULTILINE, minLines = if (p.kind == PKind.MULTILINE) 3 else 1,
                    keyboardOptions = if (p.kind == PKind.NUMBER) KeyboardOptions(keyboardType = KeyboardType.Number) else KeyboardOptions.Default)
            }
        }
    }
}

@Composable
fun Dropdown(value: String, options: List<String>, modifier: Modifier = Modifier, label: String? = null, onPick: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    ExposedDropdownMenuBox(open, { open = it }, modifier) {
        OutlinedTextField(value, {}, readOnly = true, modifier = Modifier.fillMaxWidth().menuAnchor(MenuAnchorType.PrimaryNotEditable), shape = RoundedCornerShape(14.dp),
            label = { if (label != null) Text(label) }, trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(open) })
        ExposedDropdownMenu(open, { open = false }) {
            for (o in options) DropdownMenuItem(text = { Text(o) }, onClick = { onPick(o); open = false })
        }
    }
}

fun paramState(defaults: Map<String, String>): SnapshotStateMap<String, String> = mutableStateMapOf<String, String>().apply { putAll(defaults) }

@Composable
fun Pill(text: String, color: Color = MaterialTheme.colorScheme.primary, onClick: (() -> Unit)? = null) {
    Box(Modifier.clip(RoundedCornerShape(50)).background(color.copy(alpha = 0.12f)).then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier)
        .padding(horizontal = 12.dp, vertical = 6.dp)) {
        Text(text, color = color, style = MaterialTheme.typography.labelMedium)
    }
}

@Composable
fun Empty(emoji: String, title: String, text: String) {
    Column(Modifier.fillMaxWidth().padding(32.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Text(emoji, fontSize = 52.sp)
        Spacer(Modifier.height(10.dp))
        Text(title, style = MaterialTheme.typography.titleMedium)
        Text(text, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp))
    }
}
