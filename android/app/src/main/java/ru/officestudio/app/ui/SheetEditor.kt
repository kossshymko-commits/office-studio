package ru.officestudio.app.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Functions
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Save
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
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
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import ru.officestudio.app.Files
import ru.officestudio.app.History
import ru.officestudio.app.Jobs
import ru.officestudio.app.tools.Conv
import ru.officestudio.core.Catalog
import ru.officestudio.core.Extract
import ru.officestudio.core.Sheet
import ru.officestudio.core.Workbook
import ru.officestudio.core.Xlsx
import java.io.File

@Composable
fun SheetEditor(file: File?) {
    val c = LocalContext.current
    val scope = rememberCoroutineScope()
    var wb by remember { mutableStateOf<Workbook?>(null) }
    var si by remember { mutableIntStateOf(0) }
    var r0 by remember { mutableIntStateOf(0) }
    var c0 by remember { mutableIntStateOf(0) }
    var edit by remember { mutableStateOf("") }
    var ver by remember { mutableIntStateOf(0) }
    var dirty by remember { mutableStateOf(false) }
    var title by remember { mutableStateOf(file?.nameWithoutExtension ?: "Новая таблица") }
    var saveMenu by remember { mutableStateOf(false) }
    var more by remember { mutableStateOf(false) }
    var askLeave by remember { mutableStateOf(false) }
    var rename by remember { mutableStateOf(false) }
    val hs = rememberScrollState()

    LaunchedEffect(file) {
        wb = withContext(Dispatchers.IO) { runCatching { if (file == null) Workbook() else Extract.workbook(file).also { it.recalc() } }.getOrElse { toast(c, "Не удалось открыть: ${it.message}"); Workbook() } }
    }
    val book = wb
    val sheet: Sheet? = book?.sheets?.getOrNull(si)
    fun cellText(r: Int, col: Int): String { val cell = sheet?.get(r, col) ?: return ""; return cell.formula ?: cell.value }
    fun select(r: Int, col: Int) { r0 = r; c0 = col; edit = cellText(r, col) }
    fun commit() {
        val s = sheet ?: return
        val old = cellText(r0, c0)
        if (edit == old) return
        val bold = s.get(r0, c0)?.bold ?: false
        if (edit.startsWith("=")) s.set(r0, c0, "", formula = edit, bold = bold) else s.set(r0, c0, edit, bold = bold)
        book?.recalc(); ver++; dirty = true
    }
    fun save(ext: String) {
        commit()
        val w = book ?: return
        scope.launch {
            val r = withContext(Dispatchers.IO) { runCatching { val f = Files.unique(Files.newOutDir(c, "sheet_editor"), title.ifBlank { "Таблица" }, ext); Conv.writeWorkbook(w, f); f } }
            r.onSuccess { f -> dirty = false; History.addFile(c, "sheet_editor", f); Nav.go(Screen.Result(null, "Таблица сохранена", listOf(f), "", "sheet_editor")) }
                .onFailure { toast(c, "Не сохранилось: ${it.message}") }
        }
    }
    BackHandler(dirty) { askLeave = true }

    Box(Modifier.fillMaxSize().imePadding()) {
        Column(Modifier.fillMaxSize()) {
            TopBar(title, if (dirty) "Есть несохранённые изменения" else "Таблица", onBack = { if (dirty) askLeave = true else Nav.back() }) {
                Box {
                    IconButton({ saveMenu = true }) { Icon(Icons.Default.Save, "Сохранить") }
                    DropdownMenu(saveMenu, { saveMenu = false }) {
                        for ((e, n) in listOf("xlsx" to "Excel (XLSX)", "pdf" to "PDF", "ods" to "OpenDocument (ODS)", "csv" to "CSV (лист)", "docx" to "Word (таблицей)"))
                            DropdownMenuItem(text = { Text(n) }, onClick = { saveMenu = false; save(e) })
                    }
                }
                Box {
                    IconButton({ more = true }) { Icon(Icons.Default.MoreVert, "Ещё") }
                    DropdownMenu(more, { more = false }) {
                        val s = sheet
                        DropdownMenuItem(text = { Text("Вставить строку выше") }, onClick = { more = false; s?.insertRow(r0); book?.recalc(); ver++; dirty = true })
                        DropdownMenuItem(text = { Text("Удалить строку") }, onClick = { more = false; s?.deleteRow(r0); book?.recalc(); ver++; dirty = true; select(r0, c0) })
                        DropdownMenuItem(text = { Text("Вставить столбец слева") }, onClick = { more = false; s?.insertCol(c0); book?.recalc(); ver++; dirty = true })
                        DropdownMenuItem(text = { Text("Удалить столбец") }, onClick = { more = false; s?.deleteCol(c0); book?.recalc(); ver++; dirty = true; select(r0, c0) })
                        DropdownMenuItem(text = { Text("Сортировать по столбцу ↑") }, onClick = { more = false; sort(s, c0, false); book?.recalc(); ver++; dirty = true })
                        DropdownMenuItem(text = { Text("Сортировать по столбцу ↓") }, onClick = { more = false; sort(s, c0, true); book?.recalc(); ver++; dirty = true })
                        DropdownMenuItem(text = { Text("Жирный шрифт ячейки") }, onClick = { more = false; s?.get(r0, c0)?.let { it.bold = !it.bold }; ver++; dirty = true })
                        DropdownMenuItem(text = { Text("Итог столбца (СУММ)") }, onClick = {
                            more = false
                            val last = (s?.maxRow ?: 0)
                            val col = Xlsx.colName(c0)
                            s?.set(last + 1, c0, "", formula = "=СУММ(${col}1:$col${last + 1})", bold = true); book?.recalc(); ver++; dirty = true; select(last + 1, c0)
                        })
                        DropdownMenuItem(text = { Text("Новый лист") }, onClick = { more = false; book?.let { b -> b.sheets.add(Sheet("Лист${b.sheets.size + 1}")); si = b.sheets.size - 1 }; ver++; dirty = true })
                        DropdownMenuItem(text = { Text("Имя файла…") }, onClick = { more = false; rename = true })
                        DropdownMenuItem(text = { Text("График по таблице") }, onClick = {
                            more = false
                            val w = book ?: return@DropdownMenuItem
                            scope.launch {
                                val f = withContext(Dispatchers.IO) { Files.unique(Files.tmp(c), title.ifBlank { "Таблица" }, "xlsx").also { Xlsx.write(Workbook(mutableListOf(w.sheets[si])), it) } }
                                Nav.openTool("sheet_chart", listOf(f))
                            }
                        })
                    }
                }
            }
            if (book == null || sheet == null) { Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { androidx.compose.material3.CircularProgressIndicator() }; return@Column }
            // строка формул
            Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.clip(RoundedCornerShape(10.dp)).background(MaterialTheme.colorScheme.primary.copy(alpha = 0.12f)).padding(horizontal = 10.dp, vertical = 14.dp)) {
                    Text(Xlsx.ref(r0, c0), fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary)
                }
                OutlinedTextField(edit, { edit = it }, Modifier.weight(1f).padding(start = 8.dp), singleLine = true, shape = RoundedCornerShape(12.dp),
                    placeholder = { Text("Текст или =СУММ(A1:A5)", maxLines = 1, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis) }, leadingIcon = { Icon(Icons.Default.Functions, null) })
                IconButton({ commit(); select(r0 + 1, c0) }) { Icon(Icons.Default.Check, "Ввод", tint = MaterialTheme.colorScheme.primary) }
            }
            // листы
            if (book.sheets.size > 1) LazyRow(Modifier.padding(horizontal = 12.dp, vertical = 4.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                items(book.sheets.size) { i -> FilterChip(si == i, { commit(); si = i; select(0, 0) }, { Text(book.sheets[i].name) }, shape = RoundedCornerShape(10.dp)) }
            }
            // сетка
            ver
            val rows = maxOf(sheet.maxRow + 30, 60).coerceAtMost(5000)
            val cols = maxOf(sheet.maxCol + 6, 10).coerceAtMost(200)
            val cw = 96.dp; val rh = 38.dp
            val grid = MaterialTheme.colorScheme.outlineVariant
            Surface(Modifier.fillMaxSize().padding(8.dp), shape = RoundedCornerShape(14.dp), color = MaterialTheme.colorScheme.surface) {
                Column {
                    Row(Modifier.horizontalScroll(hs)) {
                        Box(Modifier.size(44.dp, 28.dp).background(MaterialTheme.colorScheme.surfaceVariant))
                        for (col in 0 until cols) Box(Modifier.size(cw, 28.dp).background(if (col == c0) MaterialTheme.colorScheme.primary.copy(alpha = 0.15f) else MaterialTheme.colorScheme.surfaceVariant)
                            .border(0.5.dp, grid), contentAlignment = Alignment.Center) { Text(Xlsx.colName(col), style = MaterialTheme.typography.labelSmall) }
                    }
                    LazyColumn(contentPadding = PaddingValues(bottom = 120.dp)) {
                        items(rows) { r ->
                            Row(Modifier.horizontalScroll(hs)) {
                                Box(Modifier.size(44.dp, rh).background(if (r == r0) MaterialTheme.colorScheme.primary.copy(alpha = 0.15f) else MaterialTheme.colorScheme.surfaceVariant).border(0.5.dp, grid),
                                    contentAlignment = Alignment.Center) { Text("${r + 1}", style = MaterialTheme.typography.labelSmall) }
                                for (col in 0 until cols) {
                                    val cell = sheet.get(r, col)
                                    val v = cell?.value ?: ""
                                    val num = v.isNotEmpty() && Xlsx.toNumber(v) != null
                                    val selCell = r == r0 && col == c0
                                    Box(Modifier.size(cw, rh).border(if (selCell) 2.dp else 0.5.dp, if (selCell) MaterialTheme.colorScheme.primary else grid)
                                        .background(if (cell?.formula != null) MaterialTheme.colorScheme.tertiary.copy(alpha = 0.06f) else Color.Transparent)
                                        .clickable { commit(); select(r, col) }.padding(horizontal = 6.dp), contentAlignment = if (num) Alignment.CenterEnd else Alignment.CenterStart) {
                                        Text(v, maxLines = 1, overflow = TextOverflow.Ellipsis, fontSize = 13.sp, fontWeight = if (cell?.bold == true) FontWeight.Bold else FontWeight.Normal,
                                            color = if (v.startsWith("#")) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface, textAlign = if (num) TextAlign.End else TextAlign.Start)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        FloatingActionButton({ save("xlsx") }, Modifier.align(Alignment.BottomEnd).navigationBarsPadding().padding(16.dp), shape = RoundedCornerShape(18.dp),
            containerColor = MaterialTheme.colorScheme.primary) { Icon(Icons.Default.Save, "Сохранить", tint = MaterialTheme.colorScheme.onPrimary) }
    }
    if (rename) {
        var t by remember { mutableStateOf(title) }
        AlertDialog({ rename = false }, confirmButton = { TextButton({ title = t; rename = false; dirty = true }) { Text("Готово") } }, title = { Text("Имя файла") },
            text = { OutlinedTextField(t, { t = it }, singleLine = true) })
    }
    if (askLeave) AlertDialog(onDismissRequest = { askLeave = false }, title = { Text("Сохранить изменения?") }, text = { Text("Таблица изменена. Сохранить в Excel перед выходом?") },
        confirmButton = { TextButton({ askLeave = false; save("xlsx") }) { Text("Сохранить") } },
        dismissButton = { TextButton({ askLeave = false; dirty = false; Nav.back() }) { Text("Выйти без сохранения") } })
}

/** Сортировка строк листа (первая строка — заголовок). */
private fun sort(s: Sheet?, col: Int, desc: Boolean) {
    s ?: return
    val rows = s.rows(); if (rows.size < 3) return
    val head = rows[0]
    val cmp = Comparator<List<String>> { a, b ->
        val x = a.getOrElse(col) { "" }; val y = b.getOrElse(col) { "" }
        val nx = Xlsx.toNumber(x); val ny = Xlsx.toNumber(y)
        if (nx != null && ny != null) nx.compareTo(ny) else x.lowercase().compareTo(y.lowercase())
    }
    val body = rows.drop(1).sortedWith(if (desc) cmp.reversed() else cmp)
    val boldHead = s.get(0, 0)?.bold == true
    s.setRows(listOf(head) + body, boldHead)
}
